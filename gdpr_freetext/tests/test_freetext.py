# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Patterns, the bounded scan, and the confirmation that gates everything."""

from odoo.exceptions import ValidationError
from odoo.tests import common, tagged


@tagged("post_install", "-at_install")
class TestPatterns(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Pattern = cls.env["gdpr.field.pattern"]

    def test_five_seeded_patterns(self):
        self.assertEqual(self.Pattern.search_count([]), 5)

    def test_ssn_is_special_with_a_reason(self):
        ssn = self.env.ref("gdpr_freetext.pattern_ssn_se")
        self.assertTrue(ssn.special_category)
        self.assertTrue(ssn.help_note)
        self.assertIn("2018:218", ssn.help_note)

    def test_email_is_not_special(self):
        self.assertFalse(self.env.ref("gdpr_freetext.pattern_email").special_category)

    def test_invalid_regex_is_refused(self):
        with self.assertRaises(ValidationError):
            self.Pattern.create({
                "name": "Broken", "code": "custom", "regex": "([unclosed"})

    def test_special_without_reason_is_refused(self):
        with self.assertRaises(ValidationError):
            self.Pattern.create({
                "name": "Flagged", "code": "custom", "regex": r"\d+",
                "special_category": True})

    def test_seeded_patterns_find_their_data(self):
        ssn = self.env.ref("gdpr_freetext.pattern_ssn_se")
        self.assertEqual(ssn._find_hits("Kontakt: 19850315-1234"), 1)
        self.assertEqual(ssn._find_hits("Inget personnummer här"), 0)

    def test_data_types_are_linked_by_name(self):
        """The data types live in another module; the link is a name lookup."""
        ssn = self.env.ref("gdpr_freetext.pattern_ssn_se")
        if "gdpr.data_type" not in self.env:
            self.skipTest("no data types in this database")
        if not self.env["gdpr.data_type"].search([("name", "=", "Identifierare")]):
            self.skipTest("the seeded data types are not installed")
        self.assertTrue(ssn.data_type_id)


@tagged("post_install", "-at_install")
class TestScan(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Scan = cls.env["gdpr.field.scan"]
        cls.Assessment = cls.env["gdpr.field.assessment"]
        cls.Inventory = cls.env["gdpr.inventory"]

    def _inventory(self, **values):
        base = {
            "name": "Scan partners",
            "category": self.env["gdpr.category"].create({"name": "Kund"}).id,
            "lawsection_id": self.env.ref("gdpr_inventory.lawfullness_contract").id,
            "user_id": self.env.user.id,
            "purpose_limitation": "Test",
            "data_local": True,
            "inventory_model": self.env["ir.model"]._get("res.partner").id,
        }
        base.update(values)
        return self.Inventory.create(base)

    def _partner(self, **values):
        base = {"name": "Kalle Kula", "email": "kalle@example.com"}
        base.update(values)
        return self.env["res.partner"].create(base)

    def test_scan_finds_a_personal_identity_number(self):
        self._partner(ref="19850315-1234")
        inventory = self._inventory()
        ref_field = self.env["ir.model.fields"]._get("res.partner", "ref")
        self.Scan.create({
            "inventory_id": inventory.id,
            "field_ids": [(6, 0, [ref_field.id])],
            "pattern_ids": [(6, 0, [self.env.ref("gdpr_freetext.pattern_ssn_se").id])],
            "sample_size": 50,
        }).action_scan()
        assessment = self.Assessment.search([
            ("inventory_id", "=", inventory.id),
            ("field_id", "=", ref_field.id),
        ])
        self.assertTrue(assessment)
        self.assertGreaterEqual(assessment[0].hit_count, 1)

    def test_sample_size_is_recorded_next_to_the_total(self):
        for _ in range(3):
            self._partner()
        inventory = self._inventory()
        self.Scan.create({
            "inventory_id": inventory.id,
            "sample_size": 2,
        }).action_scan()
        assessment = self.Assessment.search(
            [("inventory_id", "=", inventory.id)], limit=1)
        self.assertEqual(assessment.sample_size, 2)
        self.assertGreaterEqual(assessment.total_records, 3)

    def test_ceiling_is_applied_and_reported(self):
        inventory = self._inventory()
        self.Scan.create({
            "inventory_id": inventory.id,
            "sample_size": 99999,
        }).action_scan()
        assessment = self.Assessment.search(
            [("inventory_id", "=", inventory.id)], limit=1)
        self.assertTrue(assessment.ceiling_applied)
        self.assertLessEqual(assessment.sample_size, 2000)

    def test_zero_hits_is_recorded_not_omitted(self):
        """A zero is a result. An absent row would look like a missed scan."""
        self._partner()
        inventory = self._inventory()
        self.Scan.create({
            "inventory_id": inventory.id,
            "sample_size": 10,
        }).action_scan()
        zero = self.Assessment.search([
            ("inventory_id", "=", inventory.id),
            ("hit_count", "=", 0),
        ])
        self.assertTrue(zero, "a scan with no hits must still record the fields")

    def test_html_is_flattened_before_matching(self):
        """The scan matches text content, not markup.

        The risk is not that a digit string inside an attribute matches — the
        word boundary usually prevents it. It is that markup reaches the
        pattern at all: an attribute value, a CSS rule or a base64 payload can
        contain anything. Flattening first removes the whole class of false
        positives instead of arguing about which ones occur.
        """
        from odoo.tools import html2plaintext
        email = self.env.ref("gdpr_freetext.pattern_email")
        # An address inside an attribute: visible to a naive text scan.
        markup = '<a title="kalle@example.com">Kontakt</a>'
        self.assertEqual(email._find_hits(markup), 1,
                         "the raw markup contains the address")
        self.assertEqual(email._find_hits(html2plaintext(markup)), 0,
                         "the text content does not — and that is what is scanned")
        # An address in a paragraph is found either way.
        visible = '<p>Kontakt: kalle@example.com</p>'
        self.assertEqual(email._find_hits(html2plaintext(visible)), 1)

    def test_unconfirmed_hit_changes_nothing(self):
        self._partner(ref="19850315-1234")
        inventory = self._inventory()
        ref_field = self.env["ir.model.fields"]._get("res.partner", "ref")
        self.Scan.create({
            "inventory_id": inventory.id,
            "field_ids": [(6, 0, [ref_field.id])],
            "sample_size": 10,
        }).action_scan()
        self.assertFalse(inventory.freetext_field_ids)
        self.assertFalse(inventory.classification_conflict)

    def test_confirmed_hit_marks_the_field(self):
        self._partner(ref="19850315-1234")
        inventory = self._inventory()
        ref_field = self.env["ir.model.fields"]._get("res.partner", "ref")
        self.Scan.create({
            "inventory_id": inventory.id,
            "field_ids": [(6, 0, [ref_field.id])],
            "pattern_ids": [(6, 0, [self.env.ref("gdpr_freetext.pattern_ssn_se").id])],
            "sample_size": 10,
        }).action_scan()
        assessment = self.Assessment.search([
            ("inventory_id", "=", inventory.id),
            ("field_id", "=", ref_field.id),
            ("hit_count", ">", 0),
        ])
        assessment.action_confirm()
        self.assertIn(ref_field, inventory.freetext_field_ids)
        self.assertEqual(assessment.confirmed_by_id, self.env.user)

    def test_dismiss_without_reason_is_refused(self):
        self._partner(ref="19850315-1234")
        inventory = self._inventory()
        ref_field = self.env["ir.model.fields"]._get("res.partner", "ref")
        self.Scan.create({
            "inventory_id": inventory.id,
            "field_ids": [(6, 0, [ref_field.id])],
            "sample_size": 10,
        }).action_scan()
        assessment = self.Assessment.search(
            [("inventory_id", "=", inventory.id)], limit=1)
        with self.assertRaises(ValidationError):
            assessment.action_dismiss()

    def test_dismissed_hit_does_not_mark_the_field(self):
        self._partner(ref="19850315-1234")
        inventory = self._inventory()
        ref_field = self.env["ir.model.fields"]._get("res.partner", "ref")
        self.Scan.create({
            "inventory_id": inventory.id,
            "field_ids": [(6, 0, [ref_field.id])],
            "sample_size": 10,
        }).action_scan()
        assessment = self.Assessment.search(
            [("inventory_id", "=", inventory.id), ("hit_count", ">", 0)], limit=1)
        assessment.action_dismiss("Ordernummer, inte personnummer")
        self.assertFalse(inventory.freetext_field_ids)

    # ── The classification conflict ───────────────────────────────

    def test_conflict_is_computed_and_searchable(self):
        self._partner(ref="19850315-1234")
        inventory = self._inventory(type_of_personal_data="general")
        ref_field = self.env["ir.model.fields"]._get("res.partner", "ref")
        self.Scan.create({
            "inventory_id": inventory.id,
            "field_ids": [(6, 0, [ref_field.id])],
            "pattern_ids": [(6, 0, [self.env.ref("gdpr_freetext.pattern_ssn_se").id])],
            "sample_size": 10,
        }).action_scan()
        assessment = self.Assessment.search([
            ("inventory_id", "=", inventory.id), ("hit_count", ">", 0)], limit=1)
        assessment.action_confirm()
        inventory.invalidate_recordset()
        self.assertTrue(inventory.classification_conflict)
        found = self.Inventory.search([("classification_conflict", "=", True)])
        self.assertIn(inventory, found)
        self.assertNotIn(inventory, self.Inventory.search(
            [("classification_conflict", "=", False)]))

    def test_classification_is_never_written(self):
        self._partner(ref="19850315-1234")
        inventory = self._inventory(type_of_personal_data="general")
        ref_field = self.env["ir.model.fields"]._get("res.partner", "ref")
        self.Scan.create({
            "inventory_id": inventory.id,
            "field_ids": [(6, 0, [ref_field.id])],
            "pattern_ids": [(6, 0, [self.env.ref("gdpr_freetext.pattern_ssn_se").id])],
            "sample_size": 10,
        }).action_scan()
        self.Assessment.search([
            ("inventory_id", "=", inventory.id), ("hit_count", ">", 0)
        ], limit=1).action_confirm()
        inventory.invalidate_recordset()
        self.assertEqual(inventory.type_of_personal_data, "general")

    def test_correctly_classified_inventory_is_not_a_conflict(self):
        self._partner(ref="19850315-1234")
        inventory = self._inventory(type_of_personal_data="special")
        ref_field = self.env["ir.model.fields"]._get("res.partner", "ref")
        self.Scan.create({
            "inventory_id": inventory.id,
            "field_ids": [(6, 0, [ref_field.id])],
            "pattern_ids": [(6, 0, [self.env.ref("gdpr_freetext.pattern_ssn_se").id])],
            "sample_size": 10,
        }).action_scan()
        self.Assessment.search([
            ("inventory_id", "=", inventory.id), ("hit_count", ">", 0)
        ], limit=1).action_confirm()
        inventory.invalidate_recordset()
        self.assertFalse(inventory.classification_conflict)
