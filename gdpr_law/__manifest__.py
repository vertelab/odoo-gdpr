# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
{
    "name": "GDPR Law",
    "version": "18.0.1.0.0",
    "summary": "Regulation (EU) 2016/679 as structured, citable data",
    "category": "Administration/Legal",
    "author": "Vertel Sverige AB",
    "website": "https://vertel.se/apps/odoo-gdpr/gdpr_law",
    "license": "AGPL-3",
    "description": """
GDPR Law
========

Regulation (EU) 2016/679 as data: articles with their paragraphs and points,
recitals, headings and hierarchy. Extracted from the authentic EUT publication
bundled with `gdpr_inventory` (L 119/1, 4.5.2016, Swedish).

WHY: `gdpr_inventory` claims to manage compliance but contains no law. Its
`gdpr.lawsection` is six hard-coded rows pointing at privacy-regulation.eu.
A processing activity must be explainable by the provision it relies on, and
the provision must be citable and verifiable.

A provision is addressed as `6.1(f)` — article, paragraph, point — so an
inventory can point at the exact sentence that makes its processing lawful.

The corpus is STATIC. It is not fetched on a schedule; it is verified against
the SHA-256 of the source file. EUR-Lex answers 202 behind an AWS WAF
challenge and cannot be scripted, which is why the bundled PDF is the source
of record rather than a live endpoint.
""",
    "depends": [
        "mail",
        "document_page",
        "ai_agent_core",
    ],
    "data": [
        "security/gdpr_law_security.xml",
        "security/ir.model.access.csv",
        "data/gdpr_law_source.xml",
        "data/gdpr_law_articles.xml",
        "data/gdpr_law_recitals.xml",
        "data/okf_artifact_types.xml",
        "data/gdpr_law_skills.xml",
        "data/gdpr_law_tools.xml",
        "data/gdpr_law_agent.xml",
        "views/gdpr_law_article_views.xml",
        "views/gdpr_law_recital_views.xml",
        "views/gdpr_law_source_views.xml",
        "views/gdpr_law_menus.xml",
    ],
    "demo": [],
    "application": False,
    "installable": True,
    "auto_install": False,
}
