# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""One article, one judgement: does it apply, why not, and how do we prove it.

THE SHAPE IS BORROWED, THE TABLE IS NOT. `mgmtsystem.soa.line` has
`applicable` + `justification` + `evidence` with conditional visibility, and
that is exactly right. What is wrong there is the dimension: `standard` is a
hard Selection copied in four modules, and the module has no menu. So the shape
is copied and the table is not.

`applicable` is a TRI-state, not a Boolean. `False` means "we assessed it and
it does not apply"; unset means "nobody has decided". Collapsing those two into
one value is how an empty matrix comes to look complete — and how a missing
assessment comes to look like a negative one.
"""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class GdprApplication(models.Model):
    _name = "gdpr.application"
    _description = "Applicability of one GDPR article"
    _order = "applicability_id, sequence, id"

    applicability_id = fields.Many2one(
        "gdpr.applicability", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(
        related="applicability_id.company_id", store=True, index=True
    )
    sequence = fields.Integer(default=10)

    article_ref = fields.Char(
        required=True,
        help="Canonical citation into the corpus, e.g. '35' or '6.1(f)'.",
    )
    law_article_id = fields.Many2one(
        "gdpr.law.article",
        compute="_compute_law_article",
        store=True,
        readonly=False,
        help="The article this row assesses. Filled from article_ref.",
    )
    article_heading = fields.Char(
        related="law_article_id.heading", string="Article"
    )

    applicable = fields.Boolean(
        help="False means 'we assessed it and it does not apply' — which "
             "requires a justification. Whether anyone has answered at all is "
             "`decided`, not this field: Odoo has no unset Boolean, so a "
             "tri-state needs two fields.",
    )
    decided = fields.Boolean(
        default=False,
        index=True,
        copy=False,
        help="Set once someone answers the row. An unanswered row is not "
             "'not applicable' — it is a question nobody has asked.",
    )
    implemented = fields.Boolean(
        help="Whether the obligation is in place. Only meaningful when the "
             "article applies.",
    )
    justification = fields.Text(
        help="Why the article does not apply. Required when applicable is "
             "False — an unexplained exclusion is not an assessment.",
    )
    evidence = fields.Html(
        help="How compliance is demonstrated. Required for a completed "
             "assessment where the article applies.",
    )

    # `action_ids` is NOT declared here. A Many2many to a model from an
    # optional module cannot be declared statically — Odoo would degrade the
    # comodel to `_unknown` — and Odoo 18 refuses to add it at runtime
    # ("The field `action_ids` is not defined in the `gdpr.application` Python
    # class"). The field therefore lives in a bridge module that depends on
    # both, the same pattern gdpr_applicability_inventory uses: an optional
    # relation belongs in the module that can require both ends.

    @api.depends("article_ref")
    def _compute_law_article(self):
        Article = self.env["gdpr.law.article"]
        for line in self:
            line.law_article_id = (
                Article.resolve_reference(line.article_ref)["article"]
                if line.article_ref
                else Article
            )

    def write(self, vals):
        """Answering a row sets `decided`; nothing else does.

        A row becomes decided when someone writes `applicable` — in either
        direction. Writing `applicable=False` with a justification is an
        answer, not an absence of one.
        """
        if "applicable" in vals:
            vals = dict(vals, decided=True)
        return super().write(vals)

    @api.constrains("article_ref")
    def _check_article_ref(self):
        """A citation that points at nothing is worse than no citation."""
        for line in self:
            if line.article_ref:
                self.env["gdpr.law.article"].resolve_reference(line.article_ref)

    @api.constrains("applicable", "justification")
    def _check_justification(self):
        for line in self:
            if line.applicable is False and not (line.justification or "").strip():
                raise ValidationError(
                    _(
                        "Article %(ref)s is marked as not applicable but no "
                        "justification is given. An unexplained exclusion is "
                        "not an assessment (Art. 5.2).",
                        ref=line.article_ref,
                    )
                )

    def action_create_action(self):
        """Turn a gap into an action in the management system, if present.

        The link back to the row (`action_ids`) is declared by the bridge
        module, not here — so this method creates the action and returns it
        without assuming the field exists. Without the bridge the action is
        still created; it just is not linked.
        """
        self.ensure_one()
        if "mgmtsystem.action" not in self.env:
            raise ValidationError(
                _("mgmtsystem_action is not installed in this database.")
            )
        action = self.env["mgmtsystem.action"].create(
            {
                "name": _("GDPR article %(ref)s: %(heading)s", ref=self.article_ref,
                          heading=self.article_heading or ""),
                "description": _("The obligation of article %s does not hold "
                                 "yet. Close the gap and record the evidence.",
                                 self.article_ref),
                "type_action": "correction",
            }
        )
        if "action_ids" in self._fields:
            self.action_ids = [(4, action.id)]
        return {
            "type": "ir.actions.act_window",
            "name": action.name,
            "res_model": "mgmtsystem.action",
            "res_id": action.id,
            "view_mode": "form",
            "target": "current",
        }
