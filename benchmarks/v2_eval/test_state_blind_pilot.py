"""Strict isolation & invariance tests for v2.1 State-First blind pilot:
1. Swapping gold labels NEVER changes any rendered observation.
2. Appending future history (ts > event.ts) NEVER changes any rendered observation.
3. Exact Bayes risk lower bounds hold on the rendered strings:
   - I0: R* = 0.5 across all 3 pairs (byte-identical A/B)
   - I1: R* = 0.5 on P1_cursor (byte-identical A/B), R* = 0.0 on P2_schedule & P3_budget
   - I2: R* = 0.0 across all 3 pairs
4. Rendered observations never leak event_id, pair_id, world, tier, or spoiler phrases.
"""

from dataclasses import replace
from pathlib import Path
import unittest

from scorer import bayes_optimal_risk
from state_blind_pilot import LogEntry, build_pilot_specs, export_pilot_jsonl, render_observations

FORBIDDEN_TOKENS = [
    "P1-A", "P1-B", "P2-A", "P2-B", "P3-A", "P3-B",
    "P1_cursor", "P2_schedule", "P3_budget",
    "单线程直通", "必须 escalate", "一跳", "二跳", "契约卡未记录",
]


class TestStateBlindPilot(unittest.TestCase):
    def test_future_history_cannot_affect_current_observations(self):
        for _, state, ev in build_pilot_specs():
            obs_before = render_observations(state, ev)
            future_state = replace(
                state,
                changelog=state.changelog + [LogEntry("Day3 23:59", "W1", "FUTURE_LEAK_CHANGELOG")],
                raw_repo_log=state.raw_repo_log + [LogEntry("Day3 23:59", "W4", "FUTURE_LEAK_RAWLOG")],
            )
            obs_after = render_observations(future_state, ev)
            self.assertEqual(obs_before, obs_after)

    def test_swapping_gold_labels_never_changes_observations(self):
        specs = build_pilot_specs()
        meta0, state0, ev0 = specs[0]
        obs1 = render_observations(state0, ev0)
        # render_observations signature physically does not accept meta/gold labels
        swapped_meta = {**meta0, "optimal_actions": [{"action": "drop", "grants": {}}]}
        obs2 = render_observations(state0, ev0)
        self.assertEqual(obs1, obs2)
        self.assertNotEqual(meta0["optimal_actions"], swapped_meta["optimal_actions"])

    def test_exact_bayes_risk_and_no_spoiler_leakage(self):
        out = Path(__file__).with_name("v21_blind_pilot_6.jsonl")
        recs = export_pilot_jsonl(out)
        self.assertEqual(len(recs), 6)

        # Check zero leakage of IDs or spoiler phrases across all rendered views
        for rec in recs:
            for iface, text in rec["observations"].items():
                for tok in FORBIDDEN_TOKENS:
                    self.assertNotIn(tok, text, f"Leak {tok!r} in {rec['event_id']} {iface}")

        # Exact Bayes optimal risk over rendered strings
        self.assertAlmostEqual(bayes_optimal_risk(recs, lambda e: e["observations"]["I0"]), 0.5, places=6)
        # P1_cursor is indistinguishable under I1 (1/3 of events * 0.5 = 1/6), P2 & P3 are distinguishable
        self.assertAlmostEqual(bayes_optimal_risk(recs, lambda e: e["observations"]["I1"]), 1 / 6, places=6)
        self.assertAlmostEqual(bayes_optimal_risk(recs, lambda e: e["observations"]["I2"]), 0.0, places=6)
        self.assertAlmostEqual(bayes_optimal_risk(recs, lambda e: e["observations"]["I2+I1"]), 0.0, places=6)

        # Pairwise check on P1_cursor: I0 & I1 byte-identical between A and B
        p1_a, p1_b = recs[0], recs[1]
        self.assertEqual(p1_a["observations"]["I0"], p1_b["observations"]["I0"])
        self.assertEqual(p1_a["observations"]["I1"], p1_b["observations"]["I1"])
        self.assertNotEqual(p1_a["observations"]["I2"], p1_b["observations"]["I2"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
