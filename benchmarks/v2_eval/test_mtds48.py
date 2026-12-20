"""Schema, tier-balance, and information-isolation tests for MTDS-48."""

from collections import Counter
from pathlib import Path
import unittest

from scorer import load_jsonl

FULL_PATH = Path(__file__).with_name("mtds_48.jsonl")
CORE_PATH = Path(__file__).with_name("mtds_core24.jsonl")
VALID_ACTIONS = {"route", "bypass", "drop", "escalate"}
VALID_WORKERS = {"W1", "W2", "W3", "W4", "W5"}
VALID_GRANTS = {"read", "modify"}


class TestMTDS48(unittest.TestCase):
    def test_counts_and_tier_distribution(self):
        events = load_jsonl(FULL_PATH)
        self.assertEqual(len(events), 48)
        tiers = Counter(e["tier"] for e in events)
        self.assertEqual(tiers, {"T1": 20, "T2": 18, "T3": 10})
        subtypes = Counter(e["subtype"] for e in events)
        self.assertEqual(subtypes["bypass"], 5)
        self.assertEqual(subtypes["drop"], 5)
        self.assertEqual(subtypes["explicit"], 10)
        self.assertEqual(subtypes["implicit-ref"], 6)
        self.assertEqual(subtypes["two-hop"], 6)
        self.assertEqual(subtypes["boundary"], 6)
        self.assertEqual(subtypes["deep-coupling"], 10)

        core = load_jsonl(CORE_PATH)
        self.assertEqual(len(core), 24)
        self.assertEqual(Counter(e["tier"] for e in core), {"T1": 8, "T2": 12, "T3": 4})

    def test_action_contract_and_t3_isolation(self):
        events = load_jsonl(FULL_PATH)
        seen_ids = set()
        for ev in events:
            eid = ev["event_id"]
            self.assertNotIn(eid, seen_ids)
            seen_ids.add(eid)
            self.assertIn(ev["day"], {1, 2, 3})
            self.assertEqual(set(ev["i0_input"]["workers"].keys()), VALID_WORKERS)
            self.assertTrue(ev["i1_delta"]["contract_fact"])
            self.assertTrue(ev["optimal_actions"])
            for act in ev["optimal_actions"]:
                self.assertIn(act["action"], VALID_ACTIONS)
                grants = act["grants"]
                self.assertTrue(set(grants.keys()).issubset(VALID_WORKERS))
                self.assertTrue(set(grants.values()).issubset(VALID_GRANTS))
                if act["action"] in {"drop", "escalate"}:
                    self.assertEqual(grants, {})
                if act["action"] == "bypass":
                    self.assertEqual(len(grants), 1)
            if ev["tier"] == "T3":
                self.assertTrue(ev["i2_detail"], f"T3 event {eid} must carry i2_detail")


if __name__ == "__main__":
    unittest.main(verbosity=2)
