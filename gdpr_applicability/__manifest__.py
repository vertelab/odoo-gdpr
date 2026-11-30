# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
{
    "name": "GDPR Applicability Matrix",
    "version": "18.0.1.0.0",
    "summary": "Which articles apply to us, why, and how we prove it",
    "category": "Administration/Legal",
    "author": "Vertel Sverige AB",
    "website": "https://vertel.se/apps/odoo-gdpr/gdpr_applicability",
    "license": "AGPL-3",
    "description": """
GDPR Applicability Matrix
=========================

Art. 5.2 and 24 require the controller to be able to DEMONSTRATE compliance.
In practice that is the same artefact as a Statement of Applicability: which
requirements apply to us, which do not, why, and how each is evidenced.

WHY NOT EXTEND mgmtsystem_soa
-----------------------------
Three measured reasons, not preferences:

1. `standard` is a hard Selection copied in FOUR modules (mgmtsystem_clause,
   gap, policy, soa). Adding GDPR means changing all four at once — otherwise
   the SoA can select GDPR while the gap analysis cannot.
2. `mgmtsystem_soa` has NO MENU. Grep for `menuitem` in its views returns zero.
   The module is installed but unreachable; the pattern has never been used in
   production.
3. GDPR articles are not ISO clauses: no parent_id hierarchy, no clause_number
   ordering. Putting them in mgmtsystem_clause would make the same mistake.

WHAT IS COPIED: the shape. `applicable` + `justification` + `evidence`, with
justification visible only when the article does not apply and evidence only
when it is implemented.

WHAT IS NOT COPIED: the table, the `standard` Selection, `clause_id`.

PER ORGANISATION, NOT PER PROCESSING ACTIVITY
---------------------------------------------
"Is Art. 35 relevant to us?" is an organisational question. "How is this
processing affected?" is a DPIA question — a different capability. The matrix
carries company_id and no inventory_id.

An empty row is not "applies". `applicable` is left unset when the matrix is
seeded, and a matrix with unset rows reports itself as incomplete rather than
as fully applicable.
""",
    "depends": [
        "mail",
        "gdpr_law",
    ],
    "data": [
        "security/gdpr_applicability_security.xml",
        "security/ir.model.access.csv",
        "data/gdpr_applicability_data.xml",
        "views/gdpr_applicability_views.xml",
        "views/gdpr_application_views.xml",
        "views/gdpr_applicability_menus.xml",
        "report/gdpr_applicability_report.xml",
    ],

    "installable": True,
    "auto_install": False,
    "application": False,
}
