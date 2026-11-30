from odoo import fields
from odoo.tests import TransactionCase, tagged
from odoo.exceptions import AccessError, UserError


@tagged('post_install', '-at_install')
class TestLegalHold(TransactionCase):
    """A legal hold must survive every restriction type, be reported as held in
    the dry run, and never be released by a scheduled action.

    restrict_objects() commits between flagging and restricting by design (see
    gdpr-retention-automation). The commit is stubbed to a flush here: the
    TransactionCase cursor forbids a real commit, and the behaviour under test
    does not depend on it.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.classPatch(cls.cr, 'commit', lambda *args, **kwargs: cls.env.flush_all())

        cls.officer_group = cls.env.ref('gdpr_inventory.group_gdpr_officer')
        cls.user_group = cls.env.ref('gdpr_inventory.group_gdpr_user')

        cls.officer = cls.env['res.users'].create({
            'name': 'GDPR Officer',
            'login': 'gdpr_officer_lh',
            'email': 'officer_lh@example.com',
            'groups_id': [(6, 0, [cls.officer_group.id])],
        })
        cls.plain_user = cls.env['res.users'].create({
            'name': 'GDPR User',
            'login': 'gdpr_user_lh',
            'email': 'user_lh@example.com',
            'groups_id': [(6, 0, [cls.user_group.id])],
        })

        cls.category = cls.env['gdpr.category'].create({'name': 'Legal Hold Test'})
        cls.lawsection = cls.env.ref('gdpr_inventory.lawfullness_contract')
        cls.inventory_model = cls.env['ir.model']._get('res.partner.category')
        # update_object_ids() only creates gdpr.object rows for records that reach a
        # partner through a configured partner field.
        cls.partner_field = cls.env['ir.model.fields']._get('res.partner.category', 'partner_ids')
        cls.partner = cls.env['res.partner'].create({'name': 'Legal Hold Partner'})

        # Three categories: one under hold, two free. The free ones are the
        # "remaining objects in the same batch" that must still be restricted.
        cls.held_category = cls.env['res.partner.category'].create({'name': 'Held Category'})
        cls.free_category_1 = cls.env['res.partner.category'].create({'name': 'Free Category 1'})
        cls.free_category_2 = cls.env['res.partner.category'].create({'name': 'Free Category 2'})
        (cls.held_category | cls.free_category_1 | cls.free_category_2).write(
            {'partner_ids': [(4, cls.partner.id)]})

    def _create_inventory(self, restrict_type, dry_run=False):
        inventory = self.env['gdpr.inventory'].create({
            'name': 'Legal Hold Inventory %s' % restrict_type,
            'category': self.category.id,
            'user_id': self.officer.id,
            'purpose_limitation': 'Test the legal hold',
            'lawsection_id': self.lawsection.id,
            'data_local': True,
            'inventory_model': self.inventory_model.id,
            'inventory_domain': "[('name', 'like', 'Category')]",
            'restrict_domain': "[('name', 'like', 'Category')]",
            'partner_fields_ids': [(6, 0, self.partner_field.ids)],
            'restrict_method_id': self.env['gdpr.restrict_method'].create({
                'name': 'Method %s' % restrict_type,
                'type': restrict_type,
            }).id,
            'dry_run': dry_run,
            'state': 'ongoing',
        })
        inventory.update_object_ids()
        return inventory

    def _object(self, inventory, record):
        gdpr_object = inventory.object_ids.filtered(
            lambda o: o.object_model == record._name and o.object_res_id == record.id)
        self.assertTrue(gdpr_object, 'inventory must have a gdpr.object for %s' % record.name)
        return gdpr_object

    def _hold(self, gdpr_object, reason='Litigation hold', until=None):
        return gdpr_object.with_user(self.officer).action_set_hold(reason, until)

    # --- 1. Hold is set with a reason, an end date and an author -------------

    def test_hold_records_who_when_and_why(self):
        inventory = self._create_inventory('erase')
        gdpr_object = self._object(inventory, self.held_category)
        until = fields.Date.add(fields.Date.today(), days=30)
        self._hold(gdpr_object, reason='Dispute 2026-11', until=until)

        self.assertTrue(gdpr_object.legal_hold)
        self.assertEqual(gdpr_object.legal_hold_reason, 'Dispute 2026-11')
        self.assertEqual(gdpr_object.legal_hold_until, until)
        self.assertEqual(gdpr_object.legal_hold_set_by, self.officer)
        self.assertTrue(gdpr_object.legal_hold_set_at)
        self.assertFalse(gdpr_object.legal_hold_expired)

    def test_hold_without_end_date_is_open_ended(self):
        inventory = self._create_inventory('erase')
        gdpr_object = self._object(inventory, self.held_category)
        self._hold(gdpr_object)
        self.assertTrue(gdpr_object.legal_hold)
        self.assertFalse(gdpr_object.legal_hold_until)
        self.assertFalse(gdpr_object.legal_hold_expired)

    def test_hold_requires_a_reason(self):
        inventory = self._create_inventory('erase')
        gdpr_object = self._object(inventory, self.held_category)
        with self.assertRaises(UserError):
            gdpr_object.with_user(self.officer).action_set_hold('   ')
        with self.assertRaises(UserError):
            gdpr_object.with_user(self.officer).action_set_hold(False)

    def test_hold_wizard_collects_reason_and_until(self):
        inventory = self._create_inventory('erase')
        gdpr_object = self._object(inventory, self.held_category)
        action = gdpr_object.with_user(self.officer).action_open_hold_wizard()
        self.assertEqual(action['res_model'], 'gdpr.legal.hold.wizard')

        wizard = self.env['gdpr.legal.hold.wizard'].with_user(self.officer).with_context(
            **action['context']).create({'reason': 'Wizard reason', 'until': '2027-01-31'})
        wizard.action_confirm()

        gdpr_object.invalidate_recordset()
        self.assertTrue(gdpr_object.legal_hold)
        self.assertEqual(gdpr_object.legal_hold_reason, 'Wizard reason')
        self.assertEqual(gdpr_object.legal_hold_until, fields.Date.to_date('2027-01-31'))
        self.assertEqual(gdpr_object.legal_hold_set_by, self.officer)

    def test_only_officer_sets_and_releases_hold(self):
        inventory = self._create_inventory('erase')
        gdpr_object = self._object(inventory, self.held_category)
        with self.assertRaises(AccessError):
            gdpr_object.with_user(self.plain_user).action_set_hold('Not allowed')
        self._hold(gdpr_object)
        with self.assertRaises(AccessError):
            gdpr_object.with_user(self.plain_user).action_release_hold()
        self.assertTrue(gdpr_object.legal_hold)

    # --- 2. A held record is never restricted -------------------------------

    def test_erase_skips_held_object(self):
        inventory = self._create_inventory('erase')
        held_object = self._object(inventory, self.held_category)
        self._hold(held_object, reason='Dispute 2026-11')

        summary = inventory.with_user(self.officer).restrict_objects()

        self.assertTrue(self.held_category.exists(), 'held record must not be erased')
        self.assertFalse(held_object.restricted, 'held object must never be flagged restricted')
        self.assertEqual(summary['held'], held_object)
        self.assertNotIn(held_object, summary['would_restrict'])
        self.assertNotIn(held_object, summary['restricted'])

    def test_erase_restricts_the_rest_of_the_batch(self):
        inventory = self._create_inventory('erase')
        held_object = self._object(inventory, self.held_category)
        self._hold(held_object)

        summary = inventory.with_user(self.officer).restrict_objects()

        self.assertFalse(self.free_category_1.exists())
        self.assertFalse(self.free_category_2.exists())
        self.assertEqual(len(summary['restricted']), 2)
        self.assertFalse(summary['failed'])

    def test_skip_is_logged_per_object_with_reason(self):
        inventory = self._create_inventory('erase')
        held_object = self._object(inventory, self.held_category)
        self._hold(held_object, reason='Dispute 2026-11')

        inventory.with_user(self.officer).restrict_objects()

        skipped = self.env['gdpr.log'].search([
            ('inventory_id', '=', inventory.id),
            ('result', '=', 'skipped_hold'),
        ])
        self.assertEqual(len(skipped), 1)
        self.assertIn('Dispute 2026-11', skipped.note)
        self.assertEqual(skipped.restriction_domain,
                         '%s,%s' % (held_object.object_model, held_object.object_res_id))

    def test_held_and_failed_are_not_conflated(self):
        inventory = self._create_inventory('code')
        held_object = self._object(inventory, self.held_category)
        self._hold(held_object)

        # Make one free object fail while the others succeed: the code type runs
        # once per object, so this raises for that record only.
        failing = self._object(inventory, self.free_category_1)
        inventory.restrict_code = "x = 1/0 if objects.object_res_id == %s else None" % failing.object_res_id

        summary = inventory.with_user(self.officer).restrict_objects()

        self.assertEqual(summary['held'], held_object)
        self.assertEqual(summary['failed'], failing)
        self.assertFalse(summary['held'] & summary['failed'])
        self.assertNotIn(held_object, summary['failed'])
        logs = self.env['gdpr.log'].search([
            ('inventory_id', '=', inventory.id), ('result', 'in', ('skipped_hold', 'failed'))])
        self.assertEqual(len(logs.filtered(lambda r: r.result == 'skipped_hold')), 1)
        self.assertEqual(len(logs.filtered(lambda r: r.result == 'failed')), 1)

    def test_every_restriction_type_skips_held_object(self):
        for restrict_type in ('hide', 'pseudo', 'manual', 'code'):
            with self.subTest(restrict_type=restrict_type):
                held_category = self.env['res.partner.category'].create(
                    {'name': 'Category Held %s' % restrict_type})
                held_category.write({'partner_ids': [(4, self.partner.id)]})
                inventory = self._create_inventory(restrict_type)
                held_object = self._object(inventory, held_category)
                self._hold(held_object, reason='Hold for %s' % restrict_type)

                inventory.with_user(self.officer).restrict_objects()

                self.assertTrue(held_category.exists())
                self.assertTrue(held_category.active)
                self.assertEqual(held_category.name, 'Category Held %s' % restrict_type)
                self.assertFalse(held_object.manual)
                self.assertFalse(held_object.restricted)

    def test_restrict_method_refuses_held_object_directly(self):
        """A direct call to the method must not erase a held record either."""
        inventory = self._create_inventory('erase')
        held_object = self._object(inventory, self.held_category)
        self._hold(held_object)

        inventory.restrict_method_id.restrict_objects(inventory, held_object)

        self.assertTrue(self.held_category.exists())
        self.assertFalse(held_object.restricted)

    # --- 3. Dry run reports held objects as held ----------------------------

    def test_dry_run_reports_held_objects_separately(self):
        inventory = self._create_inventory('erase', dry_run=True)
        held_object = self._object(inventory, self.held_category)
        self._hold(held_object)

        summary = inventory.with_user(self.officer).restrict_objects()

        self.assertEqual(summary['held'], held_object)
        self.assertEqual(len(summary['would_restrict']), 2)
        self.assertNotIn(held_object, summary['would_restrict'])
        self.assertFalse(summary['restricted'])
        # Nothing changed in a dry run.
        self.assertTrue(self.held_category.exists())
        self.assertTrue(self.free_category_1.exists())
        self.assertTrue(self.free_category_2.exists())
        self.assertFalse(held_object.restricted)

    # --- 4. Expired hold warns but does not release -------------------------

    def test_expired_hold_is_flagged_but_still_in_force(self):
        inventory = self._create_inventory('erase')
        gdpr_object = self._object(inventory, self.held_category)
        yesterday = fields.Date.subtract(fields.Date.today(), days=1)
        self._hold(gdpr_object, reason='Expired dispute', until=yesterday)

        self.assertTrue(gdpr_object.legal_hold_expired)
        self.assertTrue(gdpr_object.legal_hold)
        self.assertEqual(
            self.env['gdpr.object'].search([('legal_hold_expired', '=', True), ('id', '=', gdpr_object.id)]),
            gdpr_object)

        summary = inventory.with_user(self.officer).restrict_objects()

        self.assertTrue(self.held_category.exists(), 'an expired hold must not release itself')
        self.assertFalse(gdpr_object.restricted)
        self.assertEqual(summary['held'], gdpr_object)

    def test_batch_of_only_held_objects_leaves_every_record_alone(self):
        inventory = self._create_inventory('erase')
        for record in (self.held_category, self.free_category_1, self.free_category_2):
            self._hold(self._object(inventory, record))

        summary = inventory.with_user(self.officer).restrict_objects()

        self.assertEqual(len(summary['held']), 3)
        self.assertFalse(summary['would_restrict'])
        self.assertFalse(summary['restricted'])
        self.assertTrue(all(r.exists() for r in (self.held_category, self.free_category_1, self.free_category_2)))
        self.assertEqual(
            len(self.env['gdpr.log'].search([('inventory_id', '=', inventory.id), ('result', '=', 'skipped_hold')])), 3)

    def test_expired_hold_warns_the_responsible_user(self):
        inventory = self._create_inventory('erase')
        gdpr_object = self._object(inventory, self.held_category)
        yesterday = fields.Date.subtract(fields.Date.today(), days=1)
        self._hold(gdpr_object, reason='Expired dispute', until=yesterday)

        self.env['gdpr.object']._cron_warn_expired_holds()

        self.assertTrue(gdpr_object.activity_ids, 'an activity must be scheduled for the officer')
        self.assertTrue(all(a.user_id == self.officer for a in gdpr_object.activity_ids))
        self.assertIn('Expired dispute', ' '.join(gdpr_object.activity_ids.mapped('note')))
        self.assertTrue(gdpr_object.legal_hold, 'the cron must not release the hold')
        self.assertTrue(self.held_category.exists())

    def test_release_is_recorded_and_makes_object_eligible(self):
        inventory = self._create_inventory('erase')
        gdpr_object = self._object(inventory, self.held_category)
        self._hold(gdpr_object)

        gdpr_object.with_user(self.officer).action_release_hold()

        self.assertFalse(gdpr_object.legal_hold)
        self.assertEqual(gdpr_object.legal_hold_released_by, self.officer)
        self.assertTrue(gdpr_object.legal_hold_released_at)

        summary = inventory.with_user(self.officer).restrict_objects()

        self.assertFalse(self.held_category.exists(), 'a released record must be eligible again')
        self.assertIn(gdpr_object, summary['restricted'])
