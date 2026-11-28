# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""The bridge: every lawful ground resolves to a provision that exists.

The six grounds are entry points to the law, not a restatement of it. A basis
whose citation does not resolve is worse than no citation — it looks like an
answer. These tests assert that resolution, and that the external site the
module used to point at is gone.
"""

from odoo.tests import common, tagged


@tagged("post_install", "-at_install")
class TestLawsectionBridge(common.TransactionCase):
    def setUp(self):
        super().setUp()
        self.basis = self.env["gdpr.lawsection"]

    def test_six_bases_exist(self):
        self.assertEqual(len(self.basis.search([])), 6)

    def test_every_basis_has_a_reference(self):
        for basis in self.basis.search([]):
            self.assertTrue(
                basis.article_ref,
                "%s has no article_ref" % basis.name,
            )

    def test_every_reference_resolves_to_an_article(self):
        for basis in self.basis.search([]):
            self.assertTrue(
                basis.law_article_id,
                "%s does not resolve to an article" % basis.name,
            )

    def test_references_point_at_article_6(self):
        for basis in self.basis.search([]):
            self.assertEqual(basis.law_article_id.article_no, 6, basis.name)

    def test_six_distinct_points(self):
        refs = self.basis.search([]).mapped("article_ref")
        self.assertEqual(len(set(refs)), 6, refs)

    def test_consent_points_at_point_a(self):
        basis = self.env.ref("gdpr_inventory.lawfullness_consent")
        self.assertEqual(basis.article_ref, "6.1(a)")

    def test_legitimate_interest_points_at_point_f(self):
        basis = self.env.ref("gdpr_inventory.lawfullness_legitimate_interest")
        self.assertEqual(basis.article_ref, "6.1(f)")

    def test_point_f_is_the_legitimate_interests_clause(self):
        basis = self.env.ref("gdpr_inventory.lawfullness_legitimate_interest")
        point = self.env["gdpr.law.article"].resolve_reference(basis.article_ref)["point"]
        self.assertIn("berättigade", point.text)

    def test_invalid_reference_is_refused(self):
        from odoo.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            self.basis.create({"name": "Broken", "article_ref": "6.1(g)"})

    def test_external_reference_is_gone(self):
        for basis in self.basis.search([]):
            description = basis.description or ""
            self.assertNotIn("privacy-regulation.eu", description, basis.name)

    def test_national_qualifier_only_where_swedish_law_restricts(self):
        """Contract, vital interest and legitimate interest are not restricted
        by SFS 2018:218, so they carry no national provision. The other three
        do — but only if the act has been synced."""
        try:
            provision = self.env["gdpr.law.provision"]
        except KeyError:
            self.skipTest("gdpr_law_se is not installed")
        if not provision.search_count([]):
            self.skipTest("SFS 2018:218 has not been synced in this database")
        expected = {
            "lawfullness_consent": "2 kap. 4 §",
            "lawfullness_obligation": "2 kap. 1 §",
            "lawfullness_public_interest": "2 kap. 2 §",
        }
        for xmlid, citation in expected.items():
            basis = self.env.ref("gdpr_inventory." + xmlid)
            citations = [p.citation() for p in basis.national_law_ids]
            self.assertIn("2018:218 " + citation, citations, basis.name)
        for xmlid in (
            "lawfullness_contract",
            "lawfullness_vital_interest",
            "lawfullness_legitimate_interest",
        ):
            basis = self.env.ref("gdpr_inventory." + xmlid)
            self.assertFalse(basis.national_law_ids, basis.name)
