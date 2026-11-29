# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""The link from an EU legal basis to the Swedish provisions that qualify it.

WHY THE FIELD LIVES HERE and not in gdpr_inventory: `gdpr.law.provision` is
owned by this module, and gdpr_inventory does not depend on it. Declared in the
base module, Odoo degraded the comodel to the abstract `_unknown` model — the
field "existed", the relation table was created without a foreign key, and a
warning was logged on every installation that did not have this module.

A field that is half there is worse than a field that is absent: it looks
usable, it accepts writes, and the relation silently holds nothing.

The alternative — putting gdpr_law_se in gdpr_inventory's depends — was
rejected: it would force the Swedish statute collection on every GDPR customer,
including non-Swedish ones.
"""

from odoo import fields, models


class GdprLawsection(models.Model):
    _inherit = "gdpr.lawsection"

    national_law_ids = fields.Many2many(
        comodel_name="gdpr.law.provision",
        relation="gdpr_lawsection_provision_rel",
        column1="lawsection_id",
        column2="provision_id",
        string="Swedish provisions",
        help="Provisions of SFS 2018:218 that qualify this basis. Several of "
             "the EU grounds are restricted by the national act.",
    )
