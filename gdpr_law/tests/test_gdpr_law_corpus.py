# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""The corpus itself: counts, segmentation, citation and provenance.

These live in gdpr_law and not in gdpr_law_ai because they are about the data,
not about the index. An installation without the AI stack must still be able
to prove that article 6.1 has six points.
"""

from odoo.tests import common, tagged


@tagged("post_install", "-at_install")
class TestGdprLawCorpus(common.TransactionCase):
    def setUp(self):
        super().setUp()
        self.Article = self.env["gdpr.law.article"]
        self.Recital = self.env["gdpr.law.recital"]
        self.Source = self.env["gdpr.law.source"]

    # --- counts ---------------------------------------------------------

    def test_ninety_nine_articles(self):
        self.assertEqual(self.Article.search_count([]), 99)

    def test_article_numbers_are_contiguous(self):
        numbers = sorted(self.Article.search([]).mapped("article_no"))
        self.assertEqual(numbers, list(range(1, 100)))

    def test_one_hundred_seventy_three_recitals(self):
        self.assertEqual(self.Recital.search_count([]), 173)

    def test_recital_numbers_are_contiguous(self):
        numbers = sorted(self.Recital.search([]).mapped("recital_no"))
        self.assertEqual(numbers, list(range(1, 174)))

    def test_every_article_has_a_heading(self):
        for article in self.Article.search([]):
            self.assertTrue(article.heading, "article %s" % article.article_no)

    # --- segmentation ---------------------------------------------------

    def test_article_6_paragraph_1_has_six_points(self):
        """The naive extractor produced twelve, because paragraphs 2 and 4
        carry their own lettered lists."""
        article = self.Article.search([("article_no", "=", 6)], limit=1)
        paragraph = article.paragraph_ids.filtered(lambda p: p.paragraph_no == 1)
        self.assertEqual(len(paragraph.point_ids), 6)
        self.assertEqual(
            sorted(paragraph.point_ids.mapped("letter")), list("abcdef")
        )

    def test_article_6_point_f_is_legitimate_interests(self):
        point = self.Article.resolve_reference("6.1(f)")["point"]
        self.assertTrue(
            point.text.startswith(
                "Behandlingen är nödvändig för ändamål som rör den "
                "personuppgiftsansvariges"
            ),
            point.text[:80],
        )

    def test_article_30_point_d_is_recipients(self):
        point = self.Article.resolve_reference("30.1(d)")["point"]
        self.assertIn("mottagare", point.text)

    def test_article_17_is_erasure(self):
        article = self.Article.search([("article_no", "=", 17)], limit=1)
        self.assertIn("radering", article.heading)

    def test_last_articles_are_not_the_signature_block(self):
        for number in (97, 98, 99):
            article = self.Article.search([("article_no", "=", number)], limit=1)
            self.assertTrue(article.heading, "article %s" % number)
            self.assertNotIn("Utfärdad i Bryssel", article.heading)

    # --- no page furniture leaked ---------------------------------------

    def test_no_page_marker_in_collected_text(self):
        """The page marker and the running header are furniture, not law.

        Note the distinction: the articles legitimately SAY "offentliggöra i
        Europeiska unionens officiella tidning" — that is a reference to the
        Official Journal, not a page header. The furniture is the four-line
        block that repeats on every page, ending in a lone `SV`.
        """
        points = self.env["gdpr.law.article.paragraph.point"].search([])
        paragraphs = self.env["gdpr.law.article.paragraph"].search([])
        text = " ".join((points.mapped("text") or []) + (paragraphs.mapped("text") or []))
        self.assertNotIn("L 119/", text)
        self.assertNotIn("Europeiska unionens officiella tidning\nSV", text)
        self.assertNotIn("4.5.2016", text)

    # --- citation resolution --------------------------------------------

    def test_resolve_article_only(self):
        result = self.Article.resolve_reference("6")
        self.assertEqual(result["article"].article_no, 6)
        self.assertFalse(result["paragraph"])

    def test_resolve_paragraph(self):
        result = self.Article.resolve_reference("6.1")
        self.assertEqual(result["paragraph"].paragraph_no, 1)

    def test_resolve_point(self):
        result = self.Article.resolve_reference("6.1(f)")
        self.assertEqual(result["point"].letter, "f")

    def test_invalid_point_is_refused(self):
        from odoo.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            self.Article.resolve_reference("6.1(g)")

    def test_invalid_article_is_refused(self):
        from odoo.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            self.Article.resolve_reference("100")

    def test_malformed_reference_is_refused(self):
        from odoo.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            self.Article.resolve_reference("six")


@tagged("post_install", "-at_install")
class TestGdprLawProvenance(common.TransactionCase):
    def setUp(self):
        super().setUp()
        self.source = self.env["gdpr.law.source"].search(
            [("kind", "=", "eu_regulation")], limit=1
        )

    def test_source_exists(self):
        self.assertTrue(self.source)

    def test_source_names_the_publication(self):
        self.assertEqual(self.source.publisher, "Publications Office")
        self.assertEqual(self.source.publication_ref, "EUT L 119/1, 4.5.2016")
        self.assertEqual(self.source.celex, "32016R0679")
        self.assertEqual(self.source.language, "SV")

    def test_source_has_a_checksum(self):
        self.assertEqual(len(self.source.checksum or ""), 64)

    def test_articles_carry_the_source(self):
        for article in self.env["gdpr.law.article"].search([]):
            self.assertEqual(article.source_id, self.source)

    def test_checksum_matches_the_bundled_file(self):
        """Proof, not trust: the corpus still matches the PDF it came from."""
        actual = self.source._compute_file_checksum()
        if not actual:
            self.skipTest("the source PDF is not reachable from this installation")
        self.assertEqual(actual, self.source.checksum)

    def test_no_cron_refreshes_the_eu_corpus(self):
        crons = self.env["ir.cron"].search([])
        for cron in crons:
            self.assertNotIn(
                "gdpr.law.article",
                cron.code or "",
                "the EU corpus must not be refreshed on a schedule",
            )
