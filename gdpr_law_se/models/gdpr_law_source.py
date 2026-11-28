# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Extension of `gdpr.law.source` for a fetched act.

WHY an extension and not a new model: the source record is the same concept
in both modules — the document a corpus came from. The Swedish act only adds
what a fetched document needs: the raw bytes it arrived as, when it was last
fetched, and the count of provisions defined by it.

WHY the raw text and XML are attachments rather than fields: the parse can be
re-run from the stored bytes without a second network call, and 62 kB of XML
in a table column would be read on every source record listing.
"""

import hashlib

from odoo import api, fields, models
from odoo.exceptions import UserError

from .sfs_parser import parse_provisions, sfs_to_doc_id


class GdprLawSource(models.Model):
    _inherit = "gdpr.law.source"

    attachment_ids = fields.Many2many(
        "ir.attachment",
        "gdpr_law_source_attachment_rel",
        "source_id",
        "attachment_id",
        string="Stored files",
    )
    fetched_at = fields.Datetime(readonly=True)
    provision_ids = fields.One2many(
        "gdpr.law.provision", "source_id", string="Provisions"
    )
    provision_count = fields.Integer(compute="_compute_provision_count")

    @api.depends("provision_ids")
    def _compute_provision_count(self):
        Provision = self.env["gdpr.law.provision"]
        for source in self:
            source.provision_count = Provision.search_count(
                [("source_id", "=", source.id)]
            )

    def _store_attachment(self, name, content, mimetype):
        """Store `content` under `name` on this source, overwriting an earlier
        fetch of the same document. Returns the attachment id."""
        self.ensure_one()
        attachment = self.env["ir.attachment"].search(
            [
                ("res_model", "=", self._name),
                ("res_id", "=", self.id),
                ("name", "=", name),
            ],
            limit=1,
        )
        values = {"raw": content, "mimetype": mimetype}
        if attachment:
            attachment.write(values)
        else:
            values.update({"name": name, "res_model": self._name, "res_id": self.id})
            attachment = self.env["ir.attachment"].create(values)
        return attachment.id

    def _stored_document(self, name):
        """Return the raw bytes last stored under `name`, or None."""
        self.ensure_one()
        attachment = self.attachment_ids.filtered(lambda a: a.name == name)[:1]
        return attachment.raw if attachment else None

    def parsed_provisions(self):
        """Parse the stored `.text` of this source. No network access.

        Raises when nothing has been fetched yet, because an empty parse would
        otherwise read as "the act has no provisions" and remove the corpus.
        """
        self.ensure_one()
        raw = self._stored_document(self._text_attachment_name())
        if not raw:
            raise UserError(
                self.env._(
                    "No fetched text is stored for %(name)s. Run the fetch "
                    "first; the parse is always done from the stored copy.",
                    name=self.name,
                )
            )
        text = raw.decode("utf-8", errors="replace")
        return parse_provisions(text, self.valid_from)

    def _text_attachment_name(self):
        doc_id = sfs_to_doc_id(self.sfs)
        return (doc_id + ".text") if doc_id else False

    def action_open_provisions(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Provisions"),
            "res_model": "gdpr.law.provision",
            "view_mode": "list,form",
            "domain": [("source_id", "=", self.id)],
            "context": {"default_source_id": self.id},
        }

    def action_verify(self):
        """Compare the stored `.text` with the recorded checksum.

        Overrides the file-based check in `gdpr_law` because this source has
        no file on disk: the document was fetched, and the copy of record is
        the attachment stored at fetch time.
        """
        self.ensure_one()
        if self.kind != "se_statute":
            return super().action_verify()
        raw = self._stored_document(self._text_attachment_name())
        if not raw:
            raise UserError(
                self.env._(
                    "No fetched text is stored for %(name)s. Fetch it first.",
                    name=self.name,
                )
            )
        actual = hashlib.sha256(raw).hexdigest()
        if actual != self.checksum:
            raise UserError(
                self.env._(
                    "Checksum mismatch for %(name)s.\n\n"
                    "Recorded: %(recorded)s\n"
                    "Stored:   %(actual)s\n\n"
                    "The stored document has changed since it was fetched. "
                    "Nothing was modified.",
                    name=self.name,
                    recorded=self.checksum or self.env._("none"),
                    actual=actual,
                )
            )
        self.verified_at = fields.Datetime.now()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "title": self.env._("Verified"),
                "message": self.env._(
                    "The stored document matches the recorded checksum."
                ),
            },
        }

    def action_sync(self):
        """Open the sync wizard for this source."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Sync from Riksdagen"),
            "res_model": "gdpr.law.sync.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_source_id": self.id},
        }
