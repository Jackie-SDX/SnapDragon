"""Automated checks for Phase 3.1 character equivalence coverage."""

from __future__ import annotations

import csv
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS))

import build_equivalence as be  # noqa: E042

ROOT = be.repo_root()
MATRIX = ROOT / "research/hf-objects/phase-2/analysis/character-object-matrix.csv"
COVERAGE = SCRIPTS.parent / "character-equivalence-coverage.csv"

EXPECTED_ROSTER = [
    "lucas", "drew", "shawn", "jenny", "jason", "gordon", "taylor", "legge",
    "eason", "vivian", "yaga", "leo", "giggs", "titto", "sinan", "iczzy",
    "heater", "raye", "eason0", "livermore",
]
EXPECTED_REPS = {
    "lucas", "eason", "gordon", "legge", "raye", "sinan", "drew",
}


class SourceRosterTests(unittest.TestCase):
    def test_pinned_matches_expected(self):
        self.assertEqual(be.PINNED_CHAR_LIST_ORDER, EXPECTED_ROSTER)

    def test_global_as_char_list_order_when_present(self):
        path = (
            ROOT
            / "research/hf-objects/phase-2/decompilation/exports/pc/scripts/Data/Global.as"
        )
        if not path.is_file():
            alt = Path("/tmp/opencode/hf-objects-phase2/decompiled/scripts/Data/Global.as")
            if not alt.is_file():
                self.skipTest("Global.as not present on disk")
            path = alt
        names = be.parse_char_list_order(path)
        self.assertEqual(names, EXPECTED_ROSTER)


class ClassifyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not MATRIX.is_file():
            raise unittest.SkipTest(f"matrix missing: {MATRIX}")
        cls.roster = list(be.PINNED_CHAR_LIST_ORDER)
        cls.rows = be.load_matrix(MATRIX)
        cls.playable, cls.nonplay = be.classify(cls.rows, cls.roster)

    def test_matrix_has_38_rows(self):
        self.assertEqual(len(self.rows), 38)

    def test_exactly_seven_playable_classes(self):
        self.assertEqual(len(self.playable), 7)

    def test_exactly_five_nonplayable_only_classes(self):
        self.assertEqual(len(self.nonplay), 5)

    def test_roster_complete_and_unique(self):
        members = [m for e in self.playable for m in e["playable"]]
        self.assertEqual(sorted(members), sorted(self.roster))
        self.assertEqual(len(members), len(set(members)))
        self.assertEqual(len(members), 20)

    def test_no_nonplayable_in_playable_member_lists(self):
        roster = set(self.roster)
        for e in self.playable:
            for m in e["playable"]:
                self.assertIn(m, roster)
            for m in e["nonplayable"]:
                self.assertNotIn(m, roster)

    def test_expected_representatives(self):
        reps = {e["representative"] for e in self.playable}
        self.assertEqual(reps, EXPECTED_REPS)

    def test_representatives_are_members(self):
        for e in self.playable:
            self.assertIn(e["representative"], e["playable"])

    def test_sinan_vivian_present(self):
        all_play = [m for e in self.playable for m in e["playable"]]
        self.assertIn("sinan", all_play)
        self.assertIn("vivian", all_play)
        # They form their own class together
        sinan_class = next(e for e in self.playable if "sinan" in e["playable"])
        self.assertEqual(sorted(sinan_class["playable"]), ["sinan", "vivian"])

    def test_z_wrestler_once_and_nonplayable(self):
        hits = []
        for e in self.playable + self.nonplay:
            if "z_wrestler" in e["playable"]:
                hits.append((e["class_id"], "playable"))
            if "z_wrestler" in e["nonplayable"]:
                hits.append((e["class_id"], "nonplayable"))
        self.assertEqual(len(hits), 1, hits)
        self.assertEqual(hits[0][1], "nonplayable")
        self.assertEqual(hits[0][0], "EC-12")

    def test_validate_passes(self):
        be.validate(self.roster, self.playable, self.nonplay, self.rows)

    def test_all_matrix_sprites_accounted(self):
        ids = {r["spt_id"] for r in self.rows}
        accounted = set()
        for e in self.playable + self.nonplay:
            accounted.update(e["playable"])
            accounted.update(e["nonplayable"])
        self.assertEqual(accounted, ids)


class CoverageCsvTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not COVERAGE.is_file():
            raise unittest.SkipTest(f"coverage missing: {COVERAGE}")
        with COVERAGE.open(newline="", encoding="utf-8") as fh:
            cls.rows = list(csv.DictReader(fh))

    def test_twelve_classes(self):
        self.assertEqual(len(self.rows), 12)

    def test_seven_playable_classes_in_csv(self):
        playable = [r for r in self.rows if r["playability"] == "playable"]
        self.assertEqual(len(playable), 7)

    def test_csv_playable_roster_complete(self):
        members: list[str] = []
        for r in self.rows:
            if r["playability"] != "playable":
                continue
            raw = r["members_playable"].strip()
            if raw and raw != "-":
                members.extend(m.strip() for m in raw.split(",") if m.strip())
        self.assertEqual(sorted(members), sorted(EXPECTED_ROSTER))
        self.assertEqual(len(members), 20)
        self.assertEqual(len(members), len(set(members)))

    def test_csv_reps_match_expected(self):
        reps = {
            r["representative"]
            for r in self.rows
            if r["playability"] == "playable"
        }
        self.assertEqual(reps, EXPECTED_REPS)

    def test_csv_z_wrestler_once_nonplayable_only(self):
        hits = []
        for r in self.rows:
            if "z_wrestler" in r.get("members_playable", ""):
                hits.append((r["class_id"], "playable"))
            if "z_wrestler" in r.get("members_nonplayable", ""):
                hits.append((r["class_id"], "nonplayable"))
        self.assertEqual(len(hits), 1, hits)
        self.assertEqual(hits[0], ("EC-12", "nonplayable"))
        ec12 = next(r for r in self.rows if r["class_id"] == "EC-12")
        self.assertEqual(ec12["n_playable"], "0")

    def test_no_kids_or_sickle_as_playable(self):
        for r in self.rows:
            if r["playability"] == "playable":
                raw = r.get("members_playable", "")
                self.assertNotIn("kids", raw)
                self.assertNotIn("z_sickle01", raw)
                self.assertNotIn("z_wrestler", raw)

    def test_counts_consistent(self):
        for r in self.rows:
            play = [
                m.strip()
                for m in r["members_playable"].split(",")
                if m.strip() and m.strip() != "-"
            ]
            non = [
                m.strip()
                for m in r["members_nonplayable"].split(",")
                if m.strip() and m.strip() != "-"
            ]
            self.assertEqual(int(r["n_playable"]), len(play), r["class_id"])
            self.assertEqual(int(r["n_nonplayable"]), len(non), r["class_id"])
            self.assertEqual(int(r["n_total"]), len(play) + len(non), r["class_id"])


class CliCheckTests(unittest.TestCase):
    def test_check_mode_exit_zero(self):
        rc = be.main(["--check"])
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
