# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Provisions of a Swedish statute: `2 kap. 1 §` with its periods of force.

WHY validity periods on the provision and not only on the act: lag (2018:218)
prints `1 kap. 3 §` twice — once as ceasing to apply on 2027-01-01 and once as
entering into force on 2027-01-01. They are different rules with the same
number. An inventory drawn up in 2026 must be explained with the version in
force in 2026, so the lookup takes a date.

WHY `section_suffix`: the act contains `7 kap. 3 a §`. Dropping the letter
would merge it with `7 kap. 3 §` and lose a provision.

WHY `heading` is stored separately: the marginal heading (`Rättslig
förpliktelse`) describes the provision but is not part of its text. If it were
left in the text stream it would be appended to the PREVIOUS provision, which
prints before it.
"""

import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

CITATION_RE = re.compile(
    r"^\s*(?P<sfs>\d{4}:\d+)\s+(?P<chapter>\d{1,2})\s*kap\.\s*"
    r"(?P<section>\d{1,2})(?:\s*(?P<suffix>[a-z]))?\s*§\s*$"
)


class GdprLawProvision(models.Model):
    _name = "gdpr.law.provision"
    _description = "Provision of a Swedish statute"
    _order = "source_id, chapter, section, section_suffix, valid_from"
    _rec_name = "display_label"

    chapter = fields.Integer(required=True, index=True)
    section = fields.Integer(required=True, index=True)
    section_suffix = fields.Char(
        size=2,
        help="Letter suffix of the section, e.g. 'a' in 7 kap. 3 a §",
    )
    heading = fields.Char(help="Marginal heading printed before the provision")
    text = fields.Text(required=True)
    valid_from = fields.Date(required=True, index=True)
    valid_to = fields.Date(
        index=True,
        help="Day the provision ceased to apply. Empty means still in force.",
    )
    raw_marker = fields.Char(
        help="The SFS change marker as printed, e.g. /Upphör att gälla U:2027-01-01/",
    )
    source_id = fields.Many2one(
        "gdpr.law.source",
        required=True,
        ondelete="cascade",
        index=True,
    )
    display_label = fields.Char(compute="_compute_display_label", store=True)

    _sql_constraints = [
        (
            "provision_key_uniq",
            "unique(source_id, chapter, section, section_suffix, valid_from)",
            "A provision number must be unique per source and period of force.",
        )
    ]

    @api.depends("chapter", "section", "section_suffix", "heading", "source_id.sfs")
    def _compute_display_label(self):
        for provision in self:
            provision.display_label = provision.citation()

    def citation(self):
        """`2018:218 2 kap. 1 §` — how the provision is cited."""
        self.ensure_one()
        suffix = " %s" % self.section_suffix if self.section_suffix else ""
        return "%s %s kap. %s%s §" % (
            self.source_id.sfs or self.source_id.name,
            self.chapter,
            self.section,
            suffix,
        )

    @api.constrains("valid_from", "valid_to")
    def _check_period(self):
        for provision in self:
            if provision.valid_to and provision.valid_from > provision.valid_to:
                raise ValidationError(
                    _(
                        "%(label)s ceases to apply before it enters into force.",
                        label=provision.citation(),
                    )
                )

    @api.constrains("chapter", "section", "section_suffix", "valid_from", "valid_to")
    def _check_no_overlap(self):
        """Two versions of one provision may not both be in force on a day."""
        for provision in self:
            overlapping = self.search(
                [
                    ("id", "!=", provision.id),
                    ("source_id", "=", provision.source_id.id),
                    ("chapter", "=", provision.chapter),
                    ("section", "=", provision.section),
                    ("section_suffix", "=", provision.section_suffix or False),
                    "|",
                    ("valid_to", "=", False),
                    ("valid_to", ">", provision.valid_from),
                    ("valid_from", "<", provision.valid_to or "9999-12-31"),
                ]
            )
            if overlapping:
                raise ValidationError(
                    _(
                        "%(label)s overlaps an existing version starting "
                        "%(date)s. Two versions of one provision may not be in "
                        "force at the same time.",
                        label=provision.citation(),
                        date=overlapping[0].valid_from,
                    )
                )

    @api.model
    def get_provision(self, chapter, section, date=None, section_suffix=""):
        """Return the version of `chapter kap. section §` in force on `date`.

        A provision applies on its `valid_from` day and up to but excluding
        its `valid_to` day, so two versions that share a changeover date do
        not overlap. With no date, today is used.
        """
        date = date and fields.Date.to_date(date) or fields.Date.context_today(self)
        return self.search(
            [
                ("chapter", "=", chapter),
                ("section", "=", section),
                ("section_suffix", "=", section_suffix or False),
                ("valid_from", "<=", date),
                "|",
                ("valid_to", "=", False),
                ("valid_to", ">", date),
            ],
            order="valid_from desc",
            limit=1,
        )

    @api.model
    def _values_from_parsed(self, source, parsed, for_write=False):
        """Map one dict from `sfs_parser.parse_provisions` to field values."""
        values = {
            "chapter": parsed["chapter"],
            "section": parsed["section"],
            "section_suffix": parsed["section_suffix"] or False,
            "heading": parsed["heading"] or False,
            "text": parsed["text"],
            "valid_from": parsed["valid_from"] or source.valid_from,
            "valid_to": parsed["valid_to"] or False,
            "raw_marker": parsed["raw_marker"] or False,
        }
        if not for_write:
            values["source_id"] = source.id
        return values

    @api.model
    def resolve_citation(self, citation):
        """Resolve `2018:218 2 kap. 1 §` to a provision set.

        Returns an empty recordset when the citation names a provision this
        module has not loaded. Raises on a citation that is not a citation —
        a malformed reference cannot be told apart from a missing one.
        """
        match = CITATION_RE.match(citation or "")
        if not match:
            raise ValidationError(
                _(
                    "'%(citation)s' is not a provision citation. The form is "
                    "'2018:218 2 kap. 1 §'.",
                    citation=citation,
                )
            )
        return self.search(
            [
                ("source_id.sfs", "=", match.group("sfs")),
                ("chapter", "=", int(match.group("chapter"))),
                ("section", "=", int(match.group("section"))),
                ("section_suffix", "=", match.group("suffix") or False),
            ],
            order="valid_from",
        )
