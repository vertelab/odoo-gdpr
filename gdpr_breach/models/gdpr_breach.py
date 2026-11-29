# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Personal data breach: the register Article 33.5 requires.

WHY A SEPARATE MODEL and not an extension of mgmtsystem.nonconformity:

1. `partner_id` is required on a nonconformity. A personal data breach has no
   external party. Falling back to the company's own partner would put the
   sentence "the breach's partner is ourselves" into a register a supervisory
   authority may read.

2. `_check_close_with_evaluation` refuses to close a nonconformity until every
   action has reached `is_ending`. A reported breach cannot wait for the root
   cause analysis — the notification to the authority is due in 72 hours
   whether or not the investigation is finished.

3. Nonconformity has no clock at all. `number_of_days_to_close` is
   retrospective and `days_since_updated` measures the wrong thing.

The breach IS a deviation from the regulation, so `nonconformity_id` exists —
but only when that module is installed, and it is never required.
"""

import logging
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


def _deviation_available(env):
    """Is the management system's deviation model in this registry?"""
    return "mgmtsystem.nonconformity" in env.registry.models

# Article 33.1: notify the supervisory authority without undue delay and, where
# feasible, not later than 72 hours after becoming aware of it.
NOTIFICATION_HOURS = 72
# Article 33.5: document ALL breaches, including those that are not notified.
# That is why the state "not required" exists and produces a register row.

NOTIFICATION_STATES = [
    ("not_required", "Not Notifiable"),
    ("pending", "Due — Not Yet Notified"),
    ("reported", "Notified"),
    ("reported_late", "Notified Late"),
]


