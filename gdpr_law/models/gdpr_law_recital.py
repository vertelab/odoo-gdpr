# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Recitals — the `(N)` paragraphs that precede the articles.

WHY first-class records: recitals are cited independently in guidance and
case law, and they explain *why* an article says what it says. Folding them
into the article text would make both unusable.

WHY links are a separate model with a state: only 22 of the 173 recitals cite
an article explicitly. The rest are related by meaning, and a semantic guess
must never become a citation in an audit document without a human saying so.
"""

from odoo import _, api, fields, models


class GdprLawRecital(models.Model):
    _name = "gdpr.law.recital"
    _description = "Recital of a legal act"
    _order = "source_id, recital_no"

    recital_no = fields.Integer(required=True, index=True)
    text = fields.Text(required=True)
    source_id = fields.Many2one(
        "gdpr.law.source", required=True, ondelete="cascade", index=True
    )
    link_ids = fields.One2many("gdpr.law.recital.link", "recital_id", string="Articles")

    _sql_constraints = [
        (
            "recital_no_source_uniq",
            "unique(source_id, recital_no)",
            "A recital number must be unique per source.",
        )
    ]


class GdprLawRecitalLink(models.Model):
    _name = "gdpr.law.recital.link"
    _description = "Link from a recital to an article"
    _order = "recital_id, article_id"

    recital_id = fields.Many2one(
        "gdpr.law.recital", required=True, ondelete="cascade", index=True
    )
    article_id = fields.Many2one(
        "gdpr.law.article", required=True, ondelete="cascade", index=True
    )
    state = fields.Selection(
        selection=[
            ("proposed", "Proposed"),
            ("confirmed", "Confirmed"),
        ],
        default="proposed",
        required=True,
        index=True,
        help="A proposed link is a suggestion. Only a confirmed link is a "
        "citation and may be relied on.",
    )
    origin = fields.Selection(
        selection=[
            ("explicit", "Explicit reference in the recital text"),
            ("semantic", "Semantic similarity proposal"),
        ],
        default="semantic",
        required=True,
    )
    confirmed_by = fields.Many2one("res.users", readonly=True)
    confirmed_at = fields.Datetime(readonly=True)
    score = fields.Float(help="Similarity score for a semantic proposal")

    _sql_constraints = [
        (
            "recital_article_uniq",
            "unique(recital_id, article_id)",
            "A recital can be linked to an article only once.",
        )
    ]

    def action_confirm(self):
        for link in self:
            link.write(
                {
                    "state": "confirmed",
                    "confirmed_by": self.env.uid,
                    "confirmed_at": fields.Datetime.now(),
                }
            )
        return True

    def action_reject(self):
        self.unlink()
        return True
