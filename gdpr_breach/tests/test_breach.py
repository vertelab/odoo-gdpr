# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""The 72-hour clock, the register, and the notification record."""

from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import common, tagged


@tagged("post_install", "-at_install")
class TestGdprBreach(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Breach = cls.env["gdpr.breach"]
        cls.Notification = cls.env["gdpr.breach.notification"]

    def _breach(self, **values):
        base = {"name": "Lost laptop", "awareness_date": fields.Datetime.now()}
        base.update(values)
        return self.Breach.create(base)

    # ── The clock ─────────────────────────────────────────────────

    def test_deadline_is_seventy_two_hours(self):
        aware = fields.Datetime.now()
        breach = self._breach(awareness_date=aware)
        self.assertEqual(breach.deadline, aware + timedelta(hours=72))

    def test_awareness_can_be_set_backwards_without_touching_create_date(self):
        """The clock starts at awareness, not at registration."""
        aware = fields.Datetime.now() - timedelta(days=5)
        breach = self._breach(awareness_date=aware)
        self.assertEqual(breach.awareness_date, aware)
        self.assertGreater(breach.create_date, aware)
        self.assertLess(breach.deadline, fields.Datetime.now())

    def test_overdue_when_the_deadline_has_passed(self):
        breach = self._breach(
            awareness_date=fields.Datetime.now() - timedelta(days=5),
            notification_state="pending",
        )
        self.assertTrue(breach.is_overdue)
        self.assertLess(breach.hours_remaining, 0)

    def test_overdue_is_searchable(self):
        """A clock you cannot filter on is not a clock."""
        overdue = self._breach(
            awareness_date=fields.Datetime.now() - timedelta(days=5),
            notification_state="pending")
        fresh = self._breach(awareness_date=fields.Datetime.now())
        found = self.Breach.search([("is_overdue", "=", True)])
        self.assertIn(overdue, found)
        self.assertNotIn(fresh, found)

        not_overdue = self.Breach.search([("is_overdue", "=", False)])
        self.assertIn(fresh, not_overdue)
        self.assertNotIn(overdue, not_overdue)

    def test_reported_breach_is_not_overdue(self):
        breach = self._breach(
            awareness_date=fields.Datetime.now() - timedelta(days=5),
            notification_state="reported",
        )
        self.assertFalse(breach.is_overdue)

    def test_deadline_recomputes_when_awareness_is_corrected(self):
        breach = self._breach(awareness_date=fields.Datetime.now() - timedelta(days=3))
        first = breach.deadline
        breach.awareness_date = fields.Datetime.now()
        self.assertNotEqual(breach.deadline, first)

    # ── Not notifiable is a real answer ───────────────────────────

    def test_not_notifiable_requires_a_reason(self):
        with self.assertRaises(ValidationError):
            self._breach(notification_state="not_required")

    def test_not_notifiable_with_a_reason_is_accepted(self):
        breach = self._breach(
            notification_state="not_required",
            no_notification_reason="Encrypted laptop, key not compromised; "
                                   "no risk to rights and freedoms (Art. 33.1).",
        )
        self.assertEqual(breach.notification_state, "not_required")
        self.assertFalse(breach.is_overdue)

    def test_occurred_after_awareness_is_refused(self):
        now = fields.Datetime.now()
        with self.assertRaises(ValidationError):
            self._breach(awareness_date=now, occurred_date=now + timedelta(days=1))

    # ── Notifications ─────────────────────────────────────────────

    def test_two_notifications_are_two_records(self):
        breach = self._breach()
        authority = self.Notification.create({
            "breach_id": breach.id, "kind": "authority",
            "sent_on": fields.Datetime.now(), "reference": "IMY-2026-001",
        })
        subjects = self.Notification.create({
            "breach_id": breach.id, "kind": "subject",
            "sent_on": fields.Datetime.now(), "recipient_count": 412,
        })
        self.assertEqual(len(breach.notification_ids), 2)
        self.assertNotEqual(authority.kind, subjects.kind)

    def test_supplement_does_not_change_the_original(self):
        """Art. 33.4: information may be provided in phases."""
        breach = self._breach()
        original = self.Notification.create({
            "breach_id": breach.id, "kind": "authority",
            "sent_on": fields.Datetime.now(),
        })
        sent_on = original.sent_on
        self.Notification.create({
            "breach_id": breach.id, "kind": "supplement",
            "sent_on": fields.Datetime.now(),
        })
        original.invalidate_recordset()
        self.assertEqual(original.sent_on, sent_on)
        self.assertEqual(original.kind, "authority")

    def test_duplicate_notification_is_refused(self):
        breach = self._breach()
        sent = fields.Datetime.now()
        self.Notification.create({
            "breach_id": breach.id, "kind": "authority", "sent_on": sent})
        from psycopg2 import IntegrityError
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            self.Notification.create({
                "breach_id": breach.id, "kind": "authority", "sent_on": sent})

    # ── The late decision belongs to the clock ────────────────────

    def test_marking_reported_after_the_deadline_records_it_as_late(self):
        breach = self._breach(
            awareness_date=fields.Datetime.now() - timedelta(days=5))
        breach.action_mark_reported()
        self.assertEqual(breach.notification_state, "reported_late")

    def test_marking_reported_in_time_records_it_as_on_time(self):
        breach = self._breach(awareness_date=fields.Datetime.now())
        breach.action_mark_reported()
        self.assertEqual(breach.notification_state, "reported")

    # ── The register ──────────────────────────────────────────────

    def test_not_notifiable_breach_still_appears_in_the_register(self):
        """Art. 33.5: ALL breaches, including the ones not notified."""
        self._breach(
            notification_state="not_required",
            no_notification_reason="No risk.",
        )
        self.assertEqual(self.Breach.search_count([]), 1)

    def test_sequence_is_assigned(self):
        first = self._breach()
        second = self._breach(name="Second")
        self.assertNotEqual(first.ref, "New")
        self.assertNotEqual(first.ref, second.ref)

    # ── The optional link ─────────────────────────────────────────

    def test_deviation_link_is_a_soft_reference(self):
        """An Integer, not a Many2one: no foreign key, no _unknown, no warning."""
        field = self.Breach._fields["nonconformity_id"]
        self.assertEqual(field.type, "integer")
        self.assertFalse(getattr(field, "comodel_name", None))

    def test_deviation_name_is_empty_without_the_management_system(self):
        breach = self._breach()
        self.assertFalse(breach.nonconformity_name)
        self.assertFalse(breach.action_open_nonconformity())

    # ── The cron warns, never decides ─────────────────────────────

    def test_cron_schedules_an_activity_and_does_not_notify(self):
        breach = self._breach(
            awareness_date=fields.Datetime.now() - timedelta(hours=65))
        self.Breach._cron_warn_upcoming_deadlines()
        self.assertEqual(breach.notification_state, "pending")
        self.assertTrue(
            self.env["mail.activity"].search([
                ("res_model", "=", "gdpr.breach"), ("res_id", "=", breach.id)]))
