# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""A system administrator must be able to administer the suite.

Measured before this change, in gdpr_test: six of the seven GDPR manager groups
had zero users. The administrator was a member of one of them only because he
had created an applicability matrix during testing, and `responsible_id` gave
him the group. That is a trace of a test, not a construction.

WHY THE TEST ENUMERATES INSTEAD OF LISTING: a hard-coded list forgets the eighth
group exactly the way the modules forgot the seventh. The test must catch the
next omission, not repeat it.

WHY THE TEST LOOKS IN TWO CATEGORIES: the six newer groups live in
base.module_category_administration, the original three in the GDPR category.
Scoping to one of them would silently skip half the suite — which is how the
bug survived seven modules.
"""

from odoo.tests import common, tagged


@tagged("post_install", "-at_install")
class TestGdprGroupAdministration(common.TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Group = cls.env["res.groups"]
        cls.system = cls.env.ref("base.group_system")

    def _gdpr_manager_groups(self):
        """Every manager group of the suite, wherever it is categorised.

        Two paths, because the suite is inconsistent about its category:
          - the GDPR category (gdpr_inventory's own groups)
          - the Administration category, for names starting with GDPR or
            ending in a register name (the six newer modules)
        """
        gdpr_category = self.env.ref(
            "gdpr_inventory.module_category_gdpr", raise_if_not_found=False
        )
        admin_category = self.env.ref(
            "base.module_category_administration", raise_if_not_found=False
        )

        domain = []
        if gdpr_category:
            domain = ["|", ("category_id", "=", gdpr_category.id)]
        domain += [
            "&",
            ("category_id", "=", admin_category.id if admin_category else 0),
            "|",
            ("name", "ilike", "GDPR%"),
            ("name", "ilike", "%Register: Manager"),
        ]
        if not gdpr_category:
            # Drop the leading '|' when the first branch is unavailable.
            domain = domain[1:]

        groups = self.Group.search(domain)
        return groups.filtered(
            lambda group: (group.name or "").endswith("Manager")
            or (group.name or "").endswith(": Manager")
        )

    def test_the_suite_has_manager_groups(self):
        """Guard against a broken search returning nothing and the test passing."""
        groups = self._gdpr_manager_groups()
        self.assertGreaterEqual(
            len(groups), 7, "found only %s manager groups" % len(groups)
        )

    def test_system_implies_every_manager_group(self):
        """The arrow points from base.group_system to the GDPR group.

        Odoo's help text for `implied_ids` is "Users of this group
        automatically inherit those groups". Putting base.group_system in a
        GDPR group's implied_ids would mean "a GDPR manager gets Settings" --
        which grants the administrator nothing. The direction is the whole
        point, and it was wrong in the first draft of this change.
        """
        missing = self._gdpr_manager_groups().filtered(
            lambda group: group not in self.system.implied_ids
        )
        self.assertFalse(
            missing,
            "base.group_system does not imply: %s"
            % ", ".join(missing.mapped("name")),
        )

    def test_no_gdpr_group_implies_system(self):
        """A GDPR group must not grant Settings.

        If it did, holding a GDPR manager group would be a path to
        administration, which is the opposite of what the groups are for.
        """
        leaked = self._gdpr_manager_groups().filtered(
            lambda group: self.system in group.implied_ids
        )
        self.assertFalse(
            leaked,
            "these GDPR groups grant base.group_system: %s"
            % ", ".join(leaked.mapped("name")),
        )

    def test_the_administrator_holds_every_manager_group(self):
        admin = self.env.ref("base.user_admin", raise_if_not_found=False)
        if not admin:
            admin = self.env["res.users"].search(
                [("groups_id", "in", self.system.id)], limit=1
            )
        if not admin:
            self.skipTest("no administrator in this database")

        # `group.users` holds DIRECT members only. The administrator reaches the
        # group through base.group_system, which is an implied group — so the
        # question is whether it is in the user's effective groups, not in the
        # group's direct user list.
        missing = self._gdpr_manager_groups().filtered(
            lambda group: group not in admin.groups_id
        )
        self.assertFalse(
            missing,
            "the administrator does not effectively hold: %s"
            % ", ".join(missing.mapped("name")),
        )

    def test_a_later_administrator_inherits_them_too(self):
        """implied_ids, not a seeded users list.

        A users entry only adds the administrator at installation. Someone
        granted base.group_system afterwards would get nothing.
        """
        user = (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "Later Administrator",
                    "login": "later_admin_group_test",
                    "groups_id": [(6, 0, [self.system.id])],
                }
            )
        )
        missing = self._gdpr_manager_groups().filtered(
            lambda group: group not in user.groups_id
        )
        self.assertFalse(
            missing,
            "a user granted base.group_system afterwards does not effectively "
            "hold: %s" % ", ".join(missing.mapped("name")),
        )

    def test_a_plain_user_is_unaffected(self):
        """The change must not add anyone who is not an administrator."""
        plain = (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "Plain User",
                    "login": "plain_user_group_test",
                    "groups_id": [(6, 0, [self.env.ref("base.group_user").id])],
                }
            )
        )
        held = self._gdpr_manager_groups().filtered(
            lambda group: group in plain.groups_id
        )
        self.assertFalse(
            held,
            "a user without base.group_system holds: %s"
            % ", ".join(held.mapped("name")),
        )
