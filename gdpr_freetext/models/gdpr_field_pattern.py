# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""A recognition pattern for one kind of personal data.

WHY DATA AND NOT CODE: an organisation must be able to add its own customer
number without a release, and a pattern that lives in code cannot be switched
off without one either.

WHY `special_category` IS A FIELD AND NOT A COMMENT: the classification drives
how a field is treated downstream. A Swedish personal identity number is the
clearest case — 3 kap. 3 § SFS 2018:218 permits processing it when clearly
motivated, which is exactly why it must not sit in a free-text field nobody has
declared.
"""

import logging
import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

# Compiled patterns, keyed by (id, write_date). A scan runs the same pattern
# over hundreds of records; compiling it each time is the difference between a
# scan that finishes and one that does not. Module-level, not on the registry:
# `env.registry` is not a dict and must not be written to.
_COMPILED = {}

PATTERN_CODES = [
    ("ssn_se", "Swedish Personal Identity Number"),
    ("email", "E-mail Address"),
    ("phone_se", "Swedish Phone Number"),
    ("card", "Card Number"),
    ("ip", "IP Address"),
    ("custom", "Custom"),
]

CONFIDENCE = [
    ("high", "High"),
    ("medium", "Medium"),
    ("low", "Low"),
]


class GdprFieldPattern(models.Model):
    _name = "gdpr.field.pattern"
    _description = "Personal Data Pattern"
    _order = "special_category desc, code, name"

    name = fields.Char(required=True, translate=True)
    code = fields.Selection(PATTERN_CODES, required=True, default="custom")
    regex = fields.Char(
        required=True,
        help="A Python regular expression. Matched against the text content of "
             "the field — an Html field is flattened first, so markup cannot "
             "produce a hit.",
    )
    data_type_id = fields.Many2one(
        "gdpr.data_type", string="Data Type",
        help="Which category of personal data a hit corresponds to.",
    )
    special_category = fields.Boolean(
        string="Special Category (Art. 9)",
        help="A hit in this pattern means the field may hold data of a special "
             "category. The inventory's classification is warned about, never "
             "changed automatically.",
    )
    help_note = fields.Text(
        string="Why This Is Special",
        translate=True,
        help="Required when special_category is set: the legal reason, so the "
             "flag is an argument rather than an assertion.",
    )
    confidence = fields.Selection(
        CONFIDENCE, default="medium", required=True,
        help="How reliable a hit is. A low-confidence pattern still produces "
             "an assessment, but an officer should look before confirming it.",
    )
    active = fields.Boolean(default=True)

    @api.constrains("regex")
    def _check_regex_compiles(self):
        for pattern in self:
            try:
                re.compile(pattern.regex or "")
            except re.error as error:
                raise ValidationError(_(
                    "Pattern '%(name)s' does not compile: %(error)s",
                    name=pattern.name, error=error))

    @api.constrains("special_category", "help_note")
    def _check_special_reason(self):
        for pattern in self:
            if pattern.special_category and not (pattern.help_note or "").strip():
                raise ValidationError(_(
                    "Pattern '%s' is marked as a special category but states no "
                    "reason. A flag without an argument cannot be reviewed.",
                ) % pattern.name)

    # Which data type each seeded code corresponds to, by name. Resolved at
    # load time so this module does not have to depend on the module that
    # happens to ship the data types.
    _DATA_TYPE_BY_CODE = {
        "ssn_se": "Identifierare",
        "email": "Kontaktuppgifter",
        "phone_se": "Kontaktuppgifter",
        "card": "Ekonomiska uppgifter",
        "ip": "Trafikdata",
    }

    @api.model
    def _link_data_types(self):
        """Attach the matching gdpr.data_type to each seeded pattern.

        Called from data XML. Tolerates the data types being absent: a pattern
        without a data type still recognises something, it just does not say
        what category it belongs to.
        """
        DataType = self.env.get("gdpr.data_type")
        if DataType is None:
            return True
        for pattern in self.search([("data_type_id", "=", False)]):
            name = self._DATA_TYPE_BY_CODE.get(pattern.code)
            if not name:
                continue
            data_type = DataType.search([("name", "=", name)], limit=1)
            if data_type:
                pattern.data_type_id = data_type
        return True

    def _compiled(self):
        """Compile once per record, cached on the record's write_date.

        A scan runs the same pattern over hundreds of records; compiling it
        each time is the difference between a scan that finishes and one that
        does not.
        """
        self.ensure_one()
        key = (self.id, self.write_date)
        if key not in _COMPILED:
            if len(_COMPILED) > 500:
                _COMPILED.clear()
            _COMPILED[key] = re.compile(self.regex or "")
        return _COMPILED[key]

    def _find_hits(self, text):
        """How many matches this pattern finds in the text."""
        self.ensure_one()
        if not text:
            return 0
        return len(self._compiled().findall(text))
