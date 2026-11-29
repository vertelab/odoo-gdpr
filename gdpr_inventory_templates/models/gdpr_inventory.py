# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Trace and transfer fields added to gdpr.inventory.

These live here rather than in gdpr_inventory because gdpr_inventory may not
depend on this module — a template model that the base module references by
name would be a circular dependency, and worse, a base module that cannot
install without the content module.

The fields are added to `gdpr.inventory` itself (not to a separate table), so
the register can be filtered on them: "which processing activities transfer
data outside the EEA?" is an Article 30 question, not a template question.
"""

from odoo import fields, models


class GdprInventory(models.Model):
    _inherit = "gdpr.inventory"

    template_id = fields.Many2one(
        "gdpr.inventory.template",
        string="From Template",
        readonly=True,
        copy=False,
        ondelete="set null",
        help="The template this inventory was created from. Empty for an "
             "inventory written by hand.",
    )
    template_line_id = fields.Many2one(
        "gdpr.inventory.template.line",
        string="From Template Line",
        readonly=True,
        copy=False,
        ondelete="set null",
        help="The template row that produced this inventory.",
    )

    # ── Third-country transfer (Art. 44-49) ─────────────────
    transfer_tool = fields.Selection(
        [
            ("none", "No transfer / not acceptable"),
            ("adequacy", "Adequacy decision (Art. 45)"),
            ("scc", "Standard contractual clauses (Art. 46.2 c)"),
            ("bcr", "Binding corporate rules (Art. 47)"),
            ("derogation", "Derogation (Art. 49)"),
        ],
        string="Transfer Mechanism",
        default="none",
        tracking=True,
        help="Which Chapter V mechanism makes the transfer lawful.",
    )
    transfer_tia_required = fields.Boolean(
        string="Transfer Impact Assessment Required",
        tracking=True,
    )
    transfer_supplementary_measures = fields.Text(
        string="Supplementary Measures",
        related="transfer_safeguards",
        store=True,
        readonly=False,
        translate=False,
        help="Mirror of Transfer Safeguards on gdpr.inventory. The canonical "
             "field lives in gdpr_inventory so that the Article 30 report and "
             "an installation without this module both work. Written through "
             "this alias, stored on the canonical field.",
    )
    transfer_note = fields.Text(
        string="Transfer Note",
        tracking=True,
        translate=True,
    )
