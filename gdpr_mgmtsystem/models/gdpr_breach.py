# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Turn the breach's soft deviation reference into a real relation.

gdpr_breach stores `nonconformity_id` as an Integer because it cannot depend on
the management system. This bridge depends on both, so it can declare the real
Many2one — and the inverse on the deviation.

WHY NOT CHANGE THE INTEGER TO A MANY2ONE HERE: two fields for one value is how
this project has already produced three _unknown fields and one duplicated
transfer field. The Integer stays the storage; this field is the typed view of
it, computed and inverse-written. A bridge that redefines the base field's type
would break every database where the bridge is later uninstalled.
"""

from odoo import api, fields, models


class GdprBreach(models.Model):
    _inherit = "gdpr.breach"

    nonconformity_id_ref = fields.Many2one(
        "mgmtsystem.nonconformity",
        string="Related Deviation",
        compute="_compute_nonconformity_ref",
        inverse="_inverse_nonconformity_ref",
        search="_search_nonconformity_ref",
        store=False,
        help="The deviation this breach is one case of. The stored value is "
             "`nonconformity_id` (an Integer, so gdpr_breach installs without "
             "the management system); this is the typed view of it.",
    )

    @api.depends("nonconformity_id")
    def _compute_nonconformity_ref(self):
        Deviation = self.env["mgmtsystem.nonconformity"]
        for breach in self:
            breach.nonconformity_id_ref = (
                Deviation.browse(breach.nonconformity_id)
                if breach.nonconformity_id else Deviation
            )

    def _inverse_nonconformity_ref(self):
        for breach in self:
            breach.nonconformity_id = breach.nonconformity_id_ref.id or 0

    @api.model
    def _search_nonconformity_ref(self, operator, value):
        if operator in ("=", "!=") and isinstance(value, int):
            return [("nonconformity_id", operator, value)]
        if operator in ("=", "!=") and value is False:
            return [("nonconformity_id", "=" if operator == "=" else "!=", 0)]
        return [("nonconformity_id", "in", [value])]
