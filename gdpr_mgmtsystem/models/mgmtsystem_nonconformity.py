# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""The inverse of a breach's deviation link.

gdpr_breach declares `nonconformity_id` as a soft Integer because it cannot
depend on the management system. This bridge depends on both, so it owns the
inverse: from a deviation, which breach records point at it.

WHY THE INVERSE AND NOT A FORWARD FIELD: a Many2one needs a comodel, a comodel
needs a depends, and gdpr_breach must install on a pure GDPR database. The
bridge is the only place where both models are guaranteed present.
"""

from odoo import api, fields, models


class MgmtSystemNonconformity(models.Model):
    _inherit = "mgmtsystem.nonconformity"

    # Computed, not a One2many: gdpr.breach stores the link as an Integer
    # (`nonconformity_id`), because gdpr_breach must install without this
    # module. A One2many needs a stored Many2one on the other side, and there
    # is none — so the inverse is computed from the Integer.
    gdpr_breach_ids = fields.One2many(
        "gdpr.breach", "nonconformity_id_ref", string="Data Breaches",
        compute="_compute_gdpr_breach_ids",
        help="Personal data breaches that record this deviation. A breach IS a "
             "deviation, but it carries a 72-hour clock and an obligation to "
             "notify that a quality deviation does not — so it lives in its "
             "own model and points here.",
    )

    def _compute_gdpr_breach_ids(self):
        Breach = self.env["gdpr.breach"]
        for deviation in self:
            deviation.gdpr_breach_ids = Breach.search(
                [("nonconformity_id", "=", deviation.id)])
