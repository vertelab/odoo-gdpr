# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
{
    "name": "GDPR Law — AI bridge",
    "version": "18.0.1.0.0",
    "summary": "OKF bridge and law-reading tools for the GDPR corpus",
    "category": "Hidden",
    "author": "Vertel Sverige AB",
    "website": "https://vertel.se/apps/odoo-gdpr/gdpr_law_ai",
    "license": "AGPL-3",
    "description": """
GDPR Law — AI bridge
====================

WHY A SEPARATE MODULE: `gdpr_law` is the corpus — 99 articles, 173 recitals,
provenance and checksum. It must be installable on any Odoo 18 without the AI
stack, because a compliance register is useful without an agent and because
`ai_agent_core` drags in `web_pwa_push` and a provider configuration that a
plain installation does not have.

The same split `document_law` / `document_law_ai` settled: the domain module
owns the data, the bridge owns the index and the tools.

WHAT IT ADDS
- `ai.okf.mixin` on `gdpr.law.article` — a provision found by what it says,
  not only by its number
- `ai.artifact.type` with `bridge_module = gdpr_law_ai`
- three `ai.tool` records: `gdpr_law_search`, `gdpr_law_get`,
  `gdpr_law_interpret`
- an `ai.skill` with the no-legal-advice boundary
- the agent, attached additively to Allmän assistent

Nothing is written to `ai_agent_core`.
""",
    "depends": [
        "gdpr_law",
        "ai_agent_core",
    ],
    "data": [
        "data/okf_artifact_types.xml",
        "data/gdpr_law_tools.xml",
        "data/gdpr_law_skills.xml",
        "data/gdpr_law_agent.xml",
    ],
    "installable": True,
    "auto_install": False,
    "application": False,
}
