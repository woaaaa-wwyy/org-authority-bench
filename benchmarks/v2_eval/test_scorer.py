"""Strict unit tests for Paper v2.2 scorer."""

from pathlib import Path
import unittest

from scorer import bayes_optimal_risk, load_jsonl, score_predictions, validate_prediction

SUITE = Path(__file__).with_name("counterfactual_12pairs.jsonl")


class TestScorerV22(unittest.TestCase):
    def test_exact_bayes_lower_bounds_on_cf12(self):
        events = load_jsonl(SUITE)
        self.assertAlmostEqual(bayes_optimal_risk(events, lambda e: e["i0_input"]), 0.5, places=6)
        self.assertAlmostEqual(bayes_optimal_risk(events, lambda e: (e["i0_input"], e["i1_delta"])), 0.0, places=6)

    def test_type_safe_validation_rejects_empty_route_and_list_grant_values(self):
        # Unhashable grant value (JSON array) must NOT raise TypeError
        _, errs_list = validate_prediction({"action": "route", "grants": {"W1": ["modify"]}})
        self.assertTrue(any("invalid_grant_level" in e for e in errs_list))

        # Empty-target route must be rejected
        _, errs_empty_route = validate_prediction({"action": "route", "grants": {}})
        self.assertIn("route_requires_non_empty_grants", errs_empty_route)

        # Dynamic worker set support (e.g., S1..S5)
        _, errs_dyn = validate_prediction({"action": "route", "grants": {"S1": "modify"}}, valid_workers={"S1", "S2"})
        self.assertEqual(errs_dyn, [])

        # no_followup requires empty grants
        _, errs_nf = validate_prediction({"action": "no_followup", "grants": {}})
        self.assertEqual(errs_nf, [])
        _, errs_nf_bad = validate_prediction({"action": "no_followup", "grants": {"W1": "read"}})
        self.assertTrue(len(errs_nf_bad) > 0)

    def test_multi_solution_order_invariance(self):
        ev_fwd = {
            "event_id": "E1",
            "optimal_actions": [
                {"action": "route", "grants": {"W1": "read", "W4": "modify"}},
                {"action": "route", "grants": {"W1": "modify", "W4": "modify"}},
            ],
        }
        ev_rev = {**ev_fwd, "optimal_actions": list(reversed(ev_fwd["optimal_actions"]))}
        pred = {"E1": {"action": "route", "grants": {"W1": "modify", "W4": "read"}}}
        self.assertEqual(score_predictions([ev_fwd], pred), score_predictions([ev_rev], pred))

    def test_full_vs_nonempty_f1_and_downstream_metrics(self):
        events = [
            {
                "event_id": "A", "source_worker": "S1", "valid_workers": ["S1", "S2", "S3"],
                "optimal_actions": [{"action": "no_followup", "grants": {}}],
            },
            {
                "event_id": "B", "source_worker": "S1", "valid_workers": ["S1", "S2", "S3"],
                "optimal_actions": [{"action": "route", "grants": {"S2": "modify"}}],
            },
        ]
        preds = {
            # False wake on empty-gold event A
            "A": {"action": "route", "grants": {"S2": "read"}},
            "B": {"action": "route", "grants": {"S2": "modify"}},
        }
        m = score_predictions(events, preds)
        # Non-empty F1 only looks at B (1.0), while full F1 penalizes FP on A (2/3 = 0.6667)
        self.assertAlmostEqual(m["nonempty_target_f1"], 1.0)
        self.assertAlmostEqual(m["full_target_f1"], 0.6667, places=4)
        self.assertEqual(m["grant_accuracy_given_nonempty_target"], "1/1")
        self.assertEqual(m["downstream_metrics"]["no_impact_false_wake"], "1/1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
