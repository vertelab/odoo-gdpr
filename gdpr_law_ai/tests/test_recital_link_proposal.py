# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Recital links: a proposal is not a citation.

The corpus measurement (2026-11-28) is the reason these tests exist: no
recital cites a GDPR article, and recital 165 contains "artikel 17" while
talking about the TFEU. A test that only checks "links are created" would
pass on a broken matcher.
"""

from odoo.tests import common, tagged


@tagged("post_install", "-at_install")
class TestRecitalLinkProposal(common.TransactionCase):
    def setUp(self):
        super().setUp()
        self.Link = self.env["gdpr.law.recital.link"]
        self.Recital = self.env["gdpr.law.recital"]

    def _recital(self, number):
        recital = self.Recital.search([("recital_no", "=", number)], limit=1)
        if not recital:
            self.skipTest("recital %s is not in the corpus" % number)
        return recital

    # --- the trap -------------------------------------------------------

    def test_recital_165_is_recognised_as_external(self):
        """Recital 165 says "artikel 17 i EUF-fördraget" — the TFEU article on
        churches, not the right to erasure."""
        recital = self._recital(165)
        self.assertIn("artikel 17", recital.text.lower())
        self.assertTrue(self.Link._mentions_external_instrument(recital.text))

    def test_recital_165_is_never_proposed(self):
        recital = self._recital(165)
        self.assertEqual(self.Link.propose_for_recital(recital), [])

    def test_recital_165_gets_no_link_from_propose_all(self):
        recital = self._recital(165)
        self.Link.propose_all()
        self.assertFalse(recital.link_ids, "recital 165 must not be linked")

    # --- other external instruments -------------------------------------

    def test_tfeu_recitals_are_skipped(self):
        for number in (12, 143, 150):
            recital = self._recital(number)
            self.assertTrue(
                self.Link._mentions_external_instrument(recital.text),
                "recital %s should be recognised as external" % number,
            )

    def test_charter_and_directive_recitals_are_skipped(self):
        for number in (1, 106, 141, 172):
            recital = self._recital(number)
            self.assertTrue(
                self.Link._mentions_external_instrument(recital.text),
                "recital %s should be recognised as external" % number,
            )

    # --- a recital that IS about the GDPR -------------------------------

    def test_recital_65_is_not_external(self):
        """Recital 65 is about erasure and never names another instrument."""
        recital = self._recital(65)
        self.assertFalse(self.Link._mentions_external_instrument(recital.text))

    def test_recital_65_is_proposed_but_not_confirmed(self):
        """The whole point of D7: a proposal is not a citation."""
        recital = self._recital(65)
        provider = self.env["ai.provider"]._embedding_provider()
        if not provider:
            self.skipTest("no embedding provider configured")
        proposals = self.Link.propose_for_recital(recital, limit=3)
        if not proposals:
            self.skipTest("the index returned nothing for recital 65")
        for proposal in proposals:
            link = self.Link.create(
                {
                    "recital_id": recital.id,
                    "article_id": proposal["article"].id,
                    "state": "proposed",
                    "origin": "semantic",
                }
            )
            self.assertEqual(link.state, "proposed")
            self.assertFalse(link.confirmed_by)
            self.assertFalse(link.confirmed_at)

    # --- confirmation is a human act ------------------------------------

    def test_confirm_records_who_and_when(self):
        recital = self._recital(65)
        article = self.env["gdpr.law.article"].search(
            [("article_no", "=", 17)], limit=1
        )
        link = self.Link.create(
            {
                "recital_id": recital.id,
                "article_id": article.id,
                "state": "proposed",
                "origin": "semantic",
            }
        )
        link.action_confirm()
        self.assertEqual(link.state, "confirmed")
        self.assertEqual(link.confirmed_by, self.env.user)
        self.assertTrue(link.confirmed_at)

    def test_reject_removes_the_proposal(self):
        recital = self._recital(65)
        article = self.env["gdpr.law.article"].search(
            [("article_no", "=", 17)], limit=1
        )
        link = self.Link.create(
            {
                "recital_id": recital.id,
                "article_id": article.id,
                "state": "proposed",
                "origin": "semantic",
            }
        )
        link.action_reject()
        self.assertFalse(link.exists())

    # --- no automatic links, ever ---------------------------------------

    def test_installation_confirms_nothing(self):
        """No link may exist as confirmed straight after install."""
        confirmed = self.Link.search([("state", "=", "confirmed")])
        self.assertFalse(confirmed)
