"""Strict unit tests for v2.2 manual_pack.py:
- Complementary randomized pair splitting: never same pair in one pack, never all-A / all-B
- Anonymous IDs hide event_id / pair_id / world / tier
- Duplicate item_ids are rejected and invalid grants preserved verbatim
"""

import json
from pathlib import Path
import tempfile
import unittest

from manual_pack import export_complementary_packs, parse_batch_reply, score_manual_replies
from scorer import load_jsonl

CF_SUITE = Path(__file__).with_name("counterfactual_12pairs.jsonl")


class TestManualPackV22(unittest.TestCase):
    def test_complementary_packs_prevent_pair_leak_and_world_skew(self):
        with tempfile.TemporaryDirectory() as tmp:
            (md1, map1), (md2, map2) = export_complementary_packs(
                CF_SUITE, "I1", Path(tmp), "cf_i1", seed=20261219
            )
            m1 = json.loads(map1.read_text(encoding="utf-8"))["id_map"]
            m2 = json.loads(map2.read_text(encoding="utf-8"))["id_map"]
            self.assertEqual(len(m1), 12)
            self.assertEqual(len(m2), 12)
            self.assertEqual(set(m1.values()) & set(m2.values()), set())

            events = {e["event_id"]: e for e in load_jsonl(CF_SUITE)}
            # Each pack must have 12 distinct pairs AND a mix of A & B worlds (not all-A / all-B)
            for id_map in (m1, m2):
                pairs = [events[eid]["pair_id"] for eid in id_map.values()]
                worlds = {events[eid]["world"] for eid in id_map.values()}
                self.assertEqual(len(set(pairs)), 12)
                self.assertEqual(worlds, {"A", "B"})

            text1 = md1.read_text(encoding="utf-8")
            self.assertIn("### [Q01]", text1)
            self.assertNotIn("CF01-A", text1)
            self.assertNotIn("CF01-B", text1)

            # Joint scoring across both complementary packs
            for rpath, id_map in ((Path(tmp) / "r1.txt", m1), (Path(tmp) / "r2.txt", m2)):
                ans = [
                    {"item_id": anon, **events[eid]["optimal_actions"][0]}
                    for anon, eid in id_map.items()
                ]
                rpath.write_text(json.dumps(ans, ensure_ascii=False), encoding="utf-8")

            summary = score_manual_replies(
                CF_SUITE, "I1", "MockChat",
                [(Path(tmp) / "r1.txt", map1), (Path(tmp) / "r2.txt", map2)],
                Path(tmp) / "scored.jsonl",
            )
            self.assertAlmostEqual(summary["accuracy"], 1.0)
            self.assertAlmostEqual(summary["pair_both_correct_rate"], 1.0)

    def test_duplicate_id_rejected_and_invalid_grant_preserved(self):
        dup = '[{"item_id": "Q01", "action": "drop", "grants": {}}, {"item_id": "Q01", "action": "drop", "grants": {}}]'
        with self.assertRaises(ValueError):
            parse_batch_reply(dup)

        bad_grant = '[{"item_id": "Q01", "action": "drop", "grants": {"W9": "super"}}]'
        self.assertEqual(parse_batch_reply(bad_grant)["Q01"]["grants"], {"W9": "super"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
