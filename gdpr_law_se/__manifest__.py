# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
{
    "name": "GDPR Law Sweden",
    "version": "18.0.1.0.0",
    "summary": "SFS 2018:218 as citable provisions with validity periods",
    "category": "Administration/Legal",
    "author": "Vertel Sverige AB",
    "website": "https://vertel.se/apps/odoo-gdpr/gdpr_law_se",
    "license": "AGPL-3",
    "description": """
GDPR Law Sweden
===============

The Swedish supplementary act — lag (2018:218) med kompletterande bestämmelser
till EU:s dataskyddsförordning — as citable provisions:
`2018:218 2 kap. 1 §`.

WHY: the regulation is not applied in a vacuum. Article 6.1 c only becomes
usable when a member state has said what a legal obligation is, and that is
what 2 kap. 1 § does. An inventory that cites the regulation but not the
national provision is explaining half its basis.

WHY validity periods per provision: the act contains provisions that cease to
apply and provisions that enter into force on a future date, both carrying the
same number (`1 kap. 3 §`). A processing activity from 2026 must be explained
with the law in force in 2026, not with the version that starts in 2027.

The act is FETCHED from the Riksdagen open data API, addressed by document id
(`sfs-2018-218`). Free-text search does not find this act reliably — it
returns six hits and none of them is the act. A sync never writes silently:
it reports what was added, changed and removed and waits for confirmation.
""",
    "depends": [
        "gdpr_law",
    ],
    "external_dependencies": {
        "python": ["requests", "xmltodict"],
    },
    "data": [
        "security/ir.model.access.csv",
        "security/gdpr_law_se_security.xml",
        "data/gdpr_law_source.xml",
        "views/gdpr_law_provision_views.xml",
        "views/gdpr_law_source_views.xml",
        "views/gdpr_law_sync_wizard_views.xml",
        "views/gdpr_law_menus.xml",
    ],
    "demo": [],
    "application": False,
    "installable": True,
    "auto_install": False,
}
