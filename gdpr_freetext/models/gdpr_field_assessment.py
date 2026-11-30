# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""One scan result: this field, this pattern, this many hits, in this sample.

WHY HISTORY AND NOT UPDATE IN PLACE: a retention rule that rests on a scan from
last year is worthless without knowing when the scan was made. Each scan writes
its own row.

WHY CONFIRMATION IS REQUIRED: a regex that produces false positives builds a
register out of noise. A field called `reference` holding sixteen digits is not
a card number. Nothing changes until a person has looked.
"""

import logging

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class GdprFieldAssessment(models.Model):
    _name = "gdpr.field.assessment"
    _description = "Free-Text Field Assessment"
    _order = "scanned_at desc, id desc"

    inventory_id = fields.Many2one(
        "gdpr.inventory", string="Inventory", required=True,
        ondelete="cascade", index=True,
    )
    model_id = fields.Many2one(
        related="inventory_id.inventory_model", string="Model", store=True,
    )
    field_id = fields.Many2one(
        "ir.model.fields", string="Field", required=True, ondelete="cascade",
    )
    field_name = fields.Char(related="field_id.name", string="Field Name")
    pattern_id = fields.Many2one(
        "gdpr.field.pattern", string="Pattern", required=True, ondelete="cascade",
    )
    special_category = fields.Boolean(
        related="pattern_id.special_category", store=True,
    )

    hit_count = fields.Integer(string="Hits", default=0)
    sample_size = fields.Integer(
        string="Records Read", default=0,
        help="How many records the scan actually read. Shown next to the hit "
             "count, because '0 hits' and '0 hits in 200 of 48 213' are "
             "different statements.",
    )
    total_records = fields.Integer(
        string="Records in Model", default=0,
        help="How many records exist. The sample is a sample.",
    )
    ceiling_applied = fields.Boolean(
        string="Sample Capped",
        help="The requested sample size was above the ceiling and was reduced.",
    )
    scanned_at = fields.Datetime(default=fields.Datetime.now, required=True)

    confirmed_by_id = fields.Many2one(
        "res.users", string="Confirmed By", readonly=True,
    )
    confirmed_at = fields.Datetime(string="Confirmed At", readonly=True)
    dismissed = fields.Boolean(string="Dismissed", readonly=True)
    dismiss_reason = fields.Text(string="Why Dismissed")

    _sql_constraints = [
        ("assessment_uniq",
         "unique(inventory_id, field_id, pattern_id, scanned_at)",
         "This assessment is already recorded for this scan."),
    ]

    @api.constrains("dismissed", "dismiss_reason")
    def _check_dismiss_reason(self):
        for assessment in self:
            if assessment.dismissed and not (assessment.dismiss_reason or "").strip():
                raise ValidationError(_(
                    "Dismissing an assessment requires a reason. A dismissed "
                    "hit with no reason is indistinguishable from one nobody "
                    "looked at."))

    @api.constrains("confirmed_by_id", "dismissed")
    def _check_not_both(self):
        for assessment in self:
            if assessment.confirmed_by_id and assessment.dismissed:
                raise ValidationError(_(
                    "An assessment cannot be both confirmed and dismissed."))

    def action_confirm(self):
        """Confirm the hit: the field now counts as carrying personal data."""
        for assessment in self:
            if assessment.dismissed:
                raise ValidationError(_(
                    "A dismissed assessment cannot be confirmed."))
            assessment.write({
                "confirmed_by_id": self.env.user.id,
                "confirmed_at": fields.Datetime.now(),
            })
            assessment.inventory_id.freetext_field_ids = [
                (4, assessment.field_id.id)]
        return True

    def action_dismiss(self, reason=None):
        """Dismiss the hit. Requires a reason — a regex can be wrong."""
        for assessment in self:
            reason = reason or assessment.dismiss_reason
            if not (reason or "").strip():
                raise ValidationError(_(
                    "Dismissing an assessment requires a reason."))
            assessment.write({"dismissed": True, "dismiss_reason": reason})
        return True

    @api.model
    def _cron_prune_dismissed(self):
        """Drop dismissed assessments older than a year.

        A dismissed hit is noise; a year of it is a growing table. Confirmed
        assessments are kept: they are the basis for a classification.
        """
        cutoff = fields.Datetime.subtract(fields.Datetime.now(), months=12)
        old = self.search([
            ("dismissed", "=", True),
            ("scanned_at", "<", cutoff),
        ])
        count = len(old)
        old.unlink()
        _logger.info("gdpr.freetext: pruned %s dismissed assessments", count)
        return count
