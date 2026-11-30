# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""The groups must form the hierarchy they appear to.

The defect this guards against was measured, not guessed: `group_gdpr_officer`
and `group_gdpr_manager` granted identical permissions on 17 of 18 models, and
the eighteenth was configuration an officer needs. A level that grants nothing
is not a level.

The test ENUMERATES the groups instead of listing them. A hard-coded list
forgets the next group the way the modules forgot the seventh.
"""

from odoo.exceptions import AccessError
from odoo.tests import common, tagged


@tagged("post_install", "-at_install")
class TestGroupModel(common.TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Group = cls.env["res.groups"]

    def _gdpr_groups(self):
        """Every group of the suite, in either GDPR category."""
        categories = self.env["ir.module.category"].search(
            [("name", "ilike", "GDPR")]
        )
        return self.Group.search([("category_id", "in", categories.ids)])

    # ── 7.1 no two groups in a chain grant the same ──────────────────
    def test_no_group_duplicates_its_implied_group(self):
        """A group must grant something on at least one model.

        THE MEASURE: for each GDPR group, find every model where it has a
        permission its implied groups lack. If the set is empty, the group adds
        nothing and is a level without meaning.

        NOT the measure: "is the child stronger on every model". A group like
        `Breach Register: User` grants access to two models the officer has no
        rule for at all — that is a real addition, and comparing model by model
        across the whole registry would call it empty.
        """
        Access = self.env["ir.model.access"]
        empty = []
        for group in self._gdpr_groups():
            implied = group.implied_ids
            if not implied:
                continue
            own = Access.search([("group_id", "=", group.id)])
            if not own:
                # No rules of its own: legitimate only as a view-level grant.
                continue

            adds_something = False
            for rule in own:
                perms = {
                    "read": rule.perm_read,
                    "write": rule.perm_write,
                    "create": rule.perm_create,
                    "unlink": rule.perm_unlink,
                }
                # The best the implied groups can do on THIS model.
                best = {"read": False, "write": False, "create": False, "unlink": False}
                for parent_rule in Access.search(
                    [
                        ("group_id", "in", implied.ids),
                        ("model_id", "=", rule.model_id.id),
                    ]
                ):
                    best["read"] |= parent_rule.perm_read
                    best["write"] |= parent_rule.perm_write
                    best["create"] |= parent_rule.perm_create
                    best["unlink"] |= parent_rule.perm_unlink

                if any(perms[key] and not best[key] for key in perms):
                    adds_something = True
                    break

            if not adds_something:
                empty.append(group.name)

        self.assertFalse(
            empty,
            "these groups grant nothing beyond what they imply: %s"
            % ", ".join(empty),
        )

    # ── 7.2 every group is named somewhere ───────────────────────────
    def test_every_group_is_used(self):
        """A group nobody references is a label, not a permission."""
        Access = self.env["ir.model.access"]
        unused = []
        for group in self._gdpr_groups():
            if Access.search_count([("group_id", "=", group.id)]):
                continue
            # It may still be granted by a view or a menu; those are xmlids in
            # ir.ui.view.arch_db, so a text search is the honest check.
            used = self.env["ir.ui.view"].search_count(
                [("arch_db", "ilike", group.name)]
            )
            if not used:
                unused.append(group.name)
        self.assertFalse(
            unused,
            "these groups are not referenced by any access rule or view: %s"
            % ", ".join(unused),
        )

    # ── 7.4 a member of the removed group kept their access ──────────
    def test_the_removed_group_is_gone(self):
        self.assertFalse(
            self.env.ref(
                "gdpr_inventory.group_gdpr_manager", raise_if_not_found=False
            ),
            "group_gdpr_manager still exists — the migration did not run",
        )

    def test_officer_holds_what_manager_held(self):
        """The one model where manager had more: gdpr.inventory.state."""
        officer = self.env.ref("gdpr_inventory.group_gdpr_officer")
        rule = self.env["ir.model.access"].search(
            [
                ("group_id", "=", officer.id),
                ("model_id.model", "=", "gdpr.inventory.state"),
            ],
            limit=1,
        )
        self.assertTrue(rule, "officer has no rule for gdpr.inventory.state")
        self.assertTrue(rule.perm_write, "officer still cannot edit the stages")

    # ── 3.x the Swedish law group means something ────────────────────
    def test_swedish_law_manager_owns_the_sync_wizard(self):
        group = self.env.ref("gdpr_law_se.group_gdpr_law_se_manager")
        rule = self.env["ir.model.access"].search(
            [
                ("group_id", "=", group.id),
                ("model_id.model", "=", "gdpr.law.sync.wizard"),
            ],
            limit=1,
        )
        self.assertTrue(
            rule, "the Swedish law manager group has no rule of its own"
        )

    def test_swedish_law_manager_does_not_grant_the_eu_corpus(self):
        group = self.env.ref("gdpr_law_se.group_gdpr_law_se_manager")
        rule = self.env["ir.model.access"].search(
            [
                ("group_id", "=", group.id),
                ("model_id.model", "=", "gdpr.law.article"),
            ],
            limit=1,
        )
        self.assertFalse(
            rule,
            "the Swedish law group can modify the EU corpus — it should only "
            "sync the Swedish statute",
        )

    # ── 4.x applicability is internal assessment ─────────────────────
    def test_applicability_has_a_user_level(self):
        self.assertTrue(
            self.env.ref(
                "gdpr_applicability.group_gdpr_applicability_user",
                raise_if_not_found=False,
            )
        )

    def test_a_plain_user_cannot_read_the_matrix(self):
        """It used to be readable by base.group_user — every Odoo user."""
        matrix = self.env["gdpr.applicability"].search([], limit=1)
        if not matrix:
            matrix = self.env["gdpr.applicability"].create({"name": "Test"})
        user = (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "Plain",
                    "login": "plain_matrix_test",
                    "groups_id": [(6, 0, [self.env.ref("base.group_user").id])],
                }
            )
        )
        with self.assertRaises(AccessError):
            matrix.with_user(user).read(["name"])

    # ── 6.x one place in Settings ────────────────────────────────────
    def test_no_gdpr_group_lives_under_administration(self):
        admin_category = self.env.ref("base.module_category_administration")
        stragglers = self.Group.search(
            [
                ("category_id", "=", admin_category.id),
                ("name", "ilike", "GDPR%"),
            ]
        )
        self.assertFalse(
            stragglers,
            "these GDPR groups are still under Administration: %s"
            % ", ".join(stragglers.mapped("name")),
        )
