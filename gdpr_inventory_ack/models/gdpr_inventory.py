# -*- coding: utf-8 -*-
##############################################################################
#
#    Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
#
#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU Affero General Public License as
#    published by the Free Software Foundation, either version 3 of the
#    License, or (at your option) any later version.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU Affero General Public License for more details.
#
#    You should have received a copy of the GNU Affero General Public License
#    along with this program.  If not, see <http://www.gnu.org/licenses/>.
#
##############################################################################

from odoo import api, fields, models


class GdprInventory(models.Model):
    """A processing activity is an acknowledgeable document.

    The version marker is the legal basis reference together with the purpose
    limitation — the two fields that actually constitute the basis. Change
    either and the basis has changed.
    """

    _inherit = "gdpr.inventory"

    ack_required_role_ids = fields.Many2many(
        "document.ack.role", string="Must be known by",
        help="The staff groups that have to be informed of this processing "
             "activity and the basis it rests on.",
    )
    # Reference kan inte vara inverse för en One2many — fältet lagrar
    # "model,id" som en sträng, och ORM:en kräver en kolumn som pekar tillbaka.
    # En compute med search gör samma sak och tål att målet raderas.
    acknowledgement_ids = fields.One2many(
        "document.acknowledgement", string="Acknowledgements",
        compute="_compute_acknowledgement_ids",
        search="_search_acknowledgement_ids",
    )

    def _compute_acknowledgement_ids(self):
        for rec in self:
            rec.acknowledgement_ids = self.env["document.acknowledgement"].search([
                ("source", "=", "gdpr.inventory,%s" % rec.id),
            ])

    def _search_acknowledgement_ids(self, operator, value):
        return [("source", "=", "gdpr.inventory,%s" % value)]

    acknowledgement_count = fields.Integer(
        compute="_compute_acknowledgement_stats",
    )
    acknowledgement_stale_count = fields.Integer(
        compute="_compute_acknowledgement_stats",
    )

    def _ack_version_label(self):
        """The legal basis and the purpose limitation, e.g. '6.1(f) | Löneadmin'.

        Returns False when neither is set — an inventory without a basis cannot
        be acknowledged, because there is nothing to confirm.
        """
        self.ensure_one()
        reference = self.lawsection_ref or ""
        purpose = (self.purpose_limitation or "").strip()
        if not reference and not purpose:
            return False
        return "%s | %s" % (reference, purpose)

    @api.depends("acknowledgement_ids", "acknowledgement_ids.is_stale")
    def _compute_acknowledgement_stats(self):
        for rec in self:
            rec.acknowledgement_count = len(rec.acknowledgement_ids)
            rec.acknowledgement_stale_count = len(
                rec.acknowledgement_ids.filtered("is_stale")
            )

    def action_view_acknowledgements(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.name,
            "res_model": "document.acknowledgement",
            "view_mode": "list,form",
            "domain": [
                ("source", "=", "gdpr.inventory,%s" % self.id),
            ],
            "context": {
                "default_source": "gdpr.inventory,%s" % self.id,
            },
        }

    def action_acknowledge_for_employee(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Ny kvittering",
            "res_model": "document.acknowledgement",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_source": "gdpr.inventory,%s" % self.id,
            },
        }

    def _acknowledgement_coverage(self):
        """Who is missing a current acknowledgement for this processing."""
        self.ensure_one()
        self.invalidate_recordset(
            ["acknowledgement_ids", "ack_required_role_ids"])
        employees = self.env["hr.employee"].search([
            ("company_id", "in", [self.company_id.id, False]),
        ])
        if self.ack_required_role_ids:
            employees = employees.filtered(
                lambda e: e.ack_role_ids & self.ack_required_role_ids
            )

        current = self._ack_version_label()
        by_employee = {}
        for ack in self.acknowledgement_ids:
            by_employee.setdefault(ack.employee_id.id, []).append(ack)

        missing = self.env["hr.employee"]
        stale = self.env["hr.employee"]
        ok = self.env["hr.employee"]
        for employee in employees:
            own = by_employee.get(employee.id, [])
            if not own:
                missing |= employee
            elif any(a.version == current for a in own):
                ok |= employee
            else:
                stale |= employee
        return {
            "missing": missing,
            "stale": stale,
            "ok": ok,
            "required": employees,
        }