class GdprBreach(models.Model):
    _name = "gdpr.breach"
    _description = "Personal Data Breach"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "awareness_date desc, id desc"

    name = fields.Char(string="Title", required=True, tracking=True)
    ref = fields.Char(
        string="Reference", copy=False, readonly=True, index=True,
        default=lambda self: _("New"),
    )
    company_id = fields.Many2one(
        "res.company", string="Controller", required=True, index=True,
        default=lambda self: self.env.company,
    )
    responsible_user_id = fields.Many2one(
        "res.users", string="Responsible", required=True, tracking=True,
        default=lambda self: self.env.user,
    )

    # ── The clock ───────────────────────────────────────────────
    awareness_date = fields.Datetime(
        string="Became Aware", required=True, tracking=True,
        default=fields.Datetime.now,
        help="When the controller became aware of the breach — not when the "
             "case was created. Article 33.1 starts the 72-hour clock here, "
             "and a processor notifying the controller (Art. 33.2) starts it "
             "at the moment the controller is told.",
    )
    occurred_date = fields.Datetime(
        string="Occurred",
        help="When the breach happened, if known. Often earlier than awareness "
             "and sometimes uncertain — an empty field is a valid answer.",
    )
    deadline = fields.Datetime(
        string="Notification Deadline", compute="_compute_deadline",
        store=True, index=True,
        help="72 hours from awareness (Article 33.1). Stored so it can be "
             "searched and indexed, and recomputed if the awareness date is "
             "corrected.",
    )
    is_overdue = fields.Boolean(
        string="Overdue", compute="_compute_is_overdue",
        search="_search_is_overdue",
        help="The deadline has passed and the authority has not been notified.",
    )
    hours_remaining = fields.Float(
        string="Hours Remaining", compute="_compute_is_overdue",
    )

    notification_state = fields.Selection(
        NOTIFICATION_STATES, string="Notification", default="pending",
        required=True, tracking=True,
        help="Not notifiable is a real answer, not a missing one: Article 33.1 "
             "only requires notification where the breach is likely to result "
             "in a risk to rights and freedoms. Article 33.5 requires the "
             "reason to be recorded either way.",
    )
    no_notification_reason = fields.Text(
        string="Why Not Notifiable", tracking=True,
        help="Required when the breach is not notifiable. An undocumented "
             "decision not to notify is indistinguishable from an oversight.",
    )

    # ── Article 33.3: what the notification must describe ────────
    nature_ids = fields.Many2many(
        "gdpr.data_type", string="Categories of Data",
        relation="gdpr_breach_data_type_rel",
        help="Article 33.3(a): the categories and approximate number of data "
             "subjects and records concerned.",
    )
    subject_category_ids = fields.Many2many(
        "gdpr.subject", string="Categories of Data Subjects",
        relation="gdpr_breach_subject_rel",
    )
    subject_count = fields.Integer(
        string="Affected Data Subjects",
        help="Approximate is acceptable — the article says 'approximate'.",
    )
    record_count = fields.Integer(string="Affected Records")
    consequence_assessment = fields.Text(
        string="Likely Consequences", tracking=True,
        help="Article 33.3(c): the likely consequences of the breach.",
    )
    measures_taken = fields.Text(
        string="Measures Taken", tracking=True,
        help="Article 33.3(d): the measures taken or proposed to address the "
             "breach and to mitigate its possible adverse effects.",
    )
    dpo_comment = fields.Text(
        string="Data Protection Officer",
        help="Article 33.3(b) names the DPO as a contact point in the "
             "notification.",
    )

    inventory_ids = fields.Many2many(
        "gdpr.inventory", string="Affected Processing Activities",
        relation="gdpr_breach_inventory_rel",
        help="Which processing activities the breach touched. Without this the "
             "breach cannot be tied to a purpose, a retention rule or a "
             "recipient category in the register.",
    )
    severity = fields.Selection(
        [("low", "Low"), ("medium", "Medium"), ("high", "High")],
        string="Severity", default="medium", tracking=True,
    )
    state = fields.Selection(
        [("open", "Open"), ("contained", "Contained"), ("closed", "Closed")],
        string="State", default="open", required=True, tracking=True,
    )

    notification_ids = fields.One2many(
        "gdpr.breach.notification", "breach_id", string="Notifications",
    )
    notification_count = fields.Integer(
        string="Notifications", compute="_compute_notification_count",
    )

    attachment_ids = fields.Many2many(
        "ir.attachment", string="Attachments",
        relation="gdpr_breach_attachment_rel",
        help="Evidence: logs, screenshots, the notification receipt.",
    )

    # ── Optional link to the management system ──────────────────
    # A breach IS a deviation from the regulation, so the link matters — but
    # the deviation model requires a partner (a breach has none) and refuses to
    # close before every action has reached is_ending (a reported breach cannot
    # wait for the root cause analysis). So: a pointer, never a requirement.
    #
    # A SOFT reference, deliberately not a Many2one.
    #
    # The management system is optional. A Many2one to a model from a module we
    # do not depend on either degrades to `_unknown` (no foreign key, a warning
    # on every load) or forces a hard depends that drags mgmtsystem into every
    # GDPR installation. gdpr_inventory_templates already made that mistake
    # once and fixed it by removing the field.
    #
    # An Integer stores the id, creates no foreign key and no warning, and the
    # bridge module — which DOES depend on both — turns it into a real record
    # via nonconformity. That is the same pattern as law_package_id.
    nonconformity_id = fields.Integer(
        string="Related Deviation", index=True,
        help="Id of the management system deviation this breach is one case "
             "of. A soft reference: it resolves through nonconformity when "
             "mgmtsystem_nonconformity is installed, and is simply an id "
             "otherwise.",
    )
    nonconformity_name = fields.Char(
        string="Deviation", compute="_compute_nonconformity_name",
        help="The referenced deviation, read through the optional model.",
    )

    @api.depends("nonconformity_id")
    def _compute_nonconformity_name(self):
        Deviation = self.env.get("mgmtsystem.nonconformity")
        for breach in self:
            breach.nonconformity_name = (
                Deviation.browse(breach.nonconformity_id).display_name
                if Deviation is not None and breach.nonconformity_id
                else False
            )

    def action_open_nonconformity(self):
        """Open the deviation, or explain that the module is absent."""
        self.ensure_one()
        if not self.nonconformity_id:
            return False
        if "mgmtsystem.nonconformity" not in self.env:
            raise UserError(_(
                "The management system is not installed in this database, so "
                "the referenced deviation cannot be opened."))
        return {
            "type": "ir.actions.act_window",
            "res_model": "mgmtsystem.nonconformity",
            "res_id": self.nonconformity_id,
            "view_mode": "form",
            "target": "current",
        }

    # ── Computed ────────────────────────────────────────────────
    @api.depends("awareness_date")
    def _compute_deadline(self):
        for breach in self:
            breach.deadline = (
                breach.awareness_date + timedelta(hours=NOTIFICATION_HOURS)
                if breach.awareness_date else False
            )

    @api.depends("deadline", "notification_state")
    def _compute_is_overdue(self):
        now = fields.Datetime.now()
        for breach in self:
            if not breach.deadline:
                breach.is_overdue = False
                breach.hours_remaining = 0.0
                continue
            delta = breach.deadline - now
            breach.hours_remaining = delta.total_seconds() / 3600.0
            breach.is_overdue = bool(
                breach.hours_remaining < 0
                and breach.notification_state in ("pending", "reported_late")
            )

    @api.model
    def _search_is_overdue(self, operator, value):
        """Filterable, not only computed.

        A clock you cannot filter on is not a clock: the officer's first
        question is "what is overdue right now", and that is a search.
        """
        if operator not in ("=", "!="):
            raise UserError(_(
                "Unsupported operator %(op)s for Overdue.") % {"op": operator})
        now = fields.Datetime.now()
        domain = [
            ("deadline", "<", now),
            ("notification_state", "in", ("pending", "reported_late")),
        ]
        if (operator == "=") == bool(value):
            return domain
        return [
            "|", ("deadline", ">=", now),
            ("notification_state", "not in", ("pending", "reported_late")),
        ]

    @api.depends("notification_ids")
    def _compute_notification_count(self):
        for breach in self:
            breach.notification_count = len(breach.notification_ids)

    # ── Constraints ─────────────────────────────────────────────
    @api.constrains("notification_state", "no_notification_reason")
    def _check_no_notification_reason(self):
        for breach in self:
            if (breach.notification_state == "not_required"
                    and not (breach.no_notification_reason or "").strip()):
                raise ValidationError(_(
                    "Breach '%s' is marked as not notifiable but states no "
                    "reason. Article 33.5 requires every breach to be "
                    "documented, including the ones you did not report.",
                ) % breach.name)

    @api.constrains("occurred_date", "awareness_date")
    def _check_dates(self):
        for breach in self:
            if (breach.occurred_date and breach.awareness_date
                    and breach.occurred_date > breach.awareness_date):
                raise ValidationError(_(
                    "Breach '%s': the breach cannot have occurred after you "
                    "became aware of it.",
                ) % breach.name)

    # ── Create / sequence ───────────────────────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("ref", _("New")) == _("New"):
                vals["ref"] = self.env["ir.sequence"].next_by_code(
                    "gdpr.breach") or _("New")
        return super().create(vals_list)

    # ── Notification flows ──────────────────────────────────────
    def action_mark_reported(self):
        """Mark as notified — late if the deadline has passed.

        The user does not choose between "reported" and "reported late": the
        clock decides. Asking would produce a register where a late
        notification is recorded as timely.
        """
        self.ensure_one()
        now = fields.Datetime.now()
        late = bool(self.deadline and now > self.deadline)
        self.notification_state = "reported_late" if late else "reported"
        return self._open_notification_wizard("authority")

    def action_mark_not_notifiable(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Why Not Notifiable"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "context": {"default_notification_state": "not_required"},
        }

    def _open_notification_wizard(self, kind):
        return {
            "type": "ir.actions.act_window",
            "name": _("Record Notification"),
            "res_model": "gdpr.breach.notification",
            "view_mode": "form",
            "target": "new",
            "context": {"default_breach_id": self.id, "default_kind": kind},
        }

    # ── Cron: the warning, never the decision ───────────────────
    @api.model
    def _cron_warn_upcoming_deadlines(self):
        """Schedule an activity before the deadline. Never notify anything.

        A breach notification is a legal act by a human. This cron only makes
        sure the human is reminded while there is still time to act.
        """
        now = fields.Datetime.now()
        threshold = now + timedelta(hours=12)
        upcoming = self.search([
            ("notification_state", "=", "pending"),
            ("deadline", ">", now),
            ("deadline", "<=", threshold),
            ("state", "!=", "closed"),
        ])
        warned = self.browse()
        for breach in upcoming:
            try:
                with self.env.cr.savepoint():
                    breach.activity_schedule(
                        act_type_xmlid="mail.mail_activity_data_todo",
                        date_deadline=breach.deadline.date(),
                        summary=_("Breach notification due: %s") % breach.ref,
                        note=_(
                            "The 72-hour deadline for '%(name)s' is %(deadline)s. "
                            "Notify the supervisory authority, or record why "
                            "the breach is not notifiable (Article 33.5).",
                            name=breach.name, deadline=breach.deadline),
                        user_id=breach.responsible_user_id.id,
                    )
            except Exception as exc:  # noqa: BLE001 — one bad record must not stop the rest
                _logger.exception(
                    "gdpr.breach: could not warn about %s: %s", breach.ref, exc)
                continue
            warned |= breach
        return warned


