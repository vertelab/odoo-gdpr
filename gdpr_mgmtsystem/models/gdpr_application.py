# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""The action plan for an applicability gap.

WHY THE FIELD LIVES HERE and not in gdpr_applicability: a Many2many to
`mgmtsystem.action` cannot be declared in a module that does not depend on the
management system — Odoo degrades the comodel to `_unknown`, and Odoo 18
refuses to add a field at runtime ("not defined in the Python class"). So the
relation belongs in the module that can require both ends. Same pattern as
gdpr_applicability_inventory.
"""

from odoo import fields, models


class GdprApplication(models.Model):
    _inherit = "gdpr.application"

    action_ids = fields.Many2many(
        "mgmtsystem.action",
        relation="gdpr_application_mgmtsystem_action_rel",
        column1="application_id", column2="action_id",
        string="Actions",
        help="The action plan for an obligation that does not hold yet.",
    )
