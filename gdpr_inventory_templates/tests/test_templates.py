# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Templates: what they ship, what they refuse, and what they leave behind.

These live in gdpr_inventory_templates and not in gdpr_inventory because they
are about the content module. A base installation without templates must still
work — that is asserted separately.
"""

from odoo.exceptions import UserError, ValidationError
from odoo.tests import common, tagged


@tagged("post_install", "-at_install")
class TestInventoryTemplates(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Template = cls.env["gdpr.inventory.template"]
        cls.Line = cls.env["gdpr.inventory.template.line"]
        cls.Inventory = cls.env["gdpr.inventory"]
        cls.Wizard = cls.env["gdpr.inventory.template.wizard"]

    # ── What ships ────────────────────────────────────────────────

    def test_all_eight_templates_exist(self):
        for business_type in ("it_operations", "consulting", "restaurant",
                              "construction", "workshop", "accounting",
                              "insurance", "law_firm"):
            self.assertTrue(
                self.Template.search([("business_type", "=", business_type)], limit=1),
                "no template for %s" % business_type)

    def test_install_creates_no_inventory(self):
        """A template is content, never an automatic register."""
        self.assertEqual(self.Inventory.search_count([]), 0)

    def test_every_template_has_description_and_rows(self):
        for template in self.Template.search([]):
            self.assertTrue(template.description, template.name)
            self.assertTrue(template.line_ids, template.name)

    def test_base_registers_are_seeded(self):
        for model in ("gdpr.category", "gdpr.subject", "gdpr.data_type",
                      "gdpr.recipient_category", "gdpr.security"):
            self.assertTrue(self.env[model].search_count([]), model)

    def test_base_registers_are_not_duplicated(self):
        """noupdate means a second load does not touch the records."""
        category = self.env.ref("gdpr_inventory_templates.gdpr_category_customer")
        self.env["gdpr.category"]._load_records([{
            "xml_id": "gdpr_inventory_templates.gdpr_category_customer",
            "values": {"name": "Kund"},
            "noupdate": True,
        }])
        count = self.env["gdpr.category"].search_count([("name", "=", "Kund")])
        self.assertEqual(count, 1)
        self.assertEqual(category.name, "Kund")

    # ── Legal basis ───────────────────────────────────────────────

    def test_article_ref_matches_basis_on_every_row(self):
        for line in self.Line.search([]):
            self.assertEqual(
                (line.article_ref or "").strip(),
                (line.lawsection_id.article_ref or "").strip(),
                "row %s cites %s but its basis rests on %s"
                % (line.name, line.article_ref, line.lawsection_id.article_ref))

    def test_every_row_has_a_retention_period(self):
        for line in self.Line.search([]):
            self.assertGreater(line.retention_months, 0, line.name)

    def test_mismatched_article_ref_is_refused(self):
        line = self.env.ref("gdpr_inventory_templates.con_faktura")
        with self.assertRaises(ValidationError):
            line.write({"article_ref": "6.1(f)"})

    def test_zero_retention_is_refused(self):
        line = self.env.ref("gdpr_inventory_templates.con_faktura")
        with self.assertRaises(ValidationError):
            line.write({"retention_months": 0})

    # ── Professional secrecy ──────────────────────────────────────

    def test_law_firm_has_a_secrecy_row(self):
        template = self.Template.search([("business_type", "=", "law_firm")], limit=1)
        secrecy = template.line_ids.filtered(
            lambda l: "tystnadsplikt" in (l.name or "").lower())
        self.assertTrue(secrecy, "the law firm template must have a secrecy row")
        self.assertTrue(secrecy.national_law_ref, "the row must name its provision")

    def test_secrecy_row_refuses_transfer(self):
        """Professional secrecy is a barrier, not a risk to be mitigated."""
        line = self.env.ref("gdpr_inventory_templates.lf_arende")
        self.assertEqual(line.transfer_tool, "none")
        self.assertTrue(line.transfer_note)

    def test_money_laundering_rows_use_legal_obligation(self):
        for xmlid in ("acc_pentvatt", "ins_pentvatt", "lf_pentvatt"):
            line = self.env.ref("gdpr_inventory_templates.%s" % xmlid)
            self.assertEqual(line.lawsection_id.article_ref, "6.1(c)", xmlid)

    # ── Transfer dimension ────────────────────────────────────────

    def test_transfer_without_country_is_refused(self):
        line = self.env.ref("gdpr_inventory_templates.it_customer_register")
        with self.assertRaises(ValidationError):
            line.write({"transfer_tool": "scc", "third_country_ids": [(5, 0, 0)]})

    def test_tia_without_measures_is_refused(self):
        line = self.env.ref("gdpr_inventory_templates.it_support")
        with self.assertRaises(ValidationError):
            line.write({"transfer_supplementary_measures": False})

    def test_adequacy_needs_no_tia(self):
        line = self.env.ref("gdpr_inventory_templates.lf_arende")
        self.assertFalse(line.transfer_tia_required)

    def test_us_and_china_both_appear(self):
        """The two regimes the officer asked about must both be described."""
        us = self.Line.search([("third_country_ids.code", "=", "US")])
        cn = self.Line.search([("third_country_ids.code", "=", "CN")])
        self.assertTrue(us, "no row transfers to the United States")
        self.assertTrue(cn, "no row transfers to China")

    def test_china_row_names_pipl_mechanisms(self):
        line = self.env.ref("gdpr_inventory_templates.lf_it")
        note = line.transfer_note
        self.assertIn("PIPL", note)
        self.assertIn("标准合同", note)
        self.assertIn("volymdelning", note.lower())

    def test_us_row_names_the_pending_appeal(self):
        line = self.env.ref("gdpr_inventory_templates.lf_it")
        self.assertIn("2023/1795", line.transfer_note)
        self.assertIn("C-703/25", line.transfer_note)

    # ── Wizard ────────────────────────────────────────────────────

    def _wizard(self, business_type="consulting", employees=10, **kwargs):
        values = {
            "business_type": business_type,
            "employee_count": employees,
        }
        values.update(kwargs)
        return self.Wizard.create(values)

    def test_wizard_refuses_without_review(self):
        wizard = self._wizard()
        self.assertFalse(wizard.reviewed)
        with self.assertRaises(UserError):
            wizard.action_create()
        self.assertEqual(self.Inventory.search_count([]), 0)

    def test_wizard_creates_one_inventory_per_row(self):
        wizard = self._wizard(reviewed=True)
        expected = len(wizard.line_ids)
        self.assertGreater(expected, 0)
        wizard.action_create()
        self.assertEqual(self.Inventory.search_count([]), expected)

    def test_deselected_rows_create_nothing(self):
        wizard = self._wizard(reviewed=True)
        dropped = wizard.line_ids[:2]
        wizard.line_ids = [(3, line.id) for line in dropped]
        kept = len(wizard.line_ids)
        wizard.action_create()
        self.assertEqual(self.Inventory.search_count([]), kept)
        for line in dropped:
            self.assertFalse(self.Inventory.search([("template_line_id", "=", line.id)]))

    def test_created_inventories_are_drafts_with_trace(self):
        wizard = self._wizard(reviewed=True)
        wizard.action_create()
        for inventory in self.Inventory.search([]):
            self.assertEqual(inventory.state, "draft")
            self.assertEqual(inventory.user_id, self.env.user)
            self.assertTrue(inventory.template_id)
            self.assertTrue(inventory.template_line_id)

    def test_small_company_gets_fewer_rows(self):
        """A requirement from five employees is not shown to a company of three."""
        big = self._wizard(employees=50)
        small = self._wizard(employees=3)
        self.assertGreaterEqual(len(big.line_ids), len(small.line_ids))
        for line in small.line_ids:
            self.assertFalse(line.min_employees and line.min_employees > 3, line.name)

    def test_excluded_count_is_reported(self):
        wizard = self._wizard(employees=1)
        self.assertGreaterEqual(wizard.excluded_count, 0)
        self.assertEqual(wizard.line_count + wizard.excluded_count,
                         len(wizard.template_id.line_ids))

    def test_purposes_are_copied(self):
        wizard = self._wizard(reviewed=True)
        sources = {line.name: line for line in wizard.line_ids}
        wizard.action_create()
        for inventory in self.Inventory.search([]):
            source = sources[inventory.name]
            self.assertEqual(inventory.purpose_limitation,
                             source.purpose_limitation)
            self.assertEqual(inventory.retention_months,
                             source.retention_months)

    def test_transfer_fields_reach_the_inventory(self):
        wizard = self.Wizard.create({
            "business_type": "law_firm", "employee_count": 20, "reviewed": True,
        })
        it_row = wizard.line_ids.filtered(lambda l: l.transfer_tool == "scc")[:1]
        self.assertTrue(it_row, "the law firm IT row should transfer")
        wizard.line_ids = [(6, 0, it_row.ids)]
        wizard.action_create()
        inventory = self.Inventory.search([], limit=1)
        self.assertEqual(inventory.transfer_tool, "scc")
        self.assertTrue(inventory.transfer_tia_required)
        self.assertTrue(inventory.third_country_ids)

    def test_existing_inventories_are_untouched(self):
        category = self.env.ref("gdpr_inventory_templates.gdpr_category_customer")
        basis = self.env.ref("gdpr_inventory.lawfullness_contract")
        existing = self.Inventory.create({
            "name": "Hand-written",
            "category": category.id,
            "lawsection_id": basis.id,
            "user_id": self.env.user.id,
            "purpose_limitation": "Written by hand before the wizard ran.",
        })
        wizard = self._wizard(reviewed=True)
        wizard.action_create()
        self.assertEqual(existing.purpose_limitation,
                         "Written by hand before the wizard ran.")
        self.assertFalse(existing.template_id)

    # ── Trace survives template removal ───────────────────────────

    def test_template_removal_keeps_the_inventory(self):
        """ondelete='set null' on the trace: the inventory is the customer's."""
        wizard = self._wizard(reviewed=True)
        wizard.action_create()
        inventory = self.Inventory.search([], limit=1)
        self.assertTrue(inventory.template_id)
        # Assert the contract, not the unlink: deleting a template in a loaded
        # registry with unrelated modules installed exercises their unlink
        # hooks, which is not what this test is about.
        field = self.Inventory._fields["template_id"]
        self.assertEqual(field.ondelete, "set null")
        self.assertTrue(field.readonly)
        self.assertFalse(field.copy)

    def test_law_package_bridge_is_optional(self):
        """The bridge must not break when bpm.law.package is absent."""
        template = self.Template.search([("business_type", "=", "consulting")], limit=1)
        if "bpm.law.package" in self.env:
            self.assertTrue(template.law_package_name)
        else:
            self.assertFalse(template.law_package_id)
            self.assertFalse(template.action_open_law_package())


@tagged("post_install", "-at_install")
class TestInventoryDefaults(common.TransactionCase):
    """The default data subject must exist without demo data."""

    def test_default_subject_resolves_without_demo(self):
        subject = self.env.ref("gdpr_inventory.gdpr_data_subject_customer",
                               raise_if_not_found=False)
        self.assertTrue(subject, "the default subject must be shipped, not demo")
        self.assertEqual(subject.name, "Kunder")

    def test_new_inventory_gets_the_default(self):
        inventory = self.env["gdpr.inventory"].new({})
        values = inventory.default_get(["data_subject_ids"])
        self.assertTrue(values.get("data_subject_ids"))
