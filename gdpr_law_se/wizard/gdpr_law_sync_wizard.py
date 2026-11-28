# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Sync wizard: fetch, show the change report, write only on confirmation.

WHY two buttons and not one: a sync that writes as it reads cannot show what
it is about to change, and the corpus is the basis for audit documents. The
operator sees the report first; `action_apply` is the confirmation.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models import gdpr_law_sync


class GdprLawSyncWizard(models.TransientModel):
    _name = "gdpr.law.sync.wizard"
    _description = "Sync a Swedish statute from Riksdagen"

    source_id = fields.Many2one(
        "gdpr.law.source",
        required=True,
        domain=[("kind", "=", "se_statute")],
        default=lambda self: self._default_source(),
    )
    state = fields.Selection(
        [("draft", "Not fetched"), ("fetched", "Fetched")],
        default="draft",
        readonly=True,
    )
    fetched_at = fields.Datetime(readonly=True)
    added = fields.Integer(readonly=True)
    changed = fields.Integer(readonly=True)
    removed = fields.Integer(readonly=True)
    unchanged = fields.Integer(readonly=True)
    report = fields.Text(
        readonly=True,
        help="What the sync found, before anything was written",
    )

    @api.model
    def _default_source(self):
        return self.env.ref("gdpr_law_se.source_se_2018_218", raise_if_not_found=False)

    def action_fetch(self):
        """Fetch the act and report the difference. Writes nothing."""
        self.ensure_one()
        fetched = gdpr_law_sync.fetch_act(self.source_id)
        report = gdpr_law_sync.compare(self.source_id, fetched["provisions"])
        self.write(
            {
                "state": "fetched",
                "fetched_at": fields.Datetime.now(),
                "added": len(report["added"]),
                "changed": len(report["changed"]),
                "removed": len(report["removed"]),
                "unchanged": report["unchanged"],
                "report": self._render_report(fetched, report),
            }
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_apply(self):
        """Write the reported difference. Requires a prior fetch.

        The provisions are parsed from the document stored by the fetch, not
        fetched again: the operator confirms the report they were shown, and a
        second network call could return something else.
        """
        self.ensure_one()
        if self.state != "fetched":
            raise UserError(
                _("Fetch the act first. The report must be seen before writing.")
            )
        report = gdpr_law_sync.compare(
            self.source_id, self.source_id.parsed_provisions()
        )
        written = gdpr_law_sync.apply_report(self.source_id, report)
        self.report = _(
            "%(written)s provisions written.\n\n%(previous)s",
            written=written,
            previous=self.report,
        )
        self.state = "draft"
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def _render_report(self, fetched, report):
        lines = [
            _("%(title)s", title=fetched["title"] or self.source_id.name),
            _("Document: %(doc_id)s", doc_id=fetched["doc_id"]),
            _("Amended to: %(amended)s", amended=fetched["amended_to"] or "—"),
            "",
            _("Added: %(count)s", count=len(report["added"])),
            _("Changed: %(count)s", count=len(report["changed"])),
            _("Removed: %(count)s", count=len(report["removed"])),
            _("Unchanged: %(count)s", count=report["unchanged"]),
        ]
        if not (report["added"] or report["changed"] or report["removed"]):
            lines.append("")
            lines.append(_("Nothing changed."))
            return "\n".join(lines)
        for parsed in report["added"]:
            lines.append(
                "  + %s kap. %s%s § (%s)"
                % (
                    parsed["chapter"],
                    parsed["section"],
                    parsed["section_suffix"],
                    parsed["valid_from"],
                )
            )
        for existing, parsed in report["changed"]:
            lines.append("  ~ %s  (%s)" % (existing.citation(), parsed["valid_from"]))
        for existing in report["removed"]:
            lines.append("  - %s  (%s)" % (existing.citation(), existing.valid_from))
        return "\n".join(lines)
