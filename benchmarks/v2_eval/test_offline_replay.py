"""Unit tests for v2.1 offline cost-ledger replay (greenfield vs mid-run sunk-cost reversal)."""

import unittest

from offline_replay import default_scenarios, replay_greenfield, replay_mid_run


class TestOfflineReplayV21(unittest.TestCase):
    def test_s2_sunk_cost_reversal_between_greenfield_and_mid_run(self):
        p, h, _ = default_scenarios()["S2_insufficient_reuse"]
        self.assertGreater(p.y_steady, 0.0)
        self.assertLess(p.g_total, 0.0)

        # Greenfield: short horizon cannot amortize c_reg=120 -> single_agent wins
        gf = replay_greenfield(p, h)
        self.assertEqual(gf["best_policy"], "single_agent")
        self.assertLess(gf["totals"]["single_agent"], gf["totals"]["init_split_light"])

        # Mid-run: c_reg is sunk, and y_steady > 0 -> keep_split beats merge!
        mr = replay_mid_run(p, h, resplit_after=False)
        self.assertLess(mr["totals"]["keep_split"], mr["totals"]["merge"])
        self.assertNotEqual(mr["best_policy"], "merge")

    def test_s1_permanent_loss_fetch_or_merge_beats_keep_split(self):
        p, h, _ = default_scenarios()["S1_permanent_loss"]
        self.assertLess(p.y_steady, 0.0)
        mr = replay_mid_run(p, h, resplit_after=False)
        self.assertNotEqual(mr["best_policy"], "keep_split")
        self.assertLess(mr["totals"]["fetch_context"], mr["totals"]["keep_split"])

    def test_s3_net_saving_prefers_split_in_both_decision_points(self):
        p, h, _ = default_scenarios()["S3_net_saving"]
        self.assertGreater(p.g_total, 0.0)
        gf = replay_greenfield(p, h)
        mr = replay_mid_run(p, h, resplit_after=False)
        self.assertEqual(gf["best_policy"], "init_split_light")
        self.assertLess(mr["totals"]["keep_split"], mr["totals"]["merge"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
