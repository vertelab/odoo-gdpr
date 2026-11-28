# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Articles, their paragraphs and their points.

The granularity is deliberate. An inventory must be able to say "this
processing rests on article 6.1(f)" — not "on article 6", and certainly not
"on legitimate interest". Point-level records are what make `6.1(f)`
resolvable to exactly one sentence.

WHY paragraphs are their own model rather than a JSON blob on the article:
a citation has to be indexable and joinable. `6.1(f)` is a query, not string
parsing.
"""

import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

ARTICLE_REF = re.compile(r"^(?P<article>\d{1,2})(?:\.(?P<paragraph>\d{1,2}))?(?:\((?P<point>[a-z])\))?$")


class GdprLawArticle(models.Model):
    _name = "gdpr.law.article"
    _description = "Article of a legal act"
    _order = "source_id, article_no"
    _rec_name = "display_label"

    article_no = fields.Integer(required=True, index=True)
    heading = fields.Char(required=True, translate=True)
    chapter = fields.Char(help="Chapter label, e.g. 'KAPITEL II'")
    source_id = fields.Many2one(
        "gdpr.law.source",
        required=True,
        ondelete="cascade",
        index=True,
    )
    paragraph_ids = fields.One2many(
        "gdpr.law.article.paragraph", "article_id", string="Paragraphs"
    )
    recital_link_ids = fields.One2many(
        "gdpr.law.recital.link", "article_id", string="Recitals"
    )
    valid_from = fields.Date()
    valid_to = fields.Date()
    display_label = fields.Char(compute="_compute_display_label", store=True)

    _sql_constraints = [
        (
            "article_no_source_uniq",
            "unique(source_id, article_no, valid_from)",
            "An article number must be unique per source and validity period.",
        )
    ]

    @api.depends("article_no", "heading")
    def _compute_display_label(self):
        for article in self:
            article.display_label = "Artikel %s — %s" % (
                article.article_no,
                article.heading or "",
            )

    def name_get(self):
        return [(article.id, article.display_label) for article in self]

    @api.model
    def resolve_reference(self, reference, source=None):
        """Resolve `6`, `6.1` or `6.1(f)` to (article, paragraph, point).

        Returns a dict with keys article, paragraph, point — any of which may
        be an empty recordset. Raises ValidationError when the reference does
        not resolve, because a citation that points at nothing is worse than
        no citation.
        """
        match = ARTICLE_REF.match((reference or "").strip())
        if not match:
            raise ValidationError(
                _("'%(ref)s' is not a valid article reference.", ref=reference)
            )
        domain = [("article_no", "=", int(match.group("article")))]
        if source:
            domain.append(("source_id", "=", source.id))
        article = self.search(domain, limit=1)
        if not article:
            raise ValidationError(
                _(
                    "Article %(no)s does not exist in the corpus.",
                    no=match.group("article"),
                )
            )
        paragraph = self.env["gdpr.law.article.paragraph"]
        point = self.env["gdpr.law.article.paragraph.point"]
        if match.group("paragraph"):
            paragraph = paragraph.search(
                [
                    ("article_id", "=", article.id),
                    ("paragraph_no", "=", int(match.group("paragraph"))),
                ],
                limit=1,
            )
            if not paragraph:
                raise ValidationError(
                    _(
                        "Paragraph %(p)s of article %(a)s does not exist.",
                        p=match.group("paragraph"),
                        a=match.group("article"),
                    )
                )
        if match.group("point"):
            if not paragraph:
                raise ValidationError(
                    _("A point cannot be resolved without its paragraph.")
                )
            point = point.search(
                [
                    ("paragraph_id", "=", paragraph.id),
                    ("letter", "=", match.group("point")),
                ],
                limit=1,
            )
            if not point:
                raise ValidationError(
                    _(
                        "Point (%(pt)s) of article %(a)s.%(p)s does not exist.",
                        pt=match.group("point"),
                        a=match.group("article"),
                        p=match.group("paragraph"),
                    )
                )
        return {"article": article, "paragraph": paragraph, "point": point}


class GdprLawArticleParagraph(models.Model):
    _name = "gdpr.law.article.paragraph"
    _description = "Numbered paragraph of an article"
    _order = "article_id, paragraph_no"

    article_id = fields.Many2one(
        "gdpr.law.article", required=True, ondelete="cascade", index=True
    )
    paragraph_no = fields.Integer(required=True)
    text = fields.Text(
        help="The introductory text of the paragraph. Points are separate records.",
    )
    point_ids = fields.One2many(
        "gdpr.law.article.paragraph.point", "paragraph_id", string="Points"
    )

    _sql_constraints = [
        (
            "paragraph_no_article_uniq",
            "unique(article_id, paragraph_no)",
            "A paragraph number must be unique within its article.",
        )
    ]


class GdprLawArticleParagraphPoint(models.Model):
    _name = "gdpr.law.article.paragraph.point"
    _description = "Lettered point of a paragraph"
    _order = "paragraph_id, letter"

    paragraph_id = fields.Many2one(
        "gdpr.law.article.paragraph", required=True, ondelete="cascade", index=True
    )
    letter = fields.Char(required=True, size=2)
    text = fields.Text(required=True)

    _sql_constraints = [
        (
            "point_letter_paragraph_uniq",
            "unique(paragraph_id, letter)",
            "A point letter must be unique within its paragraph.",
        )
    ]

    @api.depends("paragraph_id", "letter")
    def _compute_display_name(self):
        for point in self:
            article = point.paragraph_id.article_id
            point.display_name = "%s.%s(%s)" % (
                article.article_no,
                point.paragraph_id.paragraph_no,
                point.letter,
            )
