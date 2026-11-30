# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Clearing fields, keeping the record.

The defect this covers: `_restrict_pseudo()` wrote `False` into every field in
`fields_ids` that `pseudo_values` did not name. In a Char that is empty; in an
Integer it is 0, which is a value; in a Selection an invalid key; in a Boolean
the decision "no". And there was no method at all for keeping a record while
removing the data in it.
"""

from odoo.exceptions import UserError, ValidationError
from odoo.tests import common, tagged


@tagged("post_install", "-at_install")
class TestEmptyValue(common.TransactionCase):
    """The value that means "nothing", per field type."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Method = cls.env["gdpr.restrict_method"]

    def _field(self, model, name):
        return self.env["ir.model.fields"]._get(model, name)

    def test_char_is_false(self):
        self.assertIs(self.Method._empty_value(self._field("res.partner", "name")), False)

    def test_integer_is_skipped_not_zeroed(self):
        """False in a numeric column is 0, so an Integer is never written.

        This deviates from the design, which said an optional Integer could be
        set to False. Odoo maps False to 0, so that would put a number in the
        column rather than emptying it. There is no empty value for a numeric
        type; leaving it alone is the only honest choice.
        """
        value = self.Method._empty_value(self._field("res.partner", "color"))
        self.assertIs(value, self.Method.SKIP)

    def test_boolean_is_skipped(self):
        field = self._field("res.partner", "active")
        self.assertIs(self.Method._empty_value(field), self.Method.SKIP)

    def test_required_field_is_skipped(self):
        # A required column cannot be emptied. res.company.name is required in
        # both ir.model.fields and the live ORM definition.
        field = self._field("res.company", "name")
        self.assertTrue(field.required)
        self.assertIs(self.Method._empty_value(field), self.Method.SKIP)

    def test_selection_is_false_when_optional(self):
        field = self._field("res.partner", "type")
        self.assertIs(self.Method._empty_value(field), False)

    def test_date_is_false(self):
        field = self._field("res.partner", "create_date")
        self.assertIs(self.Method._empty_value(field), False)


