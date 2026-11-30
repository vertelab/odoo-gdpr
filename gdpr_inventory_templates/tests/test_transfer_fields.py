# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""De två överföringsfälten är nu ett.

`transfer_supplementary_measures` (här) är en spegel av `transfer_safeguards`
(i gdpr_inventory). Testerna nedan bevakar att spegeln faktiskt speglar, att
wizarden når det kanoniska fältet, och att rapporten läser samma värde — det
senare var buggen som ändringen finns för.
"""

from odoo.tests import common, tagged


@tagged("post_install", "-at_install")
class TestTransferFieldsUnified(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Inventory = cls.env["gdpr.inventory"]
        cls.Wizard = cls.env["gdpr.inventory.template.wizard"]
        cls.Category = cls.env["gdpr.category"]
        cls.Lawsection = cls.env["gdpr.lawsection"]

    def _inventory(self, **values):
        base = {
            "name": "Test processing",
            "category": self.Category.search([], limit=1).id,
            "user_id": self.env.user.id,
            "purpose_limitation": "Test",
            "lawsection_id": self.Lawsection.search(
                [("article_ref", "=", "6.1(f)")], limit=1).id,
        }
        base.update(values)
        return self.Inventory.create(base)

    # ── Spegeln ────────────────────────────────────────────────

    def test_write_through_mirror_reaches_canonical(self):
        """Writing the alias must write the canonical field, not a copy."""
        inv = self._inventory()
        inv.write({"transfer_supplementary_measures": "End-to-end encryption"})
        self.assertEqual(inv.transfer_safeguards, "End-to-end encryption")

    def test_write_canonical_reaches_mirror(self):
        inv = self._inventory()
        inv.write({"transfer_safeguards": "SCCs plus a TIA"})
        self.assertEqual(inv.transfer_supplementary_measures, "SCCs plus a TIA")

    def test_fields_are_the_same_storage(self):
        """The mirror is a related field, not an independent column."""
        field = self.Inventory._fields["transfer_supplementary_measures"]
        self.assertEqual(field.related, "transfer_safeguards")
        self.assertTrue(field.store, "the mirror must be searchable")
        self.assertFalse(field.translate,
                         "a stored translated related field computes wrong in "
                         "other languages; the canonical field carries the "
                         "translation")

    def test_mirror_is_searchable(self):
        """store=True exists so the old name can still be filtered on."""
        inv = self._inventory()
        inv.transfer_safeguards = "Kryptering med nyckel i EU"
        found = self.Inventory.search(
            [("transfer_supplementary_measures", "ilike", "Kryptering")])
        self.assertIn(inv, found)

    # ── Wizarden ────────────────────────────────────────────────

    def test_wizard_writes_the_canonical_field(self):
        """The wizard writes the alias; the canonical field must receive it."""
        wizard = self.Wizard.create({
            "business_type": "consulting",
            "employee_count": 10,
            "reviewed": True,
        })
        wizard.action_create()
        created = self.Inventory.search([])
        self.assertTrue(created, "the wizard created no inventories")
        with_transfer = created.filtered(
            lambda i: i.transfer_supplementary_measures)
        self.assertTrue(
            with_transfer,
            "no inventory received supplementary measures from the template")
        for inv in with_transfer:
            self.assertEqual(
                inv.transfer_safeguards,
                inv.transfer_supplementary_measures,
                "the canonical field and the mirror disagree on %s" % inv.id)

    # ── Rapporten ────────────────────────────────────────────────

    def test_ropa_reads_what_the_wizard_wrote(self):
        """The bug this change fixes: the report column was empty."""
        wizard = self.Wizard.create({
            "business_type": "it_operations",
            "employee_count": 10,
            "reviewed": True,
        })
        wizard.action_create()
        created = self.Inventory.search(
            [("transfer_tia_required", "=", True)])
        self.assertTrue(created, "no TIA row was created")

        # The report builds its rows from ongoing inventories. The tier bridge
        # guards that transition (reviewer group: group_gdpr_officer), so the
        # inventory is validated by an officer before the write — sudo() is the
        # administrator, who holds every manager group by construction.
        # The tier bridge guards the transition to ongoing; the reviewer group
        # is group_gdpr_officer and a review only reaches an ACTIVE member.
        # A dedicated officer is created rather than reusing the test user,
        # whose group membership is not ours to assume.
        officer = self.env["res.users"].create({
            "name": "Tier Officer",
            "login": "tier.officer@example.com",
            "groups_id": [(6, 0, [
                self.env["ir.model.data"]._xmlid_to_res_id("base.group_user"),
                self.env["ir.model.data"]._xmlid_to_res_id(
                    "gdpr_inventory.group_gdpr_officer"),
            ])],
        })
        if "review_ids" in self.Inventory._fields:
            for inventory in created:
                inventory.with_user(officer).request_validation()
                inventory.with_user(officer).validate_tier()
        created.with_user(officer).write({"state": "ongoing"})
        rows = self.env["report.gdpr_inventory.gdpr_ropa_report"]._rows()
        by_name = {row["name"]: row for row in rows}
        for inv in created:
            row = by_name.get(inv.name)
            self.assertIsNotNone(row, "inventory %s missing from the register" % inv.name)
            self.assertTrue(
                row["safeguards"],
                "the Article 30.1(e) column is empty for %r even though the "
                "wizard wrote supplementary measures" % inv.name)

    # ── En inmatningspunkt per form ───────────────────────────────

    def test_only_one_input_per_form(self):
        """Both names store one value; a form must not show both."""
        arch = self.Inventory.get_view(view_type="form")["arch"]
        # get_view() returns the arch as bytes in Odoo 18.
        if isinstance(arch, bytes):
            arch = arch.decode()
        self.assertIn("transfer_safeguards", arch)
        # The mirror may appear as a related field, but the template view
        # must point at the canonical name — otherwise the same value has
        # two inputs in one form.
        view = self.env.ref(
            "gdpr_inventory_templates.view_gdpr_inventory_form_template",
            raise_if_not_found=False)
        if view:
            view_arch = view.arch
            if isinstance(view_arch, bytes):
                view_arch = view_arch.decode()
            self.assertNotIn("transfer_supplementary_measures", view_arch,
                             "the template view must not add a second input "
                             "for the same value")
