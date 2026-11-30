# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Move the members of the removed manager group to officer.

WHY THIS GROUP GOES: measured against ir.model.access.csv, `group_gdpr_officer`
and `group_gdpr_manager` grant IDENTICAL permissions on every model where both
appear — including gdpr.log. Zero models differ, and zero models are reachable
by manager alone. A level that grants nothing is not a level; it makes an
auditor ask "who may delete?" and get the answer "both, either".

WHY PRE-MIGRATE AND NOT POST: the group's xmlid disappears from the data files
in the same release. If the group still exists when the module loads, the
upgrade leaves an orphan with members in it. Moving them first means the delete
is a delete, not a rename.

WHY SQL AND NOT THE ORM: in pre-migrate the new field definitions are not
loaded, and `res.groups` is a base model whose xmlid lookup goes through
ir_model_data — which is exactly the row this migration removes.

WHY IDEMPOTENT: the migration may run against a database where the group was
already removed by a previous attempt. It checks for the group first and does
nothing if it is gone.
"""

import logging

_logger = logging.getLogger(__name__)

MODULE = "gdpr_inventory"


def _group_id(cr, name):
    cr.execute(
        """
        SELECT res_id FROM ir_model_data
         WHERE module = %s AND name = %s AND model = 'res.groups'
        """,
        (MODULE, name),
    )
    row = cr.fetchone()
    return row[0] if row else None


def migrate(cr, version):
    if not version:
        # Fresh install: the group is never created.
        return

    manager_id = _group_id(cr, "group_gdpr_manager")
    officer_id = _group_id(cr, "group_gdpr_officer")

    if manager_id is None:
        _logger.info(
            "gdpr_inventory: group_gdpr_manager is already gone; nothing to move"
        )
        return
    if officer_id is None:
        _logger.warning(
            "gdpr_inventory: group_gdpr_officer not found; cannot move the "
            "members of group_gdpr_manager. The group is left in place."
        )
        return

    # Move members. ON CONFLICT DO NOTHING: a user may already be an officer.
    cr.execute(
        """
        INSERT INTO res_groups_users_rel (gid, uid)
        SELECT %s, uid FROM res_groups_users_rel WHERE gid = %s
        ON CONFLICT DO NOTHING
        """,
        (officer_id, manager_id),
    )
    moved = cr.rowcount

    # The implication rows: group_gdpr_manager implied group_gdpr_officer.
    # Both directions are removed so no dangling reference survives.
    cr.execute(
        "DELETE FROM res_groups_implied_rel WHERE gid = %s OR hid = %s",
        (manager_id, manager_id),
    )
    cr.execute("DELETE FROM res_groups_users_rel WHERE gid = %s", (manager_id,))
    cr.execute("DELETE FROM res_groups WHERE id = %s", (manager_id,))
    cr.execute(
        "DELETE FROM ir_model_data WHERE module = %s AND name = %s",
        (MODULE, "group_gdpr_manager"),
    )

    _logger.info(
        "gdpr_inventory: moved %s member(s) from group_gdpr_manager to "
        "group_gdpr_officer and removed the group",
        moved,
    )
    # Commit here: pre-migrate runs inside the module upgrade transaction, and
    # a failure later in the load (a view referencing the removed xmlid, say)
    # would roll the group back into existence. The removal is the point of the
    # script; it must survive a later error.
    cr.commit()
