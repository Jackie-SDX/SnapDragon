"""Tests for the Phase 2 analysis table generator."""

from __future__ import annotations

import csv
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS))

import build_analysis as build  # noqa: E402
import hfdata  # noqa: E402

REPO = SCRIPTS.parents[3]
DATA = hfdata.data_dir(REPO)


def read_csv(path: Path) -> list:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.reader(handle))


class RowShapeTests(unittest.TestCase):
    """Every generated row must project cleanly onto its header."""

    @classmethod
    def setUpClass(cls):
        if not DATA.is_dir():
            raise unittest.SkipTest(f"payload not present at {DATA}")
        cls.spts = hfdata.load_all_spts(DATA)
        cls.attacks = hfdata.load_attacks(DATA)

    def test_taxonomy_shape(self):
        rows = build.build_object_taxonomy(self.spts)
        self.assertTrue(rows)
        for row in rows:
            self.assertEqual(len(row), len(build.TAXONOMY_HEADER))

    def test_matrix_shape(self):
        rows = build.build_character_matrix(self.spts)
        self.assertEqual(len(rows), 38)
        for row in rows:
            self.assertEqual(len(row), len(build.CHARACTER_HEADER))

    def test_damage_shape(self):
        rows = build.build_damage_values(self.spts, self.attacks)
        self.assertTrue(rows)
        for row in rows:
            self.assertEqual(len(row), len(build.DAMAGE_HEADER))


class TaxonomyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not DATA.is_dir():
            raise unittest.SkipTest(f"payload not present at {DATA}")
        cls.spts = hfdata.load_all_spts(DATA)
        cls.rows = build.build_object_taxonomy(cls.spts)
        cls.header = build.TAXONOMY_HEADER
        cls.records = [dict(zip(cls.header, row)) for row in cls.rows]

    def test_sprite_rows_are_non_human(self):
        sprites = [r for r in self.records if r["row_kind"] == "sprite"]
        self.assertEqual(
            {r["spt_id"] for r in sprites},
            {"global", "item", "horse", "horse_monster", "horse_triceratops"},
        )
        for row in sprites:
            self.assertNotEqual(row["spt_type_name"], "HUMAN")

    def test_item_catalog(self):
        items = [
            r
            for r in self.records
            if r["row_kind"] == "item_group" and r["spt_id"] == "item"
        ]
        self.assertEqual(len(items), 78)
        by_name = {r["group_name"]: r for r in items}
        rock = by_name["rock"]
        self.assertEqual(rock["group_type_name"], "_itemType_heavy")
        self.assertEqual(rock["ite_atk1_name"], "ite_rockHit")
        self.assertEqual(rock["ite_weight"], "3")
        self.assertEqual(rock["ite_standable"], "1")

    def test_horses_have_one_action_group(self):
        horses = [
            r
            for r in self.records
            if r["row_kind"] == "item_group" and r["spt_id"] == "horse"
        ]
        self.assertEqual(len(horses), 1)


class CharacterMatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not DATA.is_dir():
            raise unittest.SkipTest(f"payload not present at {DATA}")
        cls.spts = hfdata.load_all_spts(DATA)
        rows = build.build_character_matrix(cls.spts)
        cls.records = dict(
            (row[0], dict(zip(build.CHARACTER_HEADER, row))) for row in rows
        )

    def test_only_humans(self):
        self.assertEqual(len(self.records), 38)
        self.assertIn("drew", self.records)
        self.assertNotIn("item", self.records)

    def test_drew_is_the_only_rotate_character(self):
        rotators = [
            sid
            for sid, rec in self.records.items()
            if rec["rotate_nor"] == "1"
            or rec["rotate_cat"] == "1"
            or rec["rotate_heA"] == "1"
        ]
        self.assertEqual(rotators, ["drew"])
        drew = self.records["drew"]
        self.assertEqual(drew["rotate_action_name"], "_CAT_ROTATE")
        self.assertIn("ROTATE_END", drew["throw_action_names"].split(";"))

    def test_hold_capability_tracks_hea_group(self):
        holders = {
            sid for sid, rec in self.records.items() if rec["hea_picked_item"] == "1"
        }
        self.assertIn("drew", holders)
        self.assertNotIn("kids", holders)
        self.assertNotIn("z_infantry01", holders)

    def test_nobody_can_guard_while_holding(self):
        for sid, rec in self.records.items():
            self.assertEqual(rec["guard_in_heavy"], "0", sid)


class DamageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not DATA.is_dir():
            raise unittest.SkipTest(f"payload not present at {DATA}")
        cls.spts = hfdata.load_all_spts(DATA)
        cls.attacks = hfdata.load_attacks(DATA)
        rows = build.build_damage_values(cls.spts, cls.attacks)
        cls.records = [dict(zip(build.DAMAGE_HEADER, row)) for row in rows]

    def test_rock_damage(self):
        rock = [r for r in self.records if r["item_name"] == "rock"]
        self.assertEqual(len(rock), 2)
        for row in rock:
            self.assertEqual(row["attack_name"], "ite_rockHit")
            self.assertEqual(row["hp"], "66")
            self.assertEqual(row["brk"], "182")
            self.assertEqual(row["effect_name"], "effectNormal")

    def test_every_row_resolves_a_real_attack(self):
        for row in self.records:
            index = int(row["attack_index"])
            self.assertGreaterEqual(index, 0)
            self.assertLess(index, len(self.attacks))
            self.assertEqual(row["attack_name"], self.attacks[index].get("name"))

    def test_declared_name_matches_resolved_name(self):
        for row in self.records:
            if row["attack_name_declared"]:
                self.assertEqual(row["attack_name"], row["attack_name_declared"])


class AssetIndexTests(unittest.TestCase):
    def test_hash_and_role(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            swf = root / "research/hf-objects/phase-1/extracted/hf-pc/swf"
            swf.mkdir(parents=True)
            payload = b"fake swf bytes"
            (swf / "HF_v0.7+.swf").write_bytes(payload)
            data = root / "research/hf-objects/phase-1/extracted/hfx/data"
            data.mkdir(parents=True)
            (data / "1 - Data.Global_globalDat.zip").write_bytes(b"PK\x05\x06" + b"\x00" * 18)

            rows = build.build_asset_index(root)
            self.assertEqual(len(rows), 2)
            records = {r[0]: r for r in rows}
            swf_row = records[
                "research/hf-objects/phase-1/extracted/hf-pc/swf/HF_v0.7+.swf"
            ]
            self.assertEqual(swf_row[2], "game-swf")
            self.assertEqual(swf_row[3], str(len(payload)))
            self.assertEqual(swf_row[4], hashlib.sha256(payload).hexdigest())

            zip_row = records[
                "research/hf-objects/phase-1/extracted/hfx/data/1 - Data.Global_globalDat.zip"
            ]
            self.assertEqual(zip_row[2], "hfx-data")
            self.assertEqual(zip_row[5], "Data.Global_globalDat")

    def test_real_asset_index_is_written(self):
        path = build.ANALYSIS / "asset-index.csv"
        if not path.is_file():
            self.skipTest("asset-index.csv has not been generated yet")
        rows = read_csv(path)
        self.assertGreater(len(rows), 500)
        header, body = rows[0], rows[1:]
        self.assertEqual(header, build.ASSET_HEADER)
        for row in body:
            self.assertEqual(len(row), len(header))
            self.assertEqual(len(row[4]), 64, "sha256 must be a hex digest")


class ThrowScanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not DATA.is_dir():
            raise unittest.SkipTest(f"payload not present at {DATA}")
        cls.spts = hfdata.load_all_spts(DATA)

    def test_drew_throw_slots(self):
        threw = {name for *_, name in build.throw_actions(self.spts["drew"])}
        self.assertIn("_CAT_FORWARD_ATTACK", threw)
        self.assertIn("ROTATE_END", threw)

    def test_kids_never_throw(self):
        self.assertEqual(build.throw_actions(self.spts["kids"]), [])


if __name__ == "__main__":
    unittest.main()
