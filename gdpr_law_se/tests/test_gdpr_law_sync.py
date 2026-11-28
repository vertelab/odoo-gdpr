# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Sync, change report and date lookup, tested without a network call.

`requests.get` is replaced with a reader of the two stored fixture documents,
so the tests exercise the same code path as a real fetch — including the
document id check — but never leave the machine.
"""

from pathlib import Path
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from ..models import gdpr_law_sync

DATA = Path(__file__).parent / "data"
TEXT = (DATA / "sfs-2018-218.text").read_bytes()
XML = (DATA / "sfs-2018-218.xml").read_bytes()


class FakeResponse:
    def __init__(self, content):
        self.content = content

    def raise_for_status(self):
        return None


def fake_get(url, timeout=None):
    if url.endswith(".text"):
        return FakeResponse(TEXT)
    if url.endswith(".xml"):
        return FakeResponse(XML)
    raise AssertionError("unexpected url %s" % url)


@tagged("post_install", "-at_install")
class TestGdprLawSync(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.source = cls.env.ref("gdpr_law_se.source_se_2018_218")
        cls.Provision = cls.env["gdpr.law.provision"]
        cls.source.provision_ids.unlink()

    def _fetch(self):
        with patch.object(gdpr_law_sync.requests, "get", fake_get):
            return gdpr_law_sync.fetch_act(self.source)

    def _sync(self):
        fetched = self._fetch()
        report = gdpr_law_sync.compare(self.source, fetched["provisions"])
        return gdpr_law_sync.apply_report(self.source, report), report

    def test_fetch_addresses_the_act_by_document_id(self):
        fetched = self._fetch()
        self.assertEqual(fetched["doc_id"], "sfs-2018-218")
        self.assertEqual(fetched["designation"], "2018:218")
        self.assertEqual(fetched["department"], "Justitiedepartementet L6")

    def test_fetch_stores_the_raw_documents(self):
        self._fetch()
        names = sorted(self.source.attachment_ids.mapped("name"))
        self.assertEqual(names, ["sfs-2018-218.text", "sfs-2018-218.xml"])
        self.assertTrue(self.source.checksum)
        self.assertTrue(self.source.fetched_at)

    def test_fetch_twice_reuses_the_attachments(self):
        self._fetch()
        self._fetch()
        self.assertEqual(len(self.source.attachment_ids), 2)

    def test_verify_compares_the_stored_document(self):
        self._fetch()
        self.source.action_verify()
        self.assertTrue(self.source.verified_at)

    def test_verify_reports_a_mismatch_without_touching_the_corpus(self):
        self._sync()
        before = self.source.provision_count
        self.source.checksum = "0" * 64
        with self.assertRaises(UserError):
            self.source.action_verify()
        self.assertEqual(self.source.provision_count, before)

    def test_sync_creates_every_provision(self):
        written, report = self._sync()
        self.assertEqual(written, len(report["added"]))
        self.assertEqual(self.source.provision_count, len(report["added"]))
        self.assertTrue(written)

    def test_sync_records_both_versions_of_one_provision(self):
        self._sync()
        versions = self.Provision.search(
            [
                ("source_id", "=", self.source.id),
                ("chapter", "=", 1),
                ("section", "=", 3),
            ],
            order="valid_from",
        )
        self.assertEqual(len(versions), 2)
        self.assertEqual(str(versions[0].valid_from), "2018-05-25")
        self.assertEqual(str(versions[0].valid_to), "2027-01-01")
        self.assertEqual(str(versions[1].valid_from), "2027-01-01")
        self.assertFalse(versions[1].valid_to)

    def test_unchanged_sync_reports_nothing_and_writes_nothing(self):
        """The second sync of an unchanged act must be a no-op."""
        self._sync()
        before = self.source.provision_ids
        written, report = self._sync()
        self.assertEqual(written, 0)
        self.assertEqual(report["added"], [])
        self.assertEqual(report["changed"], [])
        self.assertEqual(report["removed"], [])
        self.assertEqual(report["unchanged"], len(before))
        self.assertEqual(self.source.provision_ids, before)

    def test_changed_text_is_reported_before_it_is_written(self):
        self._sync()
        provision = self.Provision.get_provision(2, 1, "2026-01-01")
        provision.text = "Ändrad lydelse."
        fetched = self._fetch()
        report = gdpr_law_sync.compare(self.source, fetched["provisions"])
        self.assertEqual(len(report["changed"]), 1)
        self.assertEqual(report["changed"][0][0], provision)
        # Still the edited text: compare() writes nothing.
        self.assertEqual(provision.text, "Ändrad lydelse.")
        gdpr_law_sync.apply_report(self.source, report)
        self.assertIn("artikel 6.1 c", provision.text)

    def test_removed_provision_is_reported(self):
        self._sync()
        self.Provision.create(
            {
                "source_id": self.source.id,
                "chapter": 9,
                "section": 1,
                "text": "Finns inte i lagen.",
                "valid_from": "2018-05-25",
            }
        )
        fetched = self._fetch()
        report = gdpr_law_sync.compare(self.source, fetched["provisions"])
        self.assertEqual(len(report["removed"]), 1)
        self.assertEqual(report["removed"][0].chapter, 9)
        gdpr_law_sync.apply_report(self.source, report)
        self.assertFalse(
            self.Provision.search(
                [("source_id", "=", self.source.id), ("chapter", "=", 9)]
            )
        )

    def test_get_provision_returns_the_version_in_force_on_a_date(self):
        self._sync()
        before = self.Provision.get_provision(1, 3, "2026-11-28")
        after = self.Provision.get_provision(1, 3, "2027-01-02")
        self.assertEqual(str(before.valid_from), "2018-05-25")
        self.assertEqual(str(after.valid_from), "2027-01-01")
        self.assertIn("Lag (2021:1174)", before.text)
        self.assertIn("Lag (2026:1589)", after.text)

    def test_get_provision_on_the_changeover_date_returns_the_new_version(self):
        self._sync()
        provision = self.Provision.get_provision(1, 3, "2027-01-01")
        self.assertEqual(str(provision.valid_from), "2027-01-01")

    def test_get_provision_before_the_act_came_into_force_finds_nothing(self):
        self._sync()
        self.assertFalse(self.Provision.get_provision(1, 1, "2018-05-24"))

    def test_citation_formats_the_provision(self):
        self._sync()
        provision = self.Provision.get_provision(2, 1, "2026-01-01")
        self.assertEqual(provision.citation(), "2018:218 2 kap. 1 §")

    def test_resolve_citation_finds_the_provision(self):
        self._sync()
        resolved = self.Provision.resolve_citation("2018:218 2 kap. 1 §")
        self.assertEqual(len(resolved), 1)
        self.assertIn("rättslig förpliktelse", resolved.text)

    def test_resolve_citation_rejects_a_malformed_reference(self):
        with self.assertRaises(UserError):
            self.Provision.resolve_citation("2 kap. 1 §")

    def test_parse_without_a_fetch_is_an_error_not_an_empty_corpus(self):
        """An empty parse would look like 'the act has no provisions' and
        delete the corpus."""
        empty = self.env["gdpr.law.source"].create(
            {
                "name": "Not fetched",
                "kind": "se_statute",
                "sfs": "2018:218",
                "valid_from": "2018-05-25",
            }
        )
        with self.assertRaises(UserError):
            empty.parsed_provisions()


@tagged("post_install", "-at_install")
class TestGdprLawSyncWizard(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.source = cls.env.ref("gdpr_law_se.source_se_2018_218")
        cls.Wizard = cls.env["gdpr.law.sync.wizard"]

    def test_apply_without_a_fetch_is_refused(self):
        wizard = self.Wizard.create({"source_id": self.source.id})
        with self.assertRaises(UserError):
            wizard.action_apply()

    def test_fetch_reports_before_writing(self):
        wizard = self.Wizard.create({"source_id": self.source.id})
        before = self.env["gdpr.law.provision"].search_count(
            [("source_id", "=", self.source.id)]
        )
        with patch.object(gdpr_law_sync.requests, "get", fake_get):
            wizard.action_fetch()
        self.assertEqual(wizard.state, "fetched")
        self.assertGreater(wizard.added, 0)
        self.assertIn("Added: %s" % wizard.added, wizard.report)
        self.assertIn("2 kap. 1 §", wizard.report)
        self.assertEqual(
            self.env["gdpr.law.provision"].search_count(
                [("source_id", "=", self.source.id)]
            ),
            before,
        )
