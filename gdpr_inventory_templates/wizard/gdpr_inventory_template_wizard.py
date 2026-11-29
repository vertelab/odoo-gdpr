# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Apply a template: one inventory per reviewed row.

The review checkbox is not decoration. A template applied with one click
creates eight inventories nobody has read — worse than an empty register,
because it looks complete in the Article 30 report while the row that mattered
is missing. So: the officer ticks the rows, ticks the confirmation, and gets
drafts. Nothing is activated, nothing is inventoried automatically.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class GdprInventoryTemplateWizard(models.TransientModel):
    _name = "gdpr.inventory.template.wizard"
    _description = "Create Inventories from a Template"

    business_type = fields.Selection(
        selection=lambda self: self.env["gdpr.inventory.template"]._fields[
            "business_type"].selection,
        string="Business Type",
        required=True,
    )
    employee_count = fields.Integer(
        string="Employees",
        default=1,
        required=True,
        help="Filters the rows: a requirement that only applies from five "
             "employees is not shown to a company with three.",
    )

    template_id = fields.Many2one(
        "gdpr.inventory.template",
        string="Template",
        compute="_compute_template",
        store=True,
    )
    line_ids = fields.Many2many(
        "gdpr.inventory.template.line",
        string="Processing Activities",
        relation="gdpr_template_wizard_line_rel",
        column1="wizard_id",
        column2="line_id",
        compute="_compute_lines",
        store=True,
        readonly=False,
    )
    line_count = fields.Integer(compute="_compute_lines", store=True)
    excluded_count = fields.Integer(
        string="Excluded (size)",
        compute="_compute_lines",
        store=True,
    )

    reviewed = fields.Boolean(
        string="I have reviewed the purposes and retention periods",
        default=False,
        help="Mandatory. A template is a start point; the officer is "
             "accountable for what it says (Article 5.2).",
    )

    @api.depends("business_type")
    def _compute_template(self):
        Template = self.env["gdpr.inventory.template"]
        for rec in self:
            rec.template_id = Template.search(
                [("business_type", "=", rec.business_type)], limit=1)

    @api.depends("template_id", "employee_count")
    def _compute_lines(self):
        for rec in self:
            if not rec.template_id:
                rec.line_ids = [(5, 0, 0)]
                rec.line_count = 0
                rec.excluded_count = 0
                continue
            count = rec.employee_count or 0
            # Bind count explicitly: a lambda closing over the loop variable is
            # the classic late-binding bug, and here it would silently filter
            # every record against the last record's headcount.
            applicable = rec.template_id.line_ids.filtered(
                lambda line, count=count: not line.min_employees
                or line.min_employees <= count)
            excluded = rec.template_id.line_ids - applicable
            rec.line_ids = [(6, 0, applicable.ids)]
            rec.line_count = len(applicable)
            rec.excluded_count = len(excluded)

    def action_create(self):
        """Create one draft inventory per selected row."""
        self.ensure_one()
        if not self.reviewed:
            raise UserError(_(
                "Review the purposes and retention periods before creating "
                "inventories. A template is a start point, not a finished "
                "Article 30 record — and the register is only as good as the "
                "review behind it."))

        Inventory = self.env["gdpr.inventory"]
        created = Inventory.browse()
        for line in self.line_ids:
            created |= Inventory.create(self._inventory_values(line))

        if not created:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("Nothing Created"),
                    "message": _(
                        "No processing activities were selected. Tick at least "
                        "one row, or write the inventory by hand."),
                    "type": "warning",
                    "sticky": False,
                },
            }

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Inventories Created"),
                "message": _(
                    "%(count)s draft inventories created from '%(template)s'. "
                    "Review each one before activating it.",
                    count=len(created), template=self.template_id.name),
                "type": "success",
                "sticky": False,
                "next": {
                    "type": "ir.actions.act_window",
                    "name": _("Inventories"),
                    "res_model": "gdpr.inventory",
                    "view_mode": "list,form",
                    "domain": [("id", "in", created.ids)],
                },
            },
        }

    def _inventory_values(self, line):
        """Map a template row onto a gdpr.inventory record."""
        self.ensure_one()
        return {
            "name": line.name,
            "purpose_limitation": line.purpose_limitation,
            "lawsection_id": line.lawsection_id.id,
            "lawsection_desc": line.relevance_note,
            "category": line.category_id.id,
            "role": line.role,
            "user_id": self.env.user.id,
            "state": "draft",
            "data_subject_ids": [(6, 0, line.data_subject_ids.ids)],
            "data_type_ids": [(6, 0, line.data_type_ids.ids)],
            "recipient_category_ids": [(6, 0, line.recipient_category_ids.ids)],
            "retention_months": line.retention_months,
            "restrict_method_id": line.restrict_method_id.id,
            "third_country_ids": [(6, 0, line.third_country_ids.ids)],
            "security_of_processing_ids": [(6, 0, self._security_ids(line).ids)],
            "transfer_tool": line.transfer_tool,
            "transfer_tia_required": line.transfer_tia_required,
            "transfer_supplementary_measures": line.transfer_supplementary_measures,
            "transfer_note": line.transfer_note,
            "template_id": line.template_id.id,
            "template_line_id": line.id,
        }

    def _security_ids(self, line):
        """Resolve the security measures named in the row's note.

        The note is free text (it must be readable), so the link to
        gdpr.security is a name match against the seeded baseline. A note that
        names nothing in the register simply yields no links — the text is
        still there, which is what an auditor reads.
        """
        Security = self.env["gdpr.security"]
        note = (line.security_note or "").lower()
        if not note:
            return Security.browse()
        found = Security.browse()
        for measure in Security.search([]):
            if measure.name and measure.name.lower() in note:
                found |= measure
        return found
