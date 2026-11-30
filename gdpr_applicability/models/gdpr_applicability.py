# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""The matrix: one row per article, and a state for the whole assessment.

WHY A HEADER AND NOT JUST ROWS: "which articles apply to us?" is answered once
per organisation and reviewed on a date. The header carries the date and the
state; the rows carry the answers. Without the header the answers have no
author and no date, and an undated assessment is not evidence of anything
(Art. 5.2).
"""

import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

# Articles 5–49 are the substantive obligations: principles, lawful basis,
# rights, controller/processor duties, security, DPIA, DPO, transfers.
# Chapter I (1–4) is scope and definitions — not obligations to assess.
# Chapter IX–XI (50–99) are supervisory cooperation and final provisions,
# which apply to authorities and the Commission, not to a controller.
ASSESSABLE_FROM = 5
ASSESSABLE_TO = 49


class GdprApplicability(models.Model):
    _name = "gdpr.applicability"
    _description = "GDPR applicability matrix"
    _order = "date desc, id desc"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(
        string="Assessment",
        required=True,
        default=lambda self: _("GDPR applicability"),
        tracking=True,
    )
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    date = fields.Date(
        default=fields.Date.context_today,
        required=True,
        tracking=True,
        help="When the assessment was made. An undated assessment is not "
             "evidence of anything.",
    )
    responsible_id = fields.Many2one(
        "res.users", default=lambda self: self.env.user, tracking=True
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("in_progress", "In Progress"),
            ("completed", "Completed"),
        ],
        default="draft",
        required=True,
        tracking=True,
    )
    line_ids = fields.One2many("gdpr.application", "applicability_id")
    line_count = fields.Integer(compute="_compute_counts", store=True)
    unset_count = fields.Integer(
        compute="_compute_counts",
        store=True,
        help="Rows where nobody has decided yet. A matrix with unset rows is "
             "incomplete, not fully applicable.",
    )
    not_applicable_count = fields.Integer(compute="_compute_counts", store=True)
    missing_evidence_count = fields.Integer(compute="_compute_counts", store=True)
    note = fields.Text()

    @api.depends(
        "line_ids",
        "line_ids.decided",
        "line_ids.applicable",
        "line_ids.implemented",
        "line_ids.evidence",
    )
    def _compute_counts(self):
        for matrix in self:
            matrix.line_count = len(matrix.line_ids)
            matrix.unset_count = len(
                matrix.line_ids.filtered(lambda line: not line.decided)
            )
            # `decided` AND not applicable. Without `decided` this counts
            # every undecided row too — Odoo has no unset Boolean, so an
            # unanswered row reads as False and would be reported as
            # "assessed and does not apply".
            matrix.not_applicable_count = len(
                matrix.line_ids.filtered(
                    lambda line: line.decided and not line.applicable
                )
            )
            matrix.missing_evidence_count = len(
                matrix.line_ids.filtered(
                    lambda line: line.applicable and not (line.evidence or "").strip()
                )
            )

    @api.model_create_multi
    def create(self, vals_list):
        matrices = super().create(vals_list)
        for matrix in matrices:
            if not matrix.line_ids:
                matrix._seed_lines()
        return matrices

    def _seed_lines(self):
        """One row per article in the corpus, `applicable` left unset.

        Seeded from the corpus rather than a hand-written list: a hand-written
        list goes stale the moment the corpus is regenerated, and a missing row
        looks like "not applicable" instead of "nobody asked".
        """
        self.ensure_one()
        Article = self.env["gdpr.law.article"]
        articles = Article.search(
            [
                ("article_no", ">=", ASSESSABLE_FROM),
                ("article_no", "<=", ASSESSABLE_TO),
            ],
            order="article_no",
        )
        if not articles:
            _logger.warning(
                "gdpr_applicability: no articles %s-%s in the corpus — the "
                "matrix is created empty",
                ASSESSABLE_FROM,
                ASSESSABLE_TO,
            )
            return
        values = [
            {
                "applicability_id": self.id,
                "article_ref": str(article.article_no),
                "law_article_id": article.id,
                "sequence": article.article_no,
            }
            for article in articles
        ]
        self.env["gdpr.application"].create(values)

    def action_start(self):
        self.write({"state": "in_progress"})
        return True

    def action_complete(self):
        """Complete the assessment — but not with undecided rows."""
        for matrix in self:
            if matrix.unset_count:
                raise UserError(
                    _(
                        "%(count)s articles have not been assessed. A matrix "
                        "with undecided rows is not a completed assessment — "
                        "it is an unfinished one that looks finished.",
                        count=matrix.unset_count,
                    )
                )
        self.write({"state": "completed"})
        return True

    def action_reset(self):
        self.write({"state": "draft"})
        return True

    def action_reseed(self):
        """Add rows for articles that appeared in the corpus after creation."""
        for matrix in self:
            existing = set(matrix.line_ids.mapped("article_ref"))
            Article = self.env["gdpr.law.article"]
            articles = Article.search(
                [
                    ("article_no", ">=", ASSESSABLE_FROM),
                    ("article_no", "<=", ASSESSABLE_TO),
                ],
                order="article_no",
            )
            missing = articles.filtered(
                lambda article: str(article.article_no) not in existing
            )
            if missing:
                self.env["gdpr.application"].create(
                    [
                        {
                            "applicability_id": matrix.id,
                            "article_ref": str(article.article_no),
                            "law_article_id": article.id,
                            "sequence": article.article_no,
                        }
                        for article in missing
                    ]
                )
        return True
