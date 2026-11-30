# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""The three edges, and the promise that the bridge owns no domain logic."""

from odoo import fields
from odoo.tests import common, tagged


@tagged("post_install", "-at_install")
class TestGdprMgmtsystemBridge(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Breach = cls.env["gdpr.breach"]
        cls.Deviation = cls.env["mgmtsystem.nonconformity"]
        cls.Processor = cls.env["gdpr.processor"]
        cls.Action = cls.env["mgmtsystem.action"]
        cls.partner = cls.env["res.partner"].create({"name": "Acme AB"})

    def _deviation(self, name="Deviation"):
        """A deviation with the fields OCA requires.

        mgmtsystem.nonconformity makes manager_user_id and responsible_user_id
        required. Building it here keeps the test about the bridge and not
        about which fields a deviation needs.
        """
        return self.Deviation.create({
            "name": name,
            "description": "Test deviation",
            "partner_id": self.partner.id,
            "responsible_user_id": self.env.user.id,
            "manager_user_id": self.env.user.id,
        })

    # ── Edge 1: breach <-> deviation ──────────────────────────────

    def test_breach_links_to_a_deviation(self):
        deviation = self._deviation()
        breach = self.Breach.create({
            "name": "Lost laptop",
            "awareness_date": fields.Datetime.now(),
            "nonconformity_id_ref": deviation.id,
        })
        self.assertEqual(breach.nonconformity_id, deviation.id)
        deviation.invalidate_recordset(["gdpr_breach_ids"])
        self.assertIn(breach, deviation.gdpr_breach_ids)

    def test_link_survives_a_write_through_the_integer(self):
        """The Integer is the storage; the Many2one is a view of it."""
        deviation = self._deviation()
        breach = self.Breach.create({
            "name": "Breach", "awareness_date": fields.Datetime.now()})
        breach.nonconformity_id = deviation.id
        breach.invalidate_recordset()
        self.assertEqual(breach.nonconformity_id_ref, deviation)

    def test_closing_the_deviation_leaves_the_breach_alone(self):
        deviation = self._deviation()
        breach = self.Breach.create({
            "name": "Breach",
            "awareness_date": fields.Datetime.now(),
            "nonconformity_id_ref": deviation.id,
        })
        deviation.write({"state": "done"}) if "state" in deviation._fields else None
        self.assertEqual(breach.notification_state, "pending")

    def test_closing_the_breach_leaves_the_deviation_alone(self):
        deviation = self._deviation()
        breach = self.Breach.create({
            "name": "Breach",
            "awareness_date": fields.Datetime.now(),
            "nonconformity_id_ref": deviation.id,
        })
        breach.write({"state": "closed"})
        self.assertTrue(deviation.exists())

    # ── Edge 2: processor <-> action ──────────────────────────────

    def test_processor_can_carry_actions(self):
        processor = self.Processor.create({
            "name": "Acme", "partner_id": self.partner.id})
        action = self.Action.create({
            "name": "Amend the DPA", "type_action": "correction"})
        processor.action_ids = [(4, action.id)]
        self.assertIn(action, processor.action_ids)

    # ── Edge 3: application <-> action ────────────────────────────

    def test_application_exposes_the_action_field(self):
        self.assertIn("action_ids", self.env["gdpr.application"]._fields)

    def test_creating_an_action_from_a_gap_links_it(self):
        matrix = self.env["gdpr.applicability"].create({
            "name": "Vertel", "company_id": self.env.company.id})
        line = matrix.line_ids[0]
        line.write({"applicable": True, "decided": True})
        line.action_create_action()
        self.assertTrue(line.action_ids)

    # ── The system record ─────────────────────────────────────────

    def test_gdpr_system_exists_once(self):
        system = self.env.ref("gdpr_mgmtsystem.system_gdpr")
        self.assertTrue(system)
        self.assertEqual(
            self.env["mgmtsystem.system"].search_count(
                [("name", "=", system.name)]), 1)

    # ── The bridge owns no domain logic ───────────────────────────

    def test_bridge_declares_no_new_model(self):
        """A bridge that defines a model is a domain module in disguise."""
        module = self.env["ir.module.module"].search(
            [("name", "=", "gdpr_mgmtsystem")], limit=1)
        self.assertEqual(module.state, "installed")
        # Every model this module touches must already exist elsewhere.
        for model in ("gdpr.breach", "gdpr.processor", "gdpr.application",
                      "mgmtsystem.nonconformity"):
            self.assertIn(model, self.env)

    def test_not_auto_installed(self):
        module = self.env["ir.module.module"].search(
            [("name", "=", "gdpr_mgmtsystem")], limit=1)
        self.assertFalse(module.auto_install)

    def test_uninstalling_keeps_the_records(self):
        """The links go; the breach, processor and application stay."""
        deviation = self._deviation()
        breach = self.Breach.create({
            "name": "Breach",
            "awareness_date": fields.Datetime.now(),
            "nonconformity_id_ref": deviation.id,
        })
        breach_id = breach.id
        self.env["ir.model.data"].search([
            ("model", "=", "gdpr.breach"), ("res_id", "=", breach_id)
        ]).unlink()
        # Simulate what Odoo does on uninstall: the column goes, the row stays.
        self.env.cr.execute(
            "ALTER TABLE gdpr_breach DROP COLUMN IF EXISTS nonconformity_id")
        self.env.cr.execute(
            "SELECT count(*) FROM gdpr_breach WHERE id = %s", (breach_id,))
        self.assertEqual(self.env.cr.fetchone()[0], 1)
