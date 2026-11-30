# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
{
    "name": "GDPR Applicability — Inventory bridge",
    "version": "18.0.1.0.0",
    "summary": "Open the applicability matrix from a processing activity",
    "category": "Hidden",
    "author": "Vertel Sverige AB",
    "website": "https://vertel.se/apps/odoo-gdpr/gdpr_applicability_inventory",
    "license": "AGPL-3",
    "description": """
GDPR Applicability — Inventory bridge
=====================================

WHY A SEPARATE MODULE: `gdpr_applicability` must install without
`gdpr_inventory` — the matrix is an organisational artefact and a customer who
only wants it should not have to install a processing register. But the button
that opens the matrix from a processing activity inherits from a
`gdpr_inventory` view, so it cannot live in the matrix module without making
that module depend on the register.

This is the same split gdpr_law/gdpr_law_ai and document_law/document_law_ai
settled: the domain module owns the data, the bridge owns the connection.

WHAT IT ADDS: a button on the inventory form that opens the assessed row for
the article the processing activity rests on. No foreign key — the matrix is
per organisation, the inventory is per processing activity (design D3). The
button is a lookup, not a relation.
""",
    "depends": [
        "gdpr_applicability",
        "gdpr_inventory",
    ],
    "data": [
        "views/gdpr_inventory_views.xml",
    ],
    "installable": True,
    "auto_install": True,
}
