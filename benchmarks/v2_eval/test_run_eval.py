"""Strict offline unit tests for v2.2 run_eval.py:
- Fingerprinted cache invalidates on prompt, base_url, or repeat_run change
- Strict validation rejects unknown workers / illegal grant levels / list values
"""

import json
from pathlib import Path
import tempfile
import unittest

from run_eval import SYSTEM_PROMPT, parse_action_json, run_evaluation

SUITE = Path(__file__).with_name("counterfactual_12pairs.jsonl")


class TestRunEvalV22(unittest.TestCase):
    def test_parse_action_json_rejects_unknown_worker_and_list_level(self):
        _, ok, errs = parse_action_json('{"action": "drop", "grants": {"W9": "admin"}}')
        self.assertFalse(ok)
        self.assertTrue(any("unknown_worker" in e for e in errs))

        _, ok_list, errs_list = parse_action_json('{"action": "route", "grants": {"W1": ["modify"]}}')
        self.assertFalse(ok_list)
        self.assertTrue(any("invalid_grant_level" in e for e in errs_list))

        obj, ok2, errs2 = parse_action_json('```json\n{"action": "route", "grants": {"W1": "modify"}}\n```')
        self.assertTrue(ok2)
        self.assertEqual(errs2, [])
        self.assertEqual(obj, {"action": "route", "grants": {"W1": "modify"}})

    def test_fingerprint_isolates_prompt_base_url_and_repeat_run(self):
        calls = []

        def fake_caller(base_url, api_key, model, sys_p, usr_p, temperature=0.0):
            calls.append((base_url, sys_p))
            return json.dumps({"action": "drop", "grants": {}}), {"prompt_tokens": 100, "completion_tokens": 10}, 5.0

        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "run.jsonl"
            run_evaluation(SUITE, "siliconflow", "mock-7b", "I0", out_file, api_key="k", caller=fake_caller)
            self.assertEqual(len(calls), 24)

            # Identical config -> 100% cache hit
            run_evaluation(SUITE, "siliconflow", "mock-7b", "I0", out_file, api_key="k", caller=fake_caller)
            self.assertEqual(len(calls), 24)

            # Different base_url -> cache miss
            run_evaluation(
                SUITE, "siliconflow", "mock-7b", "I0", out_file,
                base_url="https://alt.example.com/v1", api_key="k", caller=fake_caller,
            )
            self.assertEqual(len(calls), 48)

            # Different repeat_run -> cache miss
            run_evaluation(
                SUITE, "siliconflow", "mock-7b", "I0", out_file,
                repeat_run=1, api_key="k", caller=fake_caller,
            )
            self.assertEqual(len(calls), 72)

            # Different system_prompt -> cache miss
            run_evaluation(
                SUITE, "siliconflow", "mock-7b", "I0", out_file,
                system_prompt=SYSTEM_PROMPT + " ", api_key="k", caller=fake_caller,
            )
            self.assertEqual(len(calls), 96)


if __name__ == "__main__":
    unittest.main(verbosity=2)
