# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
# The bridge between odoo-gdpr and odoo-management-system.
#
# WHY A SEPARATE MODULE: odoo-gdpr and odoo-management-system are two isolated
# halves by design — no manifest in either depends on the other. But three
# connections are needed, and all three are RELATIONS, not lookups:
#
#   breach        <-> mgmtsystem.nonconformity
#   processor     <-> mgmtsystem.action
#   application   <-> mgmtsystem.action
#
# A relation needs a comodel, and a comodel needs a depends. So the depends
# lives here, in the one module that is allowed to know both sides.
#
# ⚠ UNINSTALLING THIS MODULE DESTROYS LINK DATA. Odoo uninstalls a module when
# either side of its depends disappears, and drops its columns. The named
# fields that are lost: gdpr.breach.nonconformity_id, gdpr.processor.action_ids,
# gdpr.application.action_ids, mgmtsystem.nonconformity.gdpr_breach_ids.
# The breach, processor and application RECORDS survive — only the links go.
#
# ⚠ auto_install IS FALSE ON PURPOSE. OCA's convention is that a glue module
# auto-installs when both halves are present. Here that would mean installing
# the management system's models into every GDPR database that happens to have
# them — and, worse, silently creating links nobody asked for. A bridge between
# two compliance registers is a decision, not a default.
#
# THE BRIDGE OWNS NO DOMAIN LOGIC. It adds fields, inverses and tabs. Every
# rule about what a breach is, or what a processor must agree to, lives in the
# domain modules.

{
    "name": "GDPR — Management System Bridge",
    "version": "18.0.1.0.0",
    "summary": "Links between the GDPR registers and the management system",
    "category": "Administration/Legal",
    "author": "Vertel Sverige AB",
    "website": "https://vertel.se/apps/odoo-gdpr/gdpr_mgmtsystem",
    "license": "AGPL-3",
    "description": """
GDPR — Management System Bridge
===============================

Three edges, and nothing else:

- a personal data breach and the deviation it is a case of
- a processor engagement and the corrective actions its gaps produced
- an applicable article that is not implemented, and the action that closes it

WHY IT IS A SEPARATE MODULE

odoo-gdpr and odoo-management-system do not depend on each other, by design. A
relation needs a comodel, and a comodel needs a depends. This module is the one
place allowed to know both sides.

DATA LOSS ON UNINSTALL

Odoo uninstalls this module when either side of its depends disappears, and
drops its columns. Lost: `gdpr.breach.nonconformity_id`,
`gdpr.processor.action_ids`, `gdpr.application.action_ids`,
`mgmtsystem.nonconformity.gdpr_breach_ids`. The breach, processor and
application records themselves survive — only the links go.

NOT AUTO-INSTALLED

OCA's convention is that a glue module auto-installs when both halves are
present. Here that would create links nobody asked for. A bridge between two
compliance registers is a decision.

NO DOMAIN LOGIC

The bridge adds fields, inverses and tabs. What a breach is, and what a
processor must agree to, lives in the domain modules.
""",
    "depends": [
        "gdpr_breach",
        "gdpr_processor",
        "gdpr_applicability",
        "mgmtsystem",
        "mgmtsystem_nonconformity",
        "mgmtsystem_action",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/gdpr_mgmtsystem_system.xml",
        "views/gdpr_mgmtsystem_views.xml",
    ],
    "application": False,
    "installable": True,
    "auto_install": False,
}
