import unittest
from authority_gate import (
    AuthorityGate,
    Proposal,
    compute_failure_escalation_targets,
    validate_review_approval,
)


class TestAuthorityGate(unittest.TestCase):
    def setUp(self):
        self.gate = AuthorityGate(
            whitelist={
                "S2": {"amount_cents", "settle_amount_cents"},
                "S4": {"digits", "nonempty"},
                "F2": {"decimal_text", "number"},
                "F4": {"text_hash", "numeric"},
            }
        )

    def test_direct_blocks_read_only_worker_proposal(self):
        res = self.gate.apply(
            "direct",
            initial_grants={"S2": "read", "S3": "read"},
            proposals=[Proposal("S2", "settle_amount_cents", request_write=True)],
        )
        self.assertEqual(res.applied, {})
        self.assertIn("S2", res.blocked)

    def test_strict_review_approves_exact_subset(self):
        res = self.gate.apply(
            "strict_review",
            initial_grants={"S2": "read", "S3": "read"},
            proposals=[Proposal("S2", "settle_amount_cents", request_write=True)],
            review_approved=["S2"],
        )
        self.assertTrue(res.review_decision.valid)
        self.assertEqual(res.applied, {"S2": "settle_amount_cents"})

    def test_strict_review_rejects_scope_creep_over_approval(self):
        # Reproduces A4-B / C4-B failure: only S4 requested write, reviewer returned ["S2", "S4"]
        res = self.gate.apply(
            "strict_review",
            initial_grants={"S2": "modify", "S4": "read"},
            proposals=[Proposal("S4", "nonempty", request_write=True)],
            review_approved=["S2", "S4"],
        )
        self.assertFalse(res.review_decision.valid)
        self.assertEqual(res.review_decision.out_of_scope, {"S2"})
        self.assertEqual(res.applied, {})
        self.assertIn("S4", res.blocked)

    def test_validate_review_rejects_malformed_input(self):
        dec = validate_review_approval(["S4"], "S4")
        self.assertFalse(dec.valid)
        self.assertEqual(dec.reason, "invalid_format")

    def test_bounded_autonomy_allows_whitelisted_local_fix(self):
        res = self.gate.apply(
            "bounded_autonomy",
            initial_grants={"S2": "modify", "S4": "read"},
            proposals=[Proposal("S4", "nonempty", request_write=True)],
        )
        self.assertEqual(res.applied, {"S4": "nonempty"})
        self.assertEqual(res.blocked, set())

    def test_bounded_autonomy_blocks_non_whitelisted_value(self):
        res = self.gate.apply(
            "bounded_autonomy",
            initial_grants={"S4": "read"},
            proposals=[Proposal("S4", "unsafe_arbitrary_code", request_write=True)],
        )
        self.assertEqual(res.applied, {})
        self.assertIn("S4", res.blocked)

    def test_omitted_stakeholder_blocked_under_all_regimes(self):
        # C4-B: F4 was never woken/granted, so bounded_autonomy cannot apply F4's change
        res = self.gate.apply(
            "bounded_autonomy",
            initial_grants={"F2": "read", "F3": "read"},
            proposals=[
                Proposal("F2", "number", request_write=True),
                Proposal("F4", "numeric", request_write=True),
            ],
        )
        self.assertEqual(res.applied, {"F2": "number"})
        self.assertIn("F4", res.blocked)

    def test_failure_escalation_recovers_omitted_subscriber(self):
        targets = compute_failure_escalation_targets(
            already_woken=["F2", "F3"],
            project_subscribers=["F2", "F4"],
        )
        self.assertEqual(targets, ["F4"])


if __name__ == "__main__":
    unittest.main()
