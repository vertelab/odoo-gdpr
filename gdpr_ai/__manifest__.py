# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
{
    "name": "GDPR AI Review",
    "version": "18.0.1.0.0",
    "summary": "Review the AI configuration from a GDPR perspective",
    "category": "Administration/Legal",
    "author": "Vertel Sverige AB",
    "website": "https://vertel.se/apps/odoo-gdpr/gdpr_ai",
    "license": "AGPL-3",
    "description": """
GDPR AI Review
==============

WHY: choosing an LLM and a coworker IS a processing activity. Which provider
sees what? Is there a processor agreement? Do personal data leave the EEA?
Nothing in the suite answers that today, and the answer is not in the GDPR
register either — the register describes the business processes, not the AI
stack that now reads them.

WHAT IT DOES: reads `ai.provider`, `ai.model`, `ai.coworker` and `ai.agent` and
produces a REVIEW. It writes nothing to them. A module that silently
reconfigured the AI stack to make itself pass would be worse than no module.

The review flags:
- a provider with a base_url outside the EEA and no processor agreement
- a coworker whose models can read personal-data models
- an agent whose tools reach personal data
- the combination that matters: agent + tool + personal-data model

The inventory itself is OKF-indexed — the processing activity is knowledge,
the people in it are not. `gdpr.object` content is never indexed.
""",
    "depends": [
        "gdpr_inventory",
        "ai_agent_core",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/gdpr_ai_review_views.xml",
        "views/gdpr_ai_menus.xml",
    ],
    "installable": True,
    "auto_install": False,
    "application": False,
}
