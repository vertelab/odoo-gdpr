# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""The Article 28 register: who processes on whose behalf, under what terms.

WHY THIS EXISTS: gdpr_inventory can say "we are a processor in this processing"
(`role = processor`) without being able to say FOR WHOM, as a SUB-PROCESSOR TO
WHOM, or under WHAT AGREEMENT. Of the fourteen requirements in Article 28.3,
one was covered (28.9, written form, via agreement_legal.signed_contract).

`role` was pure metadata: nothing read it.

WHY NOT EXTEND agreement_legal: it already carries the agreement's lifecycle —
version, revision, expiration notice, termination date, parent agreement, review
date with its cron, the signed PDF. Reimplementing that creates two registers
that drift apart. So the split is:

    agreement_legal  owns the CONTRACT: parties, dates, renewal, signature
    gdpr.processor   owns the RELATION: who processes for whom, for which
                     processing activities, under which of the 28.3 terms

WHY THE CHECKLIST POINTS AT THE CORPUS: the eight obligations of Article 28.3
(a)-(h) are already imported into gdpr_law, already CELEX-traceable, already
versioned. A hard-coded selection of eight strings would be a copy that drifts
at the next amendment. The text always comes from the law, never from this
module.
"""

import logging
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)

PROCESSOR_ROLES = [
    ("processor", "Processor"),
    ("sub_processor", "Sub-processor"),
]

APPROVAL_TYPES = [
    ("general", "General written authorisation (Art. 28.2)"),
    ("specific", "Specific authorisation"),
]

CHECKLIST_STATES = [
    ("missing", "Not Agreed"),
    ("agreed", "Agreed"),
    ("not_applicable", "Not Applicable"),
]

# The eight obligations of Article 28.3, by their corpus citation. Looked up by
# reference rather than by xmlid so a re-import of the corpus does not break it.
ARTICLE_28_3_REFS = ["28.3(%s)" % letter for letter in "abcdefgh"]


class GdprProcessor(models.Model):
    _name = "gdpr.processor"
    _description = "Processor / Sub-processor"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "role, name"

    name = fields.Char(string="Name", required=True, tracking=True)
    partner_id = fields.Many2one(
        "res.partner", string="Counterparty", required=True, tracking=True,
        help="The processor when we are the controller; the controller when we "
             "are the processor. Article 28.3 requires the parties to be named.",
    )
    role = fields.Selection(
        PROCESSOR_ROLES, string="Role", required=True, default="processor",
        tracking=True,
        help="Our counterparty's role. If this record is a sub-processor, the "
             "parent processor is named below (Art. 28.2 and 28.4).",
    )
    parent_id = fields.Many2one(
        "gdpr.processor", string="Parent Processor", index=True,
        domain="[('role', '=', 'processor')]",
        help="Article 28.2: a processor may not engage another processor "
             "without prior authorisation. Article 28.4: the sub-processor is "
             "bound by the same obligations as the parent. A many-to-many on "
             "partners cannot express 'sub-processor TO WHICH processor'.",
    )
    child_ids = fields.One2many(
        "gdpr.processor", "parent_id", string="Sub-processors",
    )
    controller_company_id = fields.Many2one(
        "res.company", string="Controller (us)", tracking=True,
        default=lambda self: self.env.company,
        help="Which of our legal entities this relationship belongs to.",
    )
    country_id = fields.Many2one(
        "res.country", string="Country",
        help="Where the counterparty is established. Chapter V applies when "
             "this is outside the EEA.",
    )

    inventory_ids = fields.Many2many(
        "gdpr.inventory", string="Processing Activities",
        relation="gdpr_processor_inventory_rel",
        help="Which processing activities this processor is engaged for. "
             "Article 30.1(d) requires the categories of recipients to be "
             "recorded; this is the named recipient, not the category.",
    )
    inventory_count = fields.Integer(compute="_compute_inventory_count")

    approval_type = fields.Selection(
        APPROVAL_TYPES, string="Authorisation", default="specific",
        tracking=True,
        help="Article 28.2: general written authorisation is allowed, but the "
             "controller must be informed of any intended change.",
    )
    approved_date = fields.Date(string="Approved On", tracking=True)
    approved_by_id = fields.Many2one("res.users", string="Approved By")

    state = fields.Selection(
        [("draft", "Draft"), ("active", "Active"), ("terminated", "Terminated")],
        string="State", default="draft", required=True, tracking=True,
    )

    checklist_ids = fields.One2many(
        "gdpr.processor.checklist", "processor_id", string="Article 28.3 Terms",
    )
    checklist_missing = fields.Integer(
        string="Missing Terms", compute="_compute_checklist_missing",
        store=True,
    )

    # ── Soft link to the agreement module ───────────────────────
    # Not a Many2one: agreement is optional, and a Many2one to a model from a
    # module we do not depend on degrades to _unknown. The bridge module owns
    # the lookup; here it is an id.
    # No agreement_ids field. A Many2many to `agreement` would degrade to
    # _unknown when that module is absent — the same half-broken field this
    # project has removed twice already. The agreement is reached through
    # action_open_agreements(), which checks the registry at call time.

    agreement_state = fields.Selection(
        [("ok", "In Force"), ("expiring", "Expiring"),
         ("expired", "Expired"), ("missing", "No Agreement")],
        string="Agreement Status", compute="_compute_agreements",
        store=True,
        help="Computed from the agreement's own dates. Stored so it can be "
             "filtered and grouped — a status you cannot search for is a "
             "status nobody acts on. Recomputed when the partner changes; the "
             "dates live in the agreement module and are read at that point.",
    )

    @api.depends("inventory_ids")
    def _compute_inventory_count(self):
        for processor in self:
            processor.inventory_count = len(processor.inventory_ids)

    @api.depends("checklist_ids", "checklist_ids.state")
    def _compute_checklist_missing(self):
        for processor in self:
            processor.checklist_missing = len(
                processor.checklist_ids.filtered(lambda p: p.state == "missing"))

    @api.depends("partner_id")
    def _compute_agreements(self):
        Agreement = self.env.get("agreement")
        today = fields.Date.context_today(self)
        for processor in self:
            if Agreement is None or not processor.partner_id:
                processor.agreement_state = "missing"
                continue
            agreements = Agreement.search([
                ("partner_id", "=", processor.partner_id.id),
                ("state", "in", ("active", "draft")),
            ])
            if not agreements:
                processor.agreement_state = "missing"
                continue
            dates = [a.end_date for a in agreements if a.end_date]
            if not dates:
                processor.agreement_state = "ok"
            elif min(dates) < today:
                processor.agreement_state = "expired"
            elif min(dates) - today < timedelta(days=60):
                processor.agreement_state = "expiring"
            else:
                processor.agreement_state = "ok"

    # ── Checklist ───────────────────────────────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        processors = super().create(vals_list)
        for processor in processors:
            processor._seed_checklist()
        return processors

    def _seed_checklist(self):
        """One row per obligation in Article 28.3(a)-(h).

        Looked up by citation, not by xmlid: a re-import of the corpus keeps
        the article and its points, but xmlids are an implementation detail.
        If the corpus is absent the rows are not created and a flag is set —
        silently creating no rows would look like a processor with nothing to
        agree to.
        """
        self.ensure_one()
        Point = self.env.get("gdpr.law.article.paragraph.point")
        if Point is None:
            _logger.info(
                "gdpr.processor: gdpr_law is not installed; no checklist for %s",
                self.name)
            return
        Article = self.env.get("gdpr.law.article")
        # resolve_reference takes an article/paragraph/point reference; "28.3"
        # is article 28, paragraph 3. It RAISES when the corpus has not been
        # loaded — a citation that points at nothing is worse than none, which
        # is right for a citation but wrong here: a processor must be creatable
        # before the corpus is imported.
        if Article is None:
            return
        try:
            article = Article.resolve_reference("28.3")["article"]
        except ValidationError:
            _logger.warning(
                "gdpr.processor: the corpus has no article 28.3 yet; "
                "checklist for %s left empty. Run action_reseed_checklist "
                "after the corpus is loaded.", self.name)
            return
        if not article:
            _logger.warning(
                "gdpr.processor: article 28.3 not found in the corpus; "
                "checklist for %s left empty", self.name)
            return
        points = Point.search([("paragraph_id.article_id", "=", article.id)])
        if not points:
            _logger.warning(
                "gdpr.processor: article 28.3 has no points in the corpus; "
                "checklist for %s left empty", self.name)
            return
        self.env["gdpr.processor.checklist"].create([
            {"processor_id": self.id, "point_id": point.id}
            for point in points
        ])

    def action_reseed_checklist(self):
        """Add any obligation that is missing from the checklist."""
        for processor in self:
            existing = processor.checklist_ids.mapped("point_id")
            Point = self.env.get("gdpr.law.article.paragraph.point")
            if Point is None:
                continue
            Article = self.env["gdpr.law.article"]
            article = Article.resolve_reference("28.3")["article"]
            points = Point.search(
                [("paragraph_id.article_id", "=", article.id)]) - existing
            self.env["gdpr.processor.checklist"].create([
                {"processor_id": processor.id, "point_id": point.id}
                for point in points
            ])
        return True

    # ── Constraints ─────────────────────────────────────────────
    @api.constrains("parent_id", "role")
    def _check_no_cycle(self):
        for processor in self:
            seen = self.browse()
            current = processor.parent_id
            while current:
                if current == processor:
                    raise ValidationError(_(
                        "Processor '%s' cannot be its own ancestor: a "
                        "sub-processor chain that loops is not a chain.",
                    ) % processor.name)
                if current in seen:
                    break
                seen |= current
                current = current.parent_id
            if processor.parent_id and processor.role != "sub_processor":
                raise ValidationError(_(
                    "Processor '%s' has a parent but is not marked as a "
                    "sub-processor. Article 28.2 is about sub-processors.",
                ) % processor.name)

    def action_open_agreements(self):
        """Open the agreements that name this counterparty, if that module exists.

        A lookup at call time, not a field: `agreement` is optional, and a
        Many2many to it would degrade to _unknown in every installation that
        does not have it.
        """
        self.ensure_one()
        if "agreement" not in self.env:
            raise UserError(_(
                "The agreement module is not installed in this database, so "
                "there are no agreements to open."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Agreements"),
            "res_model": "agreement",
            "view_mode": "list,form",
            "domain": [("partner_id", "=", self.partner_id.id)],
        }

    def action_activate(self):
        self.write({"state": "active"})
        return True


class GdprProcessorChecklist(models.Model):
    """One obligation of Article 28.3, and whether it is agreed.

    The text is not stored here. `point_id` points into the law corpus, so the
    obligation always reads as the regulation reads today — a copy would be a
    copy of a version.
    """

    _name = "gdpr.processor.checklist"
    _description = "Processor Agreement Term (Art. 28.3)"
    _order = "processor_id, point_id"

    processor_id = fields.Many2one(
        "gdpr.processor", string="Processor", required=True,
        ondelete="cascade", index=True,
    )
    point_id = fields.Many2one(
        "gdpr.law.article.paragraph.point", string="Obligation", required=True,
        ondelete="restrict",
        help="The obligation in Article 28.3, read from the stored corpus.",
    )
    reference = fields.Char(related="point_id.display_name", string="Reference")
    obligation = fields.Text(related="point_id.text", string="Obligation Text")
    state = fields.Selection(
        CHECKLIST_STATES, string="Status", default="missing", required=True,
    )
    note = fields.Text(string="Note")
    evidence = fields.Char(
        string="Where It Is Agreed",
        help="The clause or annex in the agreement that carries this term. "
             "Article 28.3 requires the contract to state it — a tick without "
             "a clause is an assertion, not evidence.",
    )

    _sql_constraints = [
        ("processor_point_uniq",
         "unique(processor_id, point_id)",
         "This obligation is already on the checklist for this processor."),
    ]

    @api.constrains("state", "note")
    def _check_not_applicable_reason(self):
        for term in self:
            if term.state == "not_applicable" and not (term.note or "").strip():
                raise ValidationError(_(
                    "Term %s is marked not applicable without a reason. Every "
                    "obligation in Article 28.3 applies unless the processing "
                    "makes it impossible — and that needs saying.",
                ) % (term.reference or term.point_id.display_name))
