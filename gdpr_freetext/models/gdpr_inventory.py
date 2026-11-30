# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""What a scan found, on the inventory itself.

The inventory already declares which fields carry personal data (`fields_ids`)
and what kind (`type_of_personal_data`). Neither is read by any rule: grep for
`type_of_personal_data ==` across odoo-gdpr returns nothing. These three
additions make the discovery visible and the contradiction searchable — they do
not make the classification automatic.
"""

from odoo import api, fields, models


class GdprInventory(models.Model):
    _inherit = "gdpr.inventory"

    freetext_field_ids = fields.Many2many(
        "ir.model.fields",
        relation="gdpr_inventory_freetext_field_rel",
        column1="inventory_id", column2="field_id",
        string="Free-Text Fields",
        readonly=True,
        help="Fields a confirmed scan found personal data in. Read-only: they "
             "are written by confirmation, not by hand. This is the discovery; "
             "`Fields` is the declaration — both are needed.",
    )
    assessment_ids = fields.One2many(
        "gdpr.field.assessment", "inventory_id", string="Scan Results",
        readonly=True,
    )
    assessment_count = fields.Integer(
        string="Scan Results", compute="_compute_assessment_count",
    )
    classification_conflict = fields.Boolean(
        string="Classification Conflict",
        compute="_compute_classification_conflict",
        search="_search_classification_conflict",
        help="The inventory is classified as general, but a confirmed scan "
             "found a pattern belonging to a special category. Set "
             "`type_of_personal_data` accordingly — nothing is changed for you.",
    )

    @api.depends("assessment_ids")
    def _compute_assessment_count(self):
        for inventory in self:
            inventory.assessment_count = len(inventory.assessment_ids)

    @api.depends("type_of_personal_data", "assessment_ids",
                 "assessment_ids.confirmed_by_id",
                 "assessment_ids.special_category")
    def _compute_classification_conflict(self):
        for inventory in self:
            inventory.classification_conflict = bool(
                inventory.type_of_personal_data == "general"
                and inventory.assessment_ids.filtered(
                    lambda a: a.confirmed_by_id and a.special_category)
            )

    @api.model
    def _search_classification_conflict(self, operator, value):
        if operator not in ("=", "!="):
            from odoo.exceptions import UserError
            raise UserError(
                "Unsupported operator %s for Classification Conflict." % operator)
        conflicted = self.search([
            ("type_of_personal_data", "=", "general"),
            ("assessment_ids.confirmed_by_id", "!=", False),
            ("assessment_ids.special_category", "=", True),
        ])
        if (operator == "=") == bool(value):
            return [("id", "in", conflicted.ids)]
        return [("id", "not in", conflicted.ids)]