class GdprBreachNotification(models.Model):
    """One outbound act: to the authority, to the data subjects, or a supplement.

    WHY A MODEL AND NOT A BOOLEAN: Article 33.4 allows information to be
    provided in phases without undue further delay, and Article 34 is a
    separate act with its own content. A field `reported = True` cannot carry
    "notified 1 March, supplemented 5 March, 412 data subjects informed
    6 March". Putting that in the chatter would turn a legal document into a
    discussion.
    """

    _name = "gdpr.breach.notification"
    _description = "Breach Notification"
    _order = "sent_on desc, id desc"

    breach_id = fields.Many2one(
        "gdpr.breach", string="Breach", required=True, ondelete="cascade",
        index=True,
    )
    kind = fields.Selection(
        [
            ("authority", "To Supervisory Authority (Art. 33)"),
            ("subject", "To Data Subjects (Art. 34)"),
            ("supplement", "Supplementary Information (Art. 33.4)"),
        ],
        string="Kind", required=True, default="authority",
    )
    sent_on = fields.Datetime(
        string="Sent", required=True, default=fields.Datetime.now,
        help="When it was actually sent, not when it was prepared.",
    )
    reference = fields.Char(
        string="Case Reference",
        help="The authority's case number, or the dispatch reference.",
    )
    recipient_count = fields.Integer(
        string="Recipients",
        help="For a notification to data subjects: how many were informed.",
    )
    content = fields.Html(string="Content")
    acknowledged_on = fields.Datetime(
        string="Acknowledged",
        help="When the authority confirmed receipt. An unacknowledged "
             "notification is not the same as a received one.",
    )

    _sql_constraints = [
        ("breach_kind_sent_uniq",
         "unique(breach_id, kind, sent_on)",
         "A notification of the same kind, sent at the same moment, is already "
         "recorded for this breach."),
    ]

    @api.constrains("kind", "recipient_count")
    def _check_subject_count(self):
        for notification in self:
            if notification.kind == "subject" and notification.recipient_count < 0:
                raise ValidationError(_(
                    "Recipients cannot be negative."))
