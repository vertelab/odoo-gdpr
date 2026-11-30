# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""From a processor engagement to the actions it produced.

A missing Article 28.3 term usually becomes a corrective action — "the
agreement must be amended to add the audit clause". The action lives in the
management system; the gap lives here. This is the edge between them.
"""

from odoo import fields, models


class GdprProcessor(models.Model):
    _inherit = "gdpr.processor"

    action_ids = fields.Many2many(
        "mgmtsystem.action",
        relation="gdpr_processor_mgmtsystem_action_rel",
        column1="processor_id", column2="action_id",
        string="Actions",
        help="Corrective actions raised against this engagement, typically for "
             "an Article 28.3 term that is not yet agreed.",
    )
