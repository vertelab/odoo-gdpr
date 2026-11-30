# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
{
    "name": "GDPR Admin Groups",
    "version": "18.0.1.0.0",
    "summary": "A system administrator inherits every GDPR manager group",
    "category": "Hidden",
    "author": "Vertel Sverige AB",
    "website": "https://vertel.se/apps/odoo-gdpr/gdpr_admin_groups",
    "license": "AGPL-3",
    "description": """
GDPR Admin Groups
=================

WHY A MODULE OF ITS OWN: the group rule has to be written after every GDPR
module is loaded, because it references their groups by xmlid. Written in
gdpr_inventory it fails, since gdpr_inventory loads before gdpr_law_se and the
external id does not exist yet. This module depends on all seven and therefore
loads last.

WHAT IT DOES: adds the seven GDPR manager groups to the implied groups of
base.group_system.

WHY THAT DIRECTION: Odoo's help text for `implied_ids` is "Users of this group
automatically inherit those groups". Putting base.group_system in a GDPR
group's implied_ids would mean "a GDPR manager also gets Settings", which
grants the administrator nothing. The arrow has to point from the
administrator's group to the GDPR groups.

WHY implied_ids AND NOT users: a users entry only adds the administrator at
installation. Someone granted base.group_system afterwards would get nothing,
and that is the case this exists for.
""",
    "depends": [
        "gdpr_inventory",
        "gdpr_law",
        "gdpr_law_se",
        "gdpr_applicability",
        "gdpr_breach",
        "gdpr_processor",
        "gdpr_freetext",
    ],
    "data": [
        "security/gdpr_admin_groups_data.xml",
    ],
    "installable": True,
    "auto_install": True,
}
