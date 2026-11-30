# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Scan a sample of records for personal-data patterns.

WHY A SAMPLE AND NOT THE TABLE: an unbounded search over res.partner in a
database with half a million records is an incident, not an analysis. And a
scan that takes an hour is never run again.

WHY THE SAMPLE SIZE IS REPORTED: `search(limit=N)` without an order returns an
arbitrary subset. That is what a scan can honestly give — but "0 hits" must
never be read as "no personal data". The result says "0 hits in 200 of 48 213".

WHY NO sudo(): the scan runs with the user's rights, so an officer who may not
read a record gets no hits in it and learns nothing about it.
"""

import logging

from odoo import _, api, fields, models
from odoo.tools import html2plaintext

_logger = logging.getLogger(__name__)

DEFAULT_SAMPLE = 200
SAMPLE_CEILING = 2000


class GdprFieldScan(models.TransientModel):
    _name = "gdpr.field.scan"
    _description = "Scan Free-Text Fields for Personal Data"

    inventory_id = fields.Many2one(
        "gdpr.inventory", string="Inventory", required=True,
    )
    field_ids = fields.Many2many(
        "ir.model.fields", string="Fields to Scan",
        help="Leave empty to scan every text-like field of the inventory's "
             "model. Only Char, Text and Html fields are scanned.",
    )
    pattern_ids = fields.Many2many(
        "gdpr.field.pattern", string="Patterns",
        help="Leave empty to use every active pattern.",
    )
    sample_size = fields.Integer(
        string="Sample Size", default=DEFAULT_SAMPLE, required=True,
        help="How many records to read. Capped at %s." % SAMPLE_CEILING,
    )

    def _fields_to_scan(self):
        self.ensure_one()
        if self.field_ids:
            return self.field_ids.filtered(lambda f: f.ttype in ("char", "text", "html"))
        return self.env["ir.model.fields"].search([
            ("model_id", "=", self.inventory_id.inventory_model.id),
            ("ttype", "in", ("char", "text", "html")),
            ("store", "=", True),
        ])

    def _patterns(self):
        self.ensure_one()
        return self.pattern_ids or self.env["gdpr.field.pattern"].search(
            [("active", "=", True)])

    def action_scan(self):
        self.ensure_one()
        inventory = self.inventory_id
        model_name = inventory.inventory_model.model
        Model = self.env[model_name]

        sample = max(1, min(self.sample_size or DEFAULT_SAMPLE, SAMPLE_CEILING))
        ceiling_applied = (self.sample_size or 0) > SAMPLE_CEILING

        fields_to_scan = self._fields_to_scan()
        patterns = self._patterns()
        if not fields_to_scan or not patterns:
            return self._notify(_("Nothing to scan"),
                                _("No text fields or no patterns to match."),
                                "warning")

        total = Model.search_count([])
        records = Model.search([], limit=sample)
        read = len(records)
        names = [f.name for f in fields_to_scan]

        Assessment = self.env["gdpr.field.assessment"]
        hits_total = 0
        for field in fields_to_scan:
            for pattern in patterns:
                hits = 0
                for record in records:
                    try:
                        value = record[field.name]
                    except Exception:  # noqa: BLE001 — an unreadable field is not a hit
                        continue
                    if not value:
                        continue
                    if field.ttype == "html":
                        # Match the text, not the markup: a long numeric
                        # sequence inside a style attribute is not a card
                        # number.
                        value = html2plaintext(value)
                    hits += pattern._find_hits(value)
                if hits:
                    hits_total += hits
                Assessment.create({
                    "inventory_id": inventory.id,
                    "field_id": field.id,
                    "pattern_id": pattern.id,
                    "hit_count": hits,
                    "sample_size": read,
                    "total_records": total,
                    "ceiling_applied": ceiling_applied,
                })

        message = _(
            "%(hits)s hits in %(read)s of %(total)s records, across %(fields)s "
            "fields and %(patterns)s patterns.",
            hits=hits_total, read=read, total=total,
            fields=len(names), patterns=len(patterns))
        if ceiling_applied:
            message += " " + _("The sample size was capped at %s.") % SAMPLE_CEILING
        return self._notify(_("Scan Complete"), message, "success")

    def _notify(self, title, message, kind):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": title,
                "message": message,
                "type": kind,
                "sticky": False,
            },
        }

    @api.model
    def _cron_scan_active_inventories(self):
        """Nightly scan of the active, locally stored inventories."""
        inventories = self.env["gdpr.inventory"].search([
            ("state", "=", "active"),
            ("data_local", "=", True),
            ("inventory_model", "!=", False),
        ])
        scanned = 0
        for inventory in inventories:
            try:
                with self.env.cr.savepoint():
                    self.create({
                        "inventory_id": inventory.id,
                        "sample_size": DEFAULT_SAMPLE,
                    }).action_scan()
                    scanned += 1
            except Exception as error:  # noqa: BLE001 — one inventory must not stop the run
                _logger.exception(
                    "gdpr.freetext: scan failed for inventory %s: %s",
                    inventory.name, error)
        _logger.info("gdpr.freetext: scanned %s inventories", scanned)
        return scanned
