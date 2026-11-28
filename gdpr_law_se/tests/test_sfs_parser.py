# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Segmentation of the act, tested against the stored copy of its text.

The fixture is the `.text` document Riksdagen serves for `sfs-2018-218`,
committed so the rules can be checked without a network call. Every
assertion here corresponds to a way the format is easy to misread.
"""

from pathlib import Path

from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from ..models.sfs_parser import (
    doc_id_to_sfs,
    parse_provisions,
    sfs_to_doc_id,
)

FIXTURE = Path(__file__).parent / "data" / "sfs-2018-218.text"
VALID_FROM = "2018-05-25"


@tagged("post_install", "-at_install")
class TestSfsParser(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.text = FIXTURE.read_text(encoding="utf-8")
        cls.provisions = parse_provisions(cls.text, VALID_FROM)

    def _find(self, chapter, section, suffix=""):
        return [
            p
            for p in self.provisions
            if p["chapter"] == chapter
            and p["section"] == section
            and p["section_suffix"] == suffix
        ]

    def test_doc_id_round_trip(self):
        self.assertEqual(sfs_to_doc_id("2018:218"), "sfs-2018-218")
        self.assertEqual(doc_id_to_sfs("sfs-2018-218"), "2018:218")
        self.assertFalse(sfs_to_doc_id("not a designation"))

    def test_all_seven_chapters_are_found(self):
        self.assertEqual(
            sorted({p["chapter"] for p in self.provisions}), [1, 2, 3, 4, 5, 6, 7]
        )

    def test_section_references_in_running_text_are_not_chapters(self):
        # "2-5 kap. denna lag ska inte tillämpas" and "6 kap. 8 § första
        # stycket får överklagas" both occur mid-sentence.
        self.assertNotIn(25, {p["chapter"] for p in self.provisions})
        self.assertEqual(len(self._find(6, 8)), 1)

    def test_transitional_provisions_are_not_provisions(self):
        # They renumber from 1 and carry no chapter; folding them in would
        # collide with 1 kap. 1 §.
        self.assertEqual(len(self._find(1, 1)), 1)
        self.assertNotIn(
            "träder i kraft den 25 maj 2018",
            " ".join(p["text"] for p in self.provisions),
        )

    def test_chapter_boundaries_are_respected(self):
        # A provision belongs to the chapter it is printed under, and must not
        # be attributed to the chapter before or after it.
        counts = {}
        for provision in self.provisions:
            counts[provision["chapter"]] = counts.get(provision["chapter"], 0) + 1
        self.assertEqual(counts, {1: 9, 2: 5, 3: 11, 4: 3, 5: 3, 6: 8, 7: 7})

    def test_section_two_one_states_article_6_1_c(self):
        matches = self._find(2, 1)
        self.assertEqual(len(matches), 1)
        provision = matches[0]
        self.assertIn("artikel 6.1 c", provision["text"])
        self.assertIn("rättslig förpliktelse", provision["text"])
        self.assertEqual(provision["heading"], "Rättslig förpliktelse")
        self.assertEqual(provision["valid_from"], VALID_FROM)
        self.assertFalse(provision["valid_to"])

    def test_heading_is_attached_to_the_following_provision(self):
        # "Enskilda arkiv" is printed before 2 kap. 3 § and belongs to it, not
        # to 2 kap. 2 § which prints before it.
        self.assertEqual(self._find(2, 3)[0]["heading"], "Enskilda arkiv")
        self.assertNotEqual(self._find(2, 2)[0]["heading"], "Enskilda arkiv")

    def test_heading_is_not_left_in_the_provision_text(self):
        for provision in self.provisions:
            if provision["heading"]:
                self.assertNotEqual(
                    provision["text"].split("\n\n")[-1], provision["heading"]
                )

    def test_prose_ending_in_a_full_stop_is_not_a_heading(self):
        # "Ett beslut om sanktionsavgift ska delges." ends 6 kap. 4 § and is
        # part of it.
        provision = self._find(6, 4)[0]
        self.assertIn("ska delges", provision["text"])

    def test_letter_suffix_is_kept(self):
        # 7 kap. 3 a § must not be merged with 7 kap. 3 §.
        self.assertEqual(len(self._find(7, 3)), 1)
        self.assertEqual(len(self._find(7, 3, "a")), 1)
        self.assertIn("avslå en begäran", self._find(7, 3, "a")[0]["text"])

    def test_provision_with_two_periods_of_force_is_parsed_twice(self):
        matches = self._find(1, 3)
        self.assertEqual(len(matches), 2)
        by_from = {p["valid_from"]: p for p in matches}
        self.assertEqual(by_from["2018-05-25"]["valid_to"], "2027-01-01")
        self.assertFalse(by_from["2027-01-01"]["valid_to"])
        self.assertEqual(
            by_from["2018-05-25"]["raw_marker"], "/Upphör att gälla U:2027-01-01/"
        )
        self.assertEqual(
            by_from["2027-01-01"]["raw_marker"], "/Träder i kraft I:2027-01-01/"
        )

    def test_marker_does_not_leak_into_the_text(self):
        for provision in self.provisions:
            self.assertNotIn("/Upphör att gälla", provision["text"])
            self.assertNotIn("/Träder i kraft", provision["text"])

    def test_wrapped_lines_are_rejoined(self):
        # The citation of article 6.1 c is split over two lines in the source.
        self.assertIn(
            "artikel 6.1 c i EU:s dataskyddsförordning", self._find(2, 1)[0]["text"]
        )

    def test_no_provision_is_empty(self):
        for provision in self.provisions:
            self.assertTrue(provision["text"].strip(), provision)
