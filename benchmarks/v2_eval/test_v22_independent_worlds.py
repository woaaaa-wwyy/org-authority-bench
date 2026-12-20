"""Strict isolation, numeric causality, and Bayes-bound tests for v2.2 3-project blind draft."""

from collections import Counter
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from manual_pack import export_complementary_packs
from scorer import bayes_optimal_risk, validate_prediction
from v22_independent_worlds import (
    ContractPatch,
    LogEntry,
    TimePoint,
    build_all_specs,
    export_draft,
    render_observations,
)


class TestV22IndependentWorlds(unittest.TestCase):
    def test_structure_disjoint_roles_and_valid_gold_actions(self):
        specs = build_all_specs()
        self.assertEqual(len(specs), 24)
        self.assertEqual(Counter(m["project"] for m, _, _ in specs), {"projA": 8, "projB": 8, "projC": 8})
        self.assertEqual(Counter(m["tier"] for m, _, _ in specs), {"T1": 6, "T2": 12, "T3": 6})

        # Disjoint worker ID namespaces across the 3 projects
        role_sets = [set(m["valid_workers"]) for m, _, _ in specs]
        self.assertEqual(role_sets[0] & role_sets[8], set())
        self.assertEqual(role_sets[0] & role_sets[16], set())
        self.assertEqual(role_sets[8] & role_sets[16], set())

        # Every gold action must pass strict v2.2 validator
        for meta, _, _ in specs:
            vw = set(meta["valid_workers"])
            for act in meta["optimal_actions"]:
                _, errs = validate_prediction(act, valid_workers=vw)
                self.assertEqual(errs, [], f"Invalid gold action in {meta['event_id']}: {errs}")

    def test_numeric_causality_day10_future_patch_and_logs_cannot_leak_into_day2(self):
        for _, state, ev in build_all_specs():
            obs_before = render_observations(state, ev)
            future_tp = TimePoint(10, 60, 0)  # Day10 would sort BEFORE Day2 under naive string compare!
            w0 = next(iter(state.workers))
            future_state = replace(
                state,
                contract_patches=state.contract_patches + [
                    ContractPatch(future_tp, w0, ("FUTURE_PATCH_LEAK",), ("FUTURE_OUT",), "FUTURE_SCOPE")
                ],
                changelog=state.changelog + [LogEntry(future_tp, w0, "FUTURE_CHANGELOG_LEAK")],
                raw_repo_log=state.raw_repo_log + [LogEntry(future_tp, w0, "FUTURE_RAWLOG_LEAK")],
            )
            obs_after = render_observations(future_state, ev)
            self.assertEqual(obs_before, obs_after)

    def test_exact_bayes_bounds_and_complementary_batch_split(self):
        out = Path(__file__).with_name("v22_blind_24_draft.jsonl")
        recs = export_draft(out)

        # All 12 pairs identical under I0 -> R*(I0) = 0.5
        self.assertAlmostEqual(bayes_optimal_risk(recs, lambda e: e["observations"]["I0"]), 0.5, places=6)
        # Exactly 3 T3 code pairs identical under I1 (3/12 * 0.5 = 0.125), 9 pairs distinguishable
        self.assertAlmostEqual(bayes_optimal_risk(recs, lambda e: e["observations"]["I1"]), 0.125, places=6)
        # All 12 pairs distinguishable under I2 and I2+I1
        self.assertAlmostEqual(bayes_optimal_risk(recs, lambda e: e["observations"]["I2"]), 0.0, places=6)
        self.assertAlmostEqual(bayes_optimal_risk(recs, lambda e: e["observations"]["I2+I1"]), 0.0, places=6)

        # Verify complementary randomized splitting works cleanly on the 24-event draft
        with tempfile.TemporaryDirectory() as tmp:
            (md1, map1), (md2, map2) = export_complementary_packs(out, "I1", Path(tmp), "v22_i1", seed=42)
            self.assertTrue(md1.exists() and md2.exists())
            text1 = md1.read_text(encoding="utf-8")
            self.assertNotIn("A1-A", text1)
            self.assertNotIn("B4-B", text1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
