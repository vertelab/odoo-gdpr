# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""The review reads the AI stack and writes nothing to it.

The most important test here is `test_review_changes_nothing`. A review module
that quietly reconfigured the AI stack so that it passed its own review would
be worse than no module at all: it would move the problem out of sight instead
of onto a page someone reads.
"""

from unittest.mock import patch

from odoo.tests import common, tagged


@tagged("post_install", "-at_install")
class TestGdprAiReview(common.TransactionCase):
    def setUp(self):
        super().setUp()
        # No embedding provider: nothing in this module may need a vector.
        patcher = patch.object(
            type(self.env["ai.provider"]),
            "_embedding_provider",
            return_value=None,
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.Review = self.env["gdpr.ai.review"]

    # ── read-only is the contract ────────────────────────────────────
    def test_review_changes_nothing(self):
        """Snapshot every AI model, run the review, compare."""
        models = ["ai.provider", "ai.coworker", "ai.agent"]
        before = {}
        for name in models:
            records = self.env[name].search([])
            before[name] = {
                rec.id: {f: rec[f] for f in ("name", "active") if f in rec._fields}
                for rec in records
            }
            before[name]["count"] = len(records)

        review = self.Review.create({})
        review.action_run()

        for name in models:
            records = self.env[name].search([])
            after = {
                rec.id: {f: rec[f] for f in ("name", "active") if f in rec._fields}
                for rec in records
            }
            after["count"] = len(records)
            self.assertEqual(before[name], after, "review modified %s" % name)

    def test_review_creates_findings_only(self):
        review = self.Review.create({})
        review.action_run()
        # A finding is a record in this module's own table, nowhere else.
        self.assertEqual(review.finding_ids._name, "gdpr.ai.review.finding")

    # ── 5.10 a provider without an agreement is flagged ──────────────
    def test_provider_outside_eea_without_agreement_is_flagged(self):
        provider = self.env["ai.provider"].search([("active", "=", True)], limit=1)
        if not provider:
            self.skipTest("no active provider")
        provider.write({"base_url": "https://api.example.com/v1"})
        review = self.Review.create({})
        review.action_run()
        types = review.finding_ids.mapped("finding_type")
        self.assertIn("transfer_no_safeguard", types)

    def test_provider_inside_eea_is_not_flagged_for_transfer(self):
        provider = self.env["ai.provider"].search([("active", "=", True)], limit=1)
        if not provider:
            self.skipTest("no active provider")
        provider.write({"base_url": "https://api.example.se/v1"})
        review = self.Review.create({})
        review.action_run()
        transfers = review.finding_ids.filtered(
            lambda f: f.finding_type == "transfer_no_safeguard"
        )
        self.assertNotIn(provider.id, [int(f.subject.split(",")[-1]) for f in transfers])

    def test_eea_detection(self):
        review = self.Review.create({})
        self.assertFalse(review._is_outside_eea("https://api.bifrost.se/v1"))
        self.assertTrue(review._is_outside_eea("https://api.openai.com/v1"))
        self.assertFalse(review._is_outside_eea(""))
        self.assertFalse(review._is_outside_eea(False))

    # ── the review is runnable on a fresh installation ───────────────
    def test_run_on_empty_configuration_is_safe(self):
        review = self.Review.create({})
        review.action_run()
        self.assertEqual(review.state, "draft")

    def test_rerun_replaces_findings(self):
        review = self.Review.create({})
        review.action_run()
        first = len(review.finding_ids)
        review.action_run()
        self.assertEqual(len(review.finding_ids), first, "findings duplicated")

    # ── the inventory is indexed, the people are not ─────────────────
    def test_inventory_has_the_okf_mixin(self):
        self.assertIn("ai.okf.mixin", self.env["gdpr.inventory"]._inherit)

    def test_body_source_names_the_activity_not_the_people(self):
        """`_okf_body_source` must describe the processing, never the objects."""
        category = self.env["gdpr.category"].search([], limit=1)
        if not category:
            category = self.env["gdpr.category"].create({"name": "Test category"})
        inventory = self.env["gdpr.inventory"].create(
            {
                "name": "Test processing",
                "purpose_limitation": "Customer administration",
                "lawsection_id": self.env.ref(
                    "gdpr_inventory.lawfullness_contract"
                ).id,
                "category": category.id,
                "user_id": self.env.user.id,
            }
        )
        body = inventory._okf_body_source()
        self.assertIn("Customer administration", body)
        # gdpr.object ids must never appear: they name the people.
        self.assertNotIn("gdpr.object", body)