@tagged("post_install", "-at_install")
class TestFieldClearing(common.TransactionCase):
    """The `fields` method: the record survives, the data does not."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # restrict_objects() commits between flagging and restricting by
        # design. The TransactionCase cursor forbids a real commit, so it is
        # stubbed to a flush — the same pattern test_legal_hold uses.
        cls.classPatch(cls.cr, "commit", lambda *args, **kwargs: cls.env.flush_all())
        cls.Inventory = cls.env["gdpr.inventory"]
        cls.Object = cls.env["gdpr.object"]
        cls.method = cls.env.ref("gdpr_inventory.restrict_method_fields")
        # restrict_objects() and action_set_hold() are officer-only. The test
        # user runs as an officer here; the test that needs a NON-officer
        # creates one explicitly (test_access_failure_is_reported_not_swallowed).
        cls.env.user.groups_id |= cls.env.ref("gdpr_inventory.group_gdpr_officer")

    def _inventory(self, **values):
        base = {
            "name": "Clear partner names",
            "category": self.env["gdpr.category"].create({"name": "Kund"}).id,
            "lawsection_id": self.env.ref("gdpr_inventory.lawfullness_contract").id,
            "user_id": self.env.user.id,
            "purpose_limitation": "Test",
            "data_local": True,
            "restrict_method_id": self.method.id,
            "inventory_model": self.env["ir.model"]._get("res.partner").id,
            # dry_run defaults to True. A test that asserts an outcome must
            # turn it off, or it is testing the report and not the run.
            "dry_run": False,
        }
        base.update(values)
        return self.Inventory.create(base)

    def _partner(self, **values):
        base = {"name": "Kalle Kula", "email": "kalle@example.com"}
        base.update(values)
        return self.env["res.partner"].create(base)

    def _object(self, inventory, partner):
        return self.Object.create({
            "gdpr_id": inventory.id,
            "object_id": "%s,%s" % ("res.partner", partner.id),
            "partner_id": partner.id,
        })

    def test_record_survives_and_field_is_cleared(self):
        # res.partner.name carries a check constraint, so it cannot be emptied.
        # Email is the honest example of a clearable personal-data field.
        inventory = self._inventory()
        partner = self._partner()
        field = self.env["ir.model.fields"]._get("res.partner", "email")
        inventory.fields_ids = [(4, field.id)]
        obj = self._object(inventory, partner)
        self.method._restrict_fields(inventory, obj)
        self.assertTrue(partner.exists())
        self.assertFalse(partner.email)
        self.assertEqual(partner.name, "Kalle Kula", "only the named field is cleared")

    def test_object_is_marked_fields_restricted_not_restricted(self):
        inventory = self._inventory()
        partner = self._partner()
        field = self.env["ir.model.fields"]._get("res.partner", "email")
        inventory.fields_ids = [(4, field.id)]
        obj = self._object(inventory, partner)
        self.method._restrict_fields(inventory, obj)
        obj.invalidate_recordset()
        self.assertTrue(obj.fields_restricted)
        self.assertFalse(obj.restricted)
        self.assertEqual(obj.fields_restricted_by, self.env.user)

    def test_boolean_is_left_alone(self):
        """A Boolean is refused at configuration, so it never reaches a run.

        The constraint is the guard; this test asserts that the guard exists
        rather than pretending a Boolean can be cleared safely.
        """
        inventory = self._inventory()
        field = self.env["ir.model.fields"]._get("res.partner", "active")
        if not field:
            self.skipTest("res.partner has no active field in this version")
        with self.assertRaises(ValidationError):
            inventory.fields_ids = [(4, field.id)]

    def test_integer_is_not_written(self):
        """An Integer is left alone: False would become 0, a value.

        Nothing is written, so the object is not marked — and that is correct:
        a run that changed nothing must not claim it did.
        """
        inventory = self._inventory()
        partner = self._partner(color=7)
        field = self.env["ir.model.fields"]._get("res.partner", "color")
        inventory.fields_ids = [(4, field.id)]
        obj = self._object(inventory, partner)
        self.method._restrict_fields(inventory, obj)
        partner.invalidate_recordset()
        self.assertEqual(partner.color, 7, "an Integer must not be zeroed")
        self.assertFalse(obj.fields_restricted,
                         "nothing was cleared, so nothing is claimed")

    def test_pseudo_no_longer_zeroes_an_integer(self):
        pseudo = self.env.ref("gdpr_inventory.restrict_method_pseudo")
        inventory = self._inventory(restrict_method_id=pseudo.id)
        partner = self._partner(color=7)
        color = self.env["ir.model.fields"]._get("res.partner", "color")
        email = self.env["ir.model.fields"]._get("res.partner", "email")
        inventory.fields_ids = [(6, 0, [color.id, email.id])]
        obj = self._object(inventory, partner)
        pseudo._restrict_pseudo(inventory, obj)
        partner.invalidate_recordset()
        self.assertEqual(partner.color, 7, "pseudo must not write 0 into an Integer")
        self.assertFalse(partner.email, "but it must still clear a Char")

    def test_pseudo_still_clears_a_char(self):
        pseudo = self.env.ref("gdpr_inventory.restrict_method_pseudo")
        inventory = self._inventory(restrict_method_id=pseudo.id)
        partner = self._partner()
        field = self.env["ir.model.fields"]._get("res.partner", "email")
        inventory.fields_ids = [(4, field.id)]
        obj = self._object(inventory, partner)
        pseudo._restrict_pseudo(inventory, obj)
        self.assertFalse(partner.email)

    # ── The constraint ────────────────────────────────────────────

    def test_required_field_is_refused(self):
        # `res.partner.name` is NOT required in the ORM — it only has a check
        # constraint — so it is the wrong example. `res.company.name` is
        # required in both places.
        inventory = self._inventory(
            inventory_model=self.env["ir.model"]._get("res.company").id)
        field = self.env["ir.model.fields"]._get("res.company", "name")
        self.assertTrue(field.required)
        with self.assertRaises(ValidationError):
            inventory.fields_ids = [(4, field.id)]

    def test_id_is_refused(self):
        inventory = self._inventory()
        field = self.env["ir.model.fields"]._get("res.partner", "id")
        with self.assertRaises(ValidationError):
            inventory.fields_ids = [(4, field.id)]

    def test_boolean_is_refused_at_configuration(self):
        inventory = self._inventory()
        field = self.env["ir.model.fields"]._get("res.partner", "active")
        with self.assertRaises(ValidationError):
            inventory.fields_ids = [(4, field.id)]

    def test_constraint_does_not_apply_to_erase(self):
        erase = self.env.ref("gdpr_inventory.restrict_method_erase")
        inventory = self._inventory(restrict_method_id=erase.id)
        field = self.env["ir.model.fields"]._get("res.partner", "name")
        inventory.fields_ids = [(4, field.id)]
        self.assertIn(field, inventory.fields_ids)

    # ── The run ───────────────────────────────────────────────────

    def test_run_logs_fields_restricted(self):
        partner = self._partner()
        inventory = self._inventory(
            restrict_domain="[('id', 'in', [%s])]" % partner.id)
        email = self.env["ir.model.fields"]._get("res.partner", "email")
        inventory.fields_ids = [(4, email.id)]
        obj = self._object(inventory, partner)
        inventory.restrict_domain = "[('id', 'in', [%s])]" % partner.id
        summary = inventory.restrict_objects()
        self.assertIn(obj, summary["fields_restricted"])
        self.assertFalse(obj.restricted)
        log = self.env["gdpr.log"].search(
            [("inventory_id", "=", inventory.id),
             ("result", "=", "fields_restricted")])
        self.assertTrue(log)

    def test_held_record_is_not_cleared(self):
        inventory = self._inventory()
        partner = self._partner()
        obj = self._object(inventory, partner)
        obj.action_set_hold("Under dispute")
        inventory.restrict_domain = "[('id', 'in', [%s])]" % partner.id
        summary = inventory.restrict_objects()
        self.assertIn(obj, summary["held"])
        self.assertEqual(partner.name, "Kalle Kula", "a held record must not be touched")

    def test_access_failure_is_reported_not_swallowed(self):
        """No sudo(): a record the user cannot write is a failure, not a success."""
        partner = self._partner()
        inventory = self._inventory(
            restrict_domain="[('id', 'in', [%s])]" % partner.id)
        email = self.env["ir.model.fields"]._get("res.partner", "email")
        inventory.fields_ids = [(4, email.id)]
        obj = self._object(inventory, partner)
        # A user with no write access on res.partner.
        user = self.env["res.users"].create({
            "name": "Officer", "login": "officer_clear_test",
            "groups_id": [(6, 0, [
                self.env.ref("base.group_user").id,
                self.env.ref("gdpr_inventory.group_gdpr_officer").id,
                # The inventory is defined in terms of ir.model and ir.model.
                # .fields, and reading those requires Access Rights. Without it
                # the run fails while READING the model definition — a
                # different question from the one this test asks, which is
                # about the write on the target record.
                self.env.ref("base.group_system").id,
            ])],
        })
        inventory.user_id = user
        inventory.restrict_domain = "[('id', 'in', [%s])]" % partner.id
        summary = inventory.with_user(user).restrict_objects()
        self.assertIn(obj, summary["failed"])
        self.assertFalse(obj.fields_restricted)
