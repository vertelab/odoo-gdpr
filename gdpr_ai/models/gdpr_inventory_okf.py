# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Index the processing activity — never the people in it.

The distinction is the whole point of this file. `gdpr.inventory` describes a
processing activity: purpose, legal basis, role, categories, retention. That is
knowledge, and it should be findable by meaning ("which processing do we run
on customer data?").

`gdpr.object` holds the actual records — the people. That is personal data, and
it is never indexed here. A concept that mirrored a `gdpr.object` would outlive
the record it described, which is the Art. 17 breach this whole change exists
to prevent.
"""

import logging

from odoo import models

_logger = logging.getLogger(__name__)


class GdprInventory(models.Model):
    _name = "gdpr.inventory"
    _inherit = ["gdpr.inventory", "ai.okf.mixin"]

    def _okf_artifact_type(self):
        """The inventory's own artifact type, seeded by gdpr_ai."""
        return "gdpr_inventory"

    def _okf_body_source(self):
        """What the concept says: purpose, basis, role, categories.

        Deliberately NOT the restriction domain and NOT the object ids. The
        domain is a query, not knowledge, and the object ids name the people
        the processing is about.
        """
        self.ensure_one()
        parts = [
            self.name or "",
            self.purpose_limitation or "",
            self.lawsection_id.name or "",
            self.lawsection_id.article_ref or "",
            dict(self._fields["role"].selection).get(self.role, "") if "role" in self._fields else "",
            ", ".join(self.data_subject_ids.mapped("name")),
            ", ".join(self.data_type_ids.mapped("name")),
            ", ".join(self.recipient_category_ids.mapped("name")),
        ]
        if "retention_months" in self._fields and self.retention_months:
            parts.append("Retention: %s months" % self.retention_months)
        return "\n".join(part for part in parts if part)

    def _okf_summary_source(self):
        """A one-line summary an officer would recognise."""
        self.ensure_one()
        basis = self.lawsection_id.article_ref or ""
        return "%s — %s %s" % (
            self.name or "",
            self.lawsection_id.name or "",
            ("(%s)" % basis) if basis else "",
        )
