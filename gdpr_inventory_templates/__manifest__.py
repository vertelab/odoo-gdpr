# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
# Business type templates for the GDPR inventory.

# WHY A SEPARATE MODULE: `gdpr_inventory` requires purpose, legal basis,
# category, retention and restriction method on every inventory. In a fresh
# installation every one of those registers is empty, so the first meeting with
# the module is a blank form that nobody knows how to fill correctly. An
# inventory that is filled in wrongly is worse than none: it looks complete in
# the Article 30 register and in the retention run, but the row that mattered is
# missing.

# `law_packages` in odoo-management-system already answers a neighbouring
# question — WHICH LAWS apply to a business type. It does not answer WHICH
# PROCESSING ACTIVITIES take place, and only the second question produces an
# inventory. This module is the second question.
# 

{
    "name": "GDPR Inventory Templates",
    "version": "18.0.1.1.0",
    "summary": "Business type templates that seed a processor's inventory",
    "category": "Administration/Legal",
    "author": "Vertel Sverige AB",
    "website": "https://vertel.se/apps/odoo-gdpr/gdpr_inventory_templates",
    "license": "AGPL-3",
    "description": """
GDPR Inventory Templates
========================

Start points, not finished Article 30 records.

Each template describes the processing activities a business type typically
performs — purpose, legal basis, categories of data subjects and personal data,
recipient categories, retention period and restriction method — so that an
officer can create a complete inventory in minutes instead of starting from an
empty form.

DELIVERED BUSINESS TYPES

- IT operations
- Consulting firm
- Restaurant
- Construction
- Workshop (consumer vehicle repair)
- Accounting firm
- Insurance broker / investment advice
- Law firm

Templates are applied through a wizard that requires the officer to confirm
that the purposes and retention periods have been reviewed. Created inventories
start in state `draft`, and record which template and template line produced
them.

THIRD-COUNTRY TRANSFERS

Every template row can state which Chapter V mechanism makes its transfer
lawful (adequacy, SCC, BCR, derogation, or none), whether a transfer impact
assessment is required, and which supplementary measures make it acceptable.
The two special regimes get their own rows rather than their own models:

- United States: the Data Privacy Framework as an adequacy decision, valid but
  under appeal — a recipient who is not certified has no adequacy at all.
- China: no adequacy; one of the three PIPL mechanisms is required, and
  splitting transfers to stay below a threshold is prohibited.

The templates carry the QUESTION and the structure of the answer, never a list
of named suppliers. A hard-coded supplier list is wrong within a year.

GOOD FAITH WARNING: a template is a reviewed start point. The review checkbox
in the wizard is mandatory for a reason.
""",
    "depends": [
        "gdpr_inventory",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/gdpr_base_registers.xml",
        "data/template_it_operations.xml",
        "data/template_consulting.xml",
        "data/template_restaurant.xml",
        "data/template_construction.xml",
        "data/template_workshop.xml",
        "data/template_accounting.xml",
        "data/template_insurance.xml",
        "data/template_law_firm.xml",
        "views/gdpr_inventory_template_views.xml",
        "views/gdpr_inventory_template_wizard_views.xml",
        "views/gdpr_inventory_views.xml",
        "views/gdpr_inventory_search.xml",
        "views/gdpr_menus.xml",
    ],
    "application": False,
    "installable": True,
    "auto_install": False,
}
