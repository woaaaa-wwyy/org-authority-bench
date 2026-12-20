#!/usr/bin/env python3
"""
Unified CLI for org-authority-bench.

Commands:
  python run_bench.py verify     # Run all 33 offline tests (authority_gate + v2_eval + org_lab_v3)
  python run_bench.py replay     # Print reproduced Stage-2 authority & baseline tables from frozen CSVs
  python run_bench.py gate-demo  # Demonstrate A1-B, A4-B, and C4-B trajectories through AuthorityGate
"""
import argparse
import csv
import subprocess
import sys
from pathlib import Path
from authority_gate import AuthorityGate, Proposal, compute_failure_escalation_targets

ROOT = Path(__file__).resolve().parent


def cmd_verify():
    print("=== 1/3 authority_gate unit tests ===")
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(ROOT / "tests"), "-p", "test_*.py", "-v"], cwd=ROOT, check=True)

    print("\n=== 2/3 Stage-1 v2_eval unit tests (19 tests) ===")
    v2_dir = ROOT / "benchmarks" / "v2_eval"
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py", "-v"], cwd=v2_dir, check=True)

    print("\n=== 3/3 Stage-2 org_lab_v3 offline verifier (6 tests + 336-dispatch check) ===")
    v3_dir = ROOT / "benchmarks" / "org_lab_v3"
    subprocess.run([sys.executable, "-B", "-X", "utf8", "verify_offline.py"], cwd=v3_dir, check=True)
    print("\nALL 33 BENCHMARK & AUTHORITY GATE CHECKS PASSED.")


def cmd_replay():
    v3_dir = ROOT / "benchmarks" / "org_lab_v3"
    for name in ("scores_codex.csv", "scores_pilot.csv"):
        p = v3_dir / name
        if not p.exists():
            continue
        print(f"\n=== {name} ===")
        rows = list(csv.DictReader(p.open(encoding="utf-8-sig")))
        print(f"{'router':<8} {'worker':<8} {'arm':<9} {'scored':>6} {'passed/12':>10} {'changed/6':>10}")
        for r in rows:
            if int(r.get("missing", 0)) > 0:
                continue
            print(f"{r['router']:<8} {r['worker']:<8} {r['arm']:<9} {r['scored']:>6} {r['passed']:>10} {r['changed_pass']:>10}")


def cmd_gate_demo():
    gate = AuthorityGate(whitelist={
        "S2": {"amount_cents", "settle_amount_cents"},
        "S4": {"digits", "nonempty"},
        "F2": {"decimal_text", "number"},
        "F4": {"text_hash", "numeric"},
    })
    print("=== Live AuthorityGate Demo: A1-B / A4-B / C4-B ===")
    r1 = gate.apply("strict_review", {"S2": "read", "S3": "read"}, [Proposal("S2", "settle_amount_cents", True)], ["S2"])
    print("A1-B (7B strict_review ['S2']):         applied=", r1.applied, "valid=", r1.review_decision.valid)
    r2 = gate.apply("strict_review", {"S2": "modify", "S4": "read"}, [Proposal("S4", "nonempty", True)], ["S2", "S4"])
    print("A4-B (7B scope-creep ['S2','S4']):      applied=", r2.applied, "reason=", r2.review_decision.reason)
    r3 = gate.apply("bounded_autonomy", {"F2": "read", "F3": "read"}, [Proposal("F2", "number", True), Proposal("F4", "numeric", True)])
    fb = compute_failure_escalation_targets(["F2", "F3"], ["F2", "F4"])
    print("C4-B (bounded omits F4 -> fallback):    applied=", r3.applied, "blocked=", r3.blocked, "fallback_targets=", fb)


def main():
    ap = argparse.ArgumentParser(description="org-authority-bench unified CLI")
    ap.add_argument("command", choices=["verify", "replay", "gate-demo"])
    args = ap.parse_args()
    {"verify": cmd_verify, "replay": cmd_replay, "gate-demo": cmd_gate_demo}[args.command]()


if __name__ == "__main__":
    main()
