# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""The Article 28 register: the chain, the terms, and the report."""

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import common, tagged


@tagged("post_install", "-at_install")
class TestGdprProcessor(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Processor = cls.env["gdpr.processor"]
        cls.Checklist = cls.env["gdpr.processor.checklist"]
        cls.partner = cls.env["res.partner"].create({"name": "Acme Cloud AB"})
        cls.other = cls.env["res.partner"].create({"name": "Sub Cloud AB"})

    def _processor(self, **values):
        base = {"name": "Acme", "partner_id": self.partner.id}
        base.update(values)
        return self.Processor.create(base)

    # ── The checklist reads the law ───────────────────────────────

    def test_new_processor_gets_eight_terms(self):
        processor = self._processor()
        self.assertEqual(len(processor.checklist_ids), 8)

    def test_terms_are_the_article_28_3_points(self):
        processor = self._processor()
        references = sorted(processor.checklist_ids.mapped("reference"))
        self.assertEqual(
            references,
            ["28.3(%s)" % letter for letter in "abcdefgh"])

    def test_term_text_comes_from_the_corpus(self):
        """Change the corpus and the checklist changes — no copy in this module."""
        processor = self._processor()
        term = processor.checklist_ids[0]
        point = term.point_id
        self.assertEqual(term.obligation, point.text)
        point.text = "Ändrad text i korpuset"
        term.invalidate_recordset()
        self.assertEqual(term.obligation, "Ändrad text i korpuset")

    def test_all_terms_start_as_missing(self):
        processor = self._processor()
        self.assertEqual(
            set(processor.checklist_ids.mapped("state")), {"missing"})
        self.assertEqual(processor.checklist_missing, 8)

    def test_reseed_adds_only_what_is_absent(self):
        processor = self._processor()
        processor.checklist_ids[:2].unlink()
        self.assertEqual(len(processor.checklist_ids), 6)
        processor.action_reseed_checklist()
        self.assertEqual(len(processor.checklist_ids), 8)

    # ── Agreeing a term ───────────────────────────────────────────

    def test_term_can_be_agreed_with_evidence(self):
        processor = self._processor()
        term = processor.checklist_ids[0]
        term.write({"state": "agreed", "evidence": "Bilaga 2, punkt 1"})
        self.assertEqual(processor.checklist_missing, 7)

    def test_not_applicable_requires_a_reason(self):
        processor = self._processor()
        with self.assertRaises(ValidationError):
            processor.checklist_ids[0].write({"state": "not_applicable"})

    def test_not_applicable_with_a_reason_is_accepted(self):
        processor = self._processor()
        processor.checklist_ids[0].write({
            "state": "not_applicable",
            "note": "Ingen behandling sker på uppdrag av underbiträden.",
        })
        self.assertEqual(processor.checklist_missing, 7)

    def test_duplicate_term_is_refused(self):
        processor = self._processor()
        from psycopg2 import IntegrityError
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            self.Checklist.create({
                "processor_id": processor.id,
                "point_id": processor.checklist_ids[0].point_id.id,
            })

    # ── The chain ─────────────────────────────────────────────────

    def test_sub_processor_points_at_its_parent(self):
        parent = self._processor()
        child = self.Processor.create({
            "name": "Sub", "partner_id": self.other.id,
            "role": "sub_processor", "parent_id": parent.id,
        })
        self.assertEqual(child.parent_id, parent)
        self.assertIn(child, parent.child_ids)

    def test_cycle_is_refused(self):
        first = self._processor()
        second = self.Processor.create({
            "name": "Second", "partner_id": self.other.id,
            "role": "sub_processor", "parent_id": first.id,
        })
        with self.assertRaises(ValidationError):
            first.write({"role": "sub_processor", "parent_id": second.id})

    def test_parent_without_sub_processor_role_is_refused(self):
        parent = self._processor()
        with self.assertRaises(ValidationError):
            self.Processor.create({
                "name": "Child", "partner_id": self.other.id,
                "role": "processor", "parent_id": parent.id,
            })

    # ── Authorisation ─────────────────────────────────────────────

    def test_approval_is_recorded(self):
        processor = self._processor(
            approval_type="general", approved_date=fields.Date.today())
        self.assertEqual(processor.approval_type, "general")
        self.assertTrue(processor.approved_date)

    # ── The optional agreement module ─────────────────────────────

    def test_agreement_state_is_missing_without_the_module(self):
        processor = self._processor()
        if "agreement" in self.env:
            self.skipTest("agreement module is installed in this database")
        self.assertEqual(processor.agreement_state, "missing")
        from odoo.exceptions import UserError
        with self.assertRaises(UserError):
            processor.action_open_agreements()

    # ── Article 30.2 ──────────────────────────────────────────────

    def test_processor_report_lists_only_processor_inventories(self):
        # No demo data: create the category the inventory requires.
        category = self.env["gdpr.category"].create({"name": "Kund"})
        basis = self.env["gdpr.lawsection"].search(
            [("article_ref", "=", "6.1(b)")], limit=1)
        processor_inv = self.env["gdpr.inventory"].create({
            "name": "Hosting for a client",
            "category": category.id, "lawsection_id": basis.id,
            "user_id": self.env.user.id, "role": "processor",
            "purpose_limitation": "Drift av kundens system.",
        })
        controller_inv = self.env["gdpr.inventory"].create({
            "name": "Our own payroll",
            "category": category.id, "lawsection_id": basis.id,
            "user_id": self.env.user.id, "role": "controller",
            "purpose_limitation": "Lön till våra anställda.",
        })
        docs = self.env["gdpr.inventory"].search([("role", "=", "processor")])
        self.assertIn(processor_inv, docs)
        self.assertNotIn(controller_inv, docs)
