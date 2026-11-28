# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""The provenance of a corpus: which document it came from, and whether it
still matches.

WHY a separate model: an article without a source is just a paragraph of
text. The whole point of this module is that a citation can be *proven* to
come from the authentic publication — publisher, publication reference and
the SHA-256 of the file. Without that, the corpus is no better than quoting
a website.
"""

import hashlib
import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class GdprLawSource(models.Model):
    _name = "gdpr.law.source"
    _description = "Source of a legal corpus"
    _order = "kind, name"

    name = fields.Char(required=True, help="Short name, e.g. 'Regulation (EU) 2016/679'")
    kind = fields.Selection(
        selection=[
            ("eu_regulation", "EU regulation"),
            ("se_statute", "Swedish statute"),
        ],
        required=True,
        default="eu_regulation",
    )
    publisher = fields.Char(
        help="Issuing body, e.g. 'Publications Office' or 'Regeringskansliet'",
    )
    publication_ref = fields.Char(
        help="Where it was published, e.g. 'EUT L 119/1, 4.5.2016'",
    )
    celex = fields.Char(help="CELEX number for EU acts, e.g. 32016R0679")
    sfs = fields.Char(help="SFS number for Swedish statutes, e.g. 2018:218")
    language = fields.Char(default="SV", size=5)
    checksum = fields.Char(
        string="SHA-256",
        help="Checksum of the source file this corpus was extracted from",
    )
    source_file = fields.Char(
        help="Path to the source file, relative to the repository root",
    )
    verified_at = fields.Datetime(readonly=True)
    valid_from = fields.Date(
        help="Date the act entered into force in this version",
    )
    valid_to = fields.Date(help="Date this version ceased to apply, if it has")
    article_count = fields.Integer(compute="_compute_counts")
    recital_count = fields.Integer(compute="_compute_counts")
    note = fields.Text()

    def _compute_counts(self):
        Article = self.env["gdpr.law.article"]
        Recital = self.env["gdpr.law.recital"]
        for source in self:
            source.article_count = Article.search_count(
                [("source_id", "=", source.id)]
            )
            source.recital_count = Recital.search_count(
                [("source_id", "=", source.id)]
            )

    def action_verify(self):
        """Recompute the checksum of the source file and compare.

        Reports both checksums on a mismatch. Never rewrites the corpus: a
        changed file means a new version of the act, which is a decision for a
        human, not a side effect of pressing a button.
        """
        for source in self:
            if not source.source_file:
                raise UserError(
                    _("No source file is recorded for %(name)s.", name=source.name)
                )
            actual = source._compute_file_checksum()
            if not actual:
                raise UserError(
                    _("The source file %(path)s cannot be read.", path=source.source_file)
                )
            if actual == source.checksum:
                source.verified_at = fields.Datetime.now()
                return {
                    "type": "ir.actions.client",
                    "tag": "display_notification",
                    "params": {
                        "type": "success",
                        "title": _("Verified"),
                        "message": _("The corpus matches its source file."),
                    },
                }
            raise UserError(
                _(
                    "Checksum mismatch for %(name)s.\n\n"
                    "Recorded: %(recorded)s\n"
                    "Actual:   %(actual)s\n\n"
                    "The file has changed. A changed act is a new version with its "
                    "own checksum, not an overwrite. Nothing was modified.",
                    name=source.name,
                    recorded=source.checksum or _("none"),
                    actual=actual,
                )
            )
        return True

    def _compute_file_checksum(self):
        """Return the SHA-256 of the source file, or False if unreadable.

        Resolution order: absolute path, then relative to the addons root
        (the directory holding `gdpr_law` and `gdpr_inventory`).
        """
        self.ensure_one()
        from pathlib import Path

        candidates = [Path(self.source_file)]
        addons_root = Path(__file__).resolve().parents[2]
        candidates.append(addons_root / self.source_file)
        for candidate in candidates:
            if candidate.is_file():
                digest = hashlib.sha256()
                with candidate.open("rb") as handle:
                    for chunk in iter(lambda: handle.read(65536), b""):
                        digest.update(chunk)
                return digest.hexdigest()
        _logger.warning("source file not found for %s: %s", self.name, self.source_file)
        return False
