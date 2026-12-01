"""Unit tests for the HFW readers used by the Phase 2 analysis scripts."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS))

import hfdata  # noqa: E402

REPO = SCRIPTS.parents[3]
DATA = hfdata.data_dir(REPO)


class HfwNormTests(unittest.TestCase):
    def test_array_encoding(self):
        raw = {"HFW_ArrayLenXXX": 3, "0": 1, "1": 2, "2": 3}
        self.assertEqual(hfdata.hfw_norm(raw), [1, 2, 3])

    def test_nested_objects(self):
        raw = {
            "HFW_ArrayLenXXX": 1,
            "0": {"HFW_classNameXXX": "Data.Attack", "hp": 30.0, "name": "normal"},
        }
        out = hfdata.hfw_norm(raw)
        self.assertEqual(out[0]["hp"], 30.0)
        self.assertEqual(out[0]["name"], "normal")

    def test_scalar_passthrough(self):
        self.assertEqual(hfdata.hfw_norm(5.0), 5.0)
        self.assertIs(hfdata.hfw_norm(True), True)


class ArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not DATA.is_dir():
            raise unittest.SkipTest(f"payload not present at {DATA}")

    def test_zip_class_name(self):
        self.assertEqual(
            hfdata.zip_class_name("185 - Data.Global_itemSpt.zip"),
            "Data.Global_itemSpt",
        )

    def test_item_spt_catalog(self):
        spt = hfdata.load_spt_zip(DATA / "185 - Data.Global_itemSpt.zip")
        self.assertEqual(spt.get("id"), "item")
        groups = spt.get("actionGroup") or []
        self.assertEqual(len(groups), 78)
        names = [g.get("name") for g in groups]
        self.assertIn("rock", names)
        self.assertIn("wood", names)
        rock = groups[names.index("rock")]
        self.assertEqual(rock.get("type"), 202)  # C._itemType_heavy
        self.assertEqual(rock.get("ite_weight"), 3.0)

    def test_attack_table(self):
        attacks = hfdata.load_attacks(DATA)
        self.assertGreaterEqual(len(attacks), 151)
        by_name = {a.get("name"): i for i, a in enumerate(attacks)}
        self.assertIn("_pick", by_name)
        self.assertIn("_canBePicked", by_name)
        pick = attacks[by_name["_pick"]]
        self.assertEqual(pick.get("effect"), 5)
        can_pick = attacks[by_name["_canBePicked"]]
        self.assertEqual(can_pick.get("effect"), 4)
        rock_hit = attacks[by_name["ite_rockHit"]]
        self.assertEqual(rock_hit.get("hp"), 66.0)

    def test_all_spts_load(self):
        spts = hfdata.load_all_spts(DATA)
        self.assertGreaterEqual(len(spts), 40)
        self.assertIn("item", spts)
        self.assertIn("drew", spts)

    def test_drew_can_hold_and_rotate(self):
        spts = hfdata.load_all_spts(DATA)
        drew = spts["drew"]
        self.assertTrue(
            hfdata.action_exists(drew, hfdata.AGI_HEA, hfdata.ATI_BASIC, hfdata.AI_PICKED_ITEM)
        )
        rotate = hfdata.resolve_action(drew, hfdata.AGI_HEA, hfdata.ATI_ATTACK, hfdata.AI_ROTATE)
        self.assertIsNotNone(rotate)
        self.assertEqual(rotate.get("name"), "_CAT_ROTATE")
        # The normal action group has no rotate attack for Drew.
        self.assertFalse(
            hfdata.action_exists(drew, hfdata.AGI_NOR, hfdata.ATI_ATTACK, hfdata.AI_ROTATE)
        )


class SourceScanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scripts = hfdata.scripts_dir(REPO)
        if not cls.scripts.is_dir():
            raise unittest.SkipTest(f"decompilation not present at {cls.scripts}")

    def test_parse_obji(self):
        record = hfdata.parse_source(self.scripts / "Game" / "ObjI.as")
        self.assertEqual(record["package"], "Game")
        self.assertEqual(record["class"], "ObjI")
        names = {m["name"] for m in record["methods"]}
        for expected in ("Run", "Physics", "A_held", "A_throw", "A_ground"):
            self.assertIn(expected, names)

    def test_scan_counts(self):
        records = hfdata.scan_sources(REPO)
        self.assertGreater(len(records), 1000)
        by_class = {r["class"] for r in records}
        for expected in ("World", "ObjH", "ObjI", "C", "Attack"):
            self.assertIn(expected, by_class)

    def test_grep_finds_pickup(self):
        hits = hfdata.grep_sources(REPO, r"atk_pick")
        self.assertTrue(hits)
        self.assertTrue(any(rel.endswith("ObjH.as") for rel, _, _ in hits))


if __name__ == "__main__":
    unittest.main()
