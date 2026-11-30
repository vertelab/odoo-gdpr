# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""The matrix is a decision, not a form.

The failure mode this guards against is the one that makes a Statement of
Applicability worthless: an empty row that reads as "not applicable". Odoo has
no unset Boolean, so `applicable=False` alone cannot distinguish "we assessed
it and it does not apply" from "nobody has asked". `decided` carries that
distinction, and `action_complete` refuses while any row is undecided.
"""

from odoo.exceptions import UserError, ValidationError
from odoo.tests import common, tagged


@tagged("post_install", "-at_install")
class TestApplicabilityMatrix(common.TransactionCase):
    def setUp(self):
        super().setUp()
        self.Matrix = self.env["gdpr.applicability"]
        self.Article = self.env["gdpr.law.article"]

    def _matrix(self):
        return self.Matrix.create({"name": "Test assessment"})

    # ── 3.3 / 7.1 seeding ────────────────────────────────────────────
    def test_rows_are_seeded_from_the_corpus(self):
        matrix = self._matrix()
        corpus = self.Article.search(
            [("article_no", ">=", 5), ("article_no", "<=", 49)]
        )
        self.assertEqual(len(matrix.line_ids), len(corpus))
        self.assertGreater(len(matrix.line_ids), 0)

    def test_seeded_rows_cover_articles_5_to_49(self):
        matrix = self._matrix()
        numbers = sorted(int(line.article_ref) for line in matrix.line_ids)
        self.assertEqual(numbers, list(range(5, 50)))

    def test_seeded_rows_are_undecided(self):
        """An empty matrix must not read as fully applicable."""
        matrix = self._matrix()
        self.assertEqual(matrix.unset_count, len(matrix.line_ids))
        for line in matrix.line_ids:
            self.assertFalse(line.decided, line.article_ref)

    # ── 7.3 citation validation ──────────────────────────────────────
    def test_invalid_article_ref_is_refused(self):
        matrix = self._matrix()
        with self.assertRaises(ValidationError):
            self.env["gdpr.application"].create(
                {
                    "applicability_id": matrix.id,
                    "article_ref": "150",
                }
            )

    def test_valid_article_ref_resolves(self):
        matrix = self._matrix()
        line = matrix.line_ids.filtered(lambda x: x.article_ref == "17")
        self.assertTrue(line)
        self.assertEqual(line.law_article_id.article_no, 17)

    # ── 7.2 justification is mandatory for a negative ────────────────
    def test_not_applicable_without_justification_is_refused(self):
        matrix = self._matrix()
        line = matrix.line_ids[0]
        with self.assertRaises(ValidationError):
            line.write({"applicable": False})

    def test_not_applicable_with_justification_is_accepted(self):
        matrix = self._matrix()
        line = matrix.line_ids[0]
        line.write(
            {
                "applicable": False,
                "justification": "We do not process special categories of data.",
            }
        )
        self.assertFalse(line.applicable)
        self.assertTrue(line.decided)

    # ── the tri-state ────────────────────────────────────────────────
    def test_answering_a_row_marks_it_decided(self):
        matrix = self._matrix()
        line = matrix.line_ids[0]
        self.assertFalse(line.decided)
        line.write({"applicable": True})
        self.assertTrue(line.decided)
        self.assertEqual(matrix.unset_count, len(matrix.line_ids) - 1)

    def test_answering_no_also_marks_it_decided(self):
        """'No, with a reason' is an answer, not an absence of one."""
        matrix = self._matrix()
        line = matrix.line_ids[0]
        line.write({"applicable": False, "justification": "Not applicable."})
        self.assertTrue(line.decided)
        self.assertEqual(matrix.not_applicable_count, 1)

    # ── completion is gated ──────────────────────────────────────────
    def test_completion_is_refused_while_rows_are_undecided(self):
        matrix = self._matrix()
        with self.assertRaises(UserError):
            matrix.action_complete()

    def test_completion_succeeds_when_every_row_is_answered(self):
        matrix = self._matrix()
        for line in matrix.line_ids:
            line.write({"applicable": True, "implemented": True})
        matrix.action_complete()
        self.assertEqual(matrix.state, "completed")

    # ── 7.4 per company ──────────────────────────────────────────────
    def test_matrix_is_per_company(self):
        other = self.env["res.company"].create({"name": "Other company"})
        mine = self._matrix()
        theirs = self.Matrix.create({"name": "Theirs", "company_id": other.id})
        self.assertNotEqual(mine.company_id, theirs.company_id)
        self.assertEqual(theirs.line_ids.company_id, other)

    # ── 7.5 installs without the optional modules ────────────────────
    def test_module_installs_without_the_optional_modules(self):
        module = self.env["ir.module.module"].search(
            [("name", "=", "gdpr_applicability")], limit=1
        )
        self.assertEqual(module.state, "installed")
        self.assertNotIn("gdpr_inventory", module.dependencies_id.mapped("name"))

    # ── reseeding ────────────────────────────────────────────────────
    def test_reseed_adds_nothing_when_the_corpus_is_unchanged(self):
        matrix = self._matrix()
        before = len(matrix.line_ids)
        matrix.action_reseed()
        self.assertEqual(len(matrix.line_ids), before)

    # ── evidence ─────────────────────────────────────────────────────
    def test_missing_evidence_is_counted(self):
        matrix = self._matrix()
        for line in matrix.line_ids:
            line.write({"applicable": True})
        self.assertEqual(matrix.missing_evidence_count, len(matrix.line_ids))
        matrix.line_ids[0].write({"evidence": "<p>Policy signed 2026-01-01</p>"})
        self.assertEqual(matrix.missing_evidence_count, len(matrix.line_ids) - 1)
