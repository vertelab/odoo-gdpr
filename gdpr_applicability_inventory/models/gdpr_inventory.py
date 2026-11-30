# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""From a processing activity to the article that governs it.

WHY NO FOREIGN KEY: the matrix is per ORGANISATION, the inventory is per
PROCESSING ACTIVITY (gdpr_applicability design D3). "Does Art. 35 apply to us?"
is one question per company; "how is this processing affected?" is a DPIA
question and a different capability. A Many2one would claim the matrix belongs
to one inventory, which is false.

The button is therefore a LOOKUP: it finds the company's latest matrix and
opens the row for the article the inventory rests on. If that article is not in
the matrix, it says so rather than opening the wrong row.
"""

import logging

from odoo import models

_logger = logging.getLogger(__name__)


class GdprInventory(models.Model):
    _inherit = "gdpr.inventory"

    def action_open_applicability(self):
        """Open the assessed row for this inventory's legal basis."""
        self.ensure_one()
        matrix = (
            self.env["gdpr.applicability"]
            .search(
                [("company_id", "=", self.company_id.id)],
                order="date desc, id desc",
                limit=1,
            )
        )
        if not matrix:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "warning",
                    "title": "No assessment",
                    "message": "Create an applicability matrix first.",
                },
            }

        article_ref = (self.lawsection_id.article_ref or "").strip()
        if not article_ref:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "info",
                    "title": "No article",
                    "message": "This inventory has no legal basis with an "
                    "article reference.",
                },
            }

        # The matrix assesses whole articles (5-49), not points. `6.1(f)`
        # therefore resolves to row `6`.
        article_no = article_ref.split(".")[0]
        line = matrix.line_ids.filtered(
            lambda row: row.article_ref == article_no
        )[:1]
        if not line:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "info",
                    "title": "Not assessed",
                    "message": "Article %s is not among the assessed articles."
                    % article_no,
                },
            }
        return {
            "type": "ir.actions.act_window",
            "name": "Article %s — %s" % (article_no, line.article_heading or ""),
            "res_model": "gdpr.application",
            "res_id": line.id,
            "view_mode": "form",
            "target": "new",
        }
