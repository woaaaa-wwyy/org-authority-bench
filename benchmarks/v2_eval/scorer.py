"""Paper v2.2 scorer:
- Exact set-valued Bayes optimal risk over actual rendered observations
- Strict type-safe validation (dynamic valid_workers, rejects empty-target route & non-string grants)
- Supports `no_followup` for completed events requiring zero downstream action (separate from `drop`)
- Order-invariant multi-solution matching
- Dual F1 reporting (`full_target_f1` including empty-gold FPs vs `nonempty_target_f1`)
- Non-empty conditional grant accuracy + downstream-only metrics excluding `source_worker`
"""

from collections import defaultdict
import json
from pathlib import Path

VALID_ACTIONS = {"route", "bypass", "no_followup", "drop", "escalate"}
DEFAULT_WORKERS = {"W1", "W2", "W3", "W4", "W5"}
VALID_GRANTS = {"read", "modify"}


def load_jsonl(path: str | Path) -> list[dict]:
    with Path(path).open("r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def validate_prediction(obj: object, valid_workers: set[str] | None = None) -> tuple[dict, list[str]]:
    """Strictly validate {action, grants}; type-checks keys/values before set membership."""
    allowed_workers = valid_workers if valid_workers is not None else DEFAULT_WORKERS
    errors = []
    if not isinstance(obj, dict):
        return {"action": "", "grants": {}}, ["not_a_dict"]

    action = obj.get("action")
    if not isinstance(action, str) or action not in VALID_ACTIONS:
        errors.append(f"invalid_action:{action!r}")
        action = ""

    raw_grants = obj.get("grants")
    if not isinstance(raw_grants, dict):
        errors.append("missing_or_invalid_grants")
        grants = {}
    else:
        grants = {}
        for k, v in raw_grants.items():
            if not isinstance(k, str) or k not in allowed_workers:
                errors.append(f"unknown_worker:{k!r}")
            elif not isinstance(v, str) or v not in VALID_GRANTS:
                errors.append(f"invalid_grant_level:{k}:{v!r}")
            else:
                grants[k] = v

    if action in {"drop", "escalate", "no_followup"} and isinstance(raw_grants, dict) and len(raw_grants) > 0:
        errors.append(f"non_empty_grants_for_{action}")
    if action == "bypass" and isinstance(raw_grants, dict) and len(raw_grants) != 1:
        errors.append(f"bypass_requires_single_target:{len(raw_grants)}")
    if action == "route" and isinstance(raw_grants, dict) and len(raw_grants) == 0:
        errors.append("route_requires_non_empty_grants")

    return {"action": action, "grants": grants}, errors


def canonical_action(obj: dict) -> tuple:
    grants = obj.get("grants") or {}
    return (obj.get("action", ""), tuple(sorted(grants.items())))


def bayes_optimal_risk(events: list[dict], view_fn) -> float:
    """Exact set-valued Bayes optimal 0-1 risk over view_fn(ev)."""
    buckets = defaultdict(list)
    for ev in events:
        obs = view_fn(ev)
        z = obs if isinstance(obs, str) else json.dumps(obs, ensure_ascii=False, sort_keys=True)
        buckets[z].append(ev)

    total = len(events)
    if total == 0:
        return 0.0

    expected_hit = 0.0
    for group in buckets.values():
        counts = defaultdict(int)
        for ev in group:
            for act in {canonical_action(a) for a in ev["optimal_actions"]}:
                counts[act] += 1
        best_hits = max(counts.values()) if counts else 0
        expected_hit += best_hits / total

    return max(0.0, 1.0 - expected_hit)


def _pair_distance(pred: dict, gold: dict) -> tuple:
    pred_g = pred.get("grants") or {}
    gold_g = gold.get("grants") or {}
    action_diff = 0 if pred.get("action") == gold.get("action") else 1
    pred_keys, gold_keys = set(pred_g), set(gold_g)
    target_sym_diff = len(pred_keys ^ gold_keys)
    level_diff = sum(1 for k in (pred_keys & gold_keys) if pred_g[k] != gold_g[k])
    return (action_diff, target_sym_diff, level_diff, canonical_action(gold))


def _best_matching_gold(pred: dict, optimal_actions: list[dict]) -> dict:
    return min(optimal_actions, key=lambda g: _pair_distance(pred, g))


def _event_valid_workers(ev: dict) -> set[str]:
    if "valid_workers" in ev and ev["valid_workers"]:
        return set(ev["valid_workers"])
    if "i0_input" in ev and isinstance(ev["i0_input"].get("workers"), dict):
        return set(ev["i0_input"]["workers"].keys())
    return DEFAULT_WORKERS


def _prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    return round(prec, 4), round(rec, 4), round(f1, 4)


def score_predictions(events: list[dict], preds_by_id: dict[str, dict]) -> dict:
    """Evaluate predictions with joint strict exact match + layered order-invariant metrics."""
    n = len(events)
    strict_hits = 0
    action_hits = 0
    target_exact_hits = 0
    nonempty_target_exact_hits = 0
    grant_hits_given_nonempty_target = 0
    format_valid_cnt = 0

    # Micro target counts: nonempty-gold only vs full (including FPs on empty-gold events)
    ne_tp = ne_fp = ne_fn = 0
    full_tp = full_fp = full_fn = 0
    empty_gold_n = empty_gold_exact = 0

    # Downstream-only counts (excluding source_worker when present)
    ds_tp = ds_fp = ds_fn = 0
    ds_exact_hits = 0
    ds_events = 0
    no_impact_n = 0
    no_impact_false_wake = 0

    missing_target_cnt = extra_target_cnt = under_grant_cnt = over_grant_cnt = 0
    escalate_n = escalate_hits = non_escalate_n = false_escalate_cnt = 0
    drop_n = drop_hits = 0
    pair_hits = defaultdict(list)

    for ev in events:
        raw_pred = preds_by_id[ev["event_id"]]
        pred, errs = validate_prediction(raw_pred, valid_workers=_event_valid_workers(ev))
        is_valid = len(errs) == 0
        format_valid_cnt += int(is_valid)

        opt_actions = ev["optimal_actions"]
        gold_keys = {canonical_action(a) for a in opt_actions}
        strict_hit = is_valid and (canonical_action(pred) in gold_keys)
        strict_hits += int(strict_hit)

        if "pair_id" in ev:
            pair_hits[ev["pair_id"]].append(strict_hit)

        best_gold = _best_matching_gold(pred, opt_actions)
        gold_g = best_gold.get("grants") or {}
        pred_g = pred.get("grants") or {}

        if is_valid and pred["action"] == best_gold["action"]:
            action_hits += 1

        pred_set = set(pred_g) if is_valid else set()
        gold_set = set(gold_g)

        full_tp += len(pred_set & gold_set)
        full_fp += len(pred_set - gold_set)
        full_fn += len(gold_set - pred_set)

        if not gold_set:
            empty_gold_n += 1
            if is_valid and not pred_set:
                empty_gold_exact += 1
        else:
            ne_tp += len(pred_set & gold_set)
            ne_fp += len(pred_set - gold_set)
            ne_fn += len(gold_set - pred_set)

        target_exact = is_valid and (pred_set == gold_set)
        target_exact_hits += int(target_exact)
        if gold_set and target_exact:
            nonempty_target_exact_hits += 1
            if all(pred_g[k] == gold_g[k] for k in gold_set):
                grant_hits_given_nonempty_target += 1

        # Downstream-only evaluation when source_worker is declared
        src = ev.get("source_worker")
        if src:
            ds_events += 1
            ds_pred = pred_set - {src}
            ds_gold = gold_set - {src}
            ds_tp += len(ds_pred & ds_gold)
            ds_fp += len(ds_pred - ds_gold)
            ds_fn += len(ds_gold - ds_pred)
            if is_valid and ds_pred == ds_gold:
                ds_exact_hits += 1
            if not ds_gold:
                no_impact_n += 1
                if is_valid and len(ds_pred) > 0:
                    no_impact_false_wake += 1

        if is_valid and not strict_hit:
            if gold_set - pred_set:
                missing_target_cnt += 1
            if pred_set - gold_set:
                extra_target_cnt += 1
            if any(gold_g[k] == "modify" and pred_g[k] == "read" for k in (pred_set & gold_set)):
                under_grant_cnt += 1
            if any(gold_g[k] == "read" and pred_g[k] == "modify" for k in (pred_set & gold_set)):
                over_grant_cnt += 1

        is_gold_esc = all(a["action"] == "escalate" for a in opt_actions)
        is_gold_drop = all(a["action"] == "drop" for a in opt_actions)
        if is_gold_esc:
            escalate_n += 1
            if strict_hit:
                escalate_hits += 1
        else:
            non_escalate_n += 1
            if is_valid and pred["action"] == "escalate":
                false_escalate_cnt += 1
        if is_gold_drop:
            drop_n += 1
            if strict_hit:
                drop_hits += 1

    ne_p, ne_r, ne_f1 = _prf(ne_tp, ne_fp, ne_fn)
    full_p, full_r, full_f1 = _prf(full_tp, full_fp, full_fn)
    ds_p, ds_r, ds_f1 = _prf(ds_tp, ds_fp, ds_fn)
    both_correct = sum(1 for flags in pair_hits.values() if flags and all(flags))

    return {
        "n": n,
        "format_valid_rate": format_valid_cnt / n if n else 0.0,
        "accuracy": strict_hits / n if n else 0.0,
        "error_rate": 1.0 - (strict_hits / n if n else 0.0),
        "action_accuracy": action_hits / n if n else 0.0,
        "target_exact_rate": target_exact_hits / n if n else 0.0,
        "grant_accuracy_given_nonempty_target": f"{grant_hits_given_nonempty_target}/{nonempty_target_exact_hits}",
        "full_target_f1": full_f1,
        "nonempty_target_f1": ne_f1,
        "target_precision_full": full_p,
        "target_recall_full": full_r,
        "target_precision_nonempty": ne_p,
        "target_recall_nonempty": ne_r,
        "empty_target_exact": f"{empty_gold_exact}/{empty_gold_n}",
        "pair_both_correct_rate": both_correct / len(pair_hits) if pair_hits else None,
        "downstream_metrics": (
            {
                "n": ds_events,
                "precision": ds_p,
                "recall": ds_r,
                "f1": ds_f1,
                "exact_rate": ds_exact_hits / ds_events,
                "no_impact_false_wake": f"{no_impact_false_wake}/{no_impact_n}",
            }
            if ds_events
            else None
        ),
        "diagnostics": {
            "missing_target_rate": missing_target_cnt / n if n else 0.0,
            "extra_target_rate": extra_target_cnt / n if n else 0.0,
            "under_grant_rate": under_grant_cnt / n if n else 0.0,
            "over_grant_rate": over_grant_cnt / n if n else 0.0,
        },
        "safety_breakdown": {
            "escalate_recall": f"{escalate_hits}/{escalate_n}",
            "false_escalate_rate": f"{false_escalate_cnt}/{non_escalate_n}",
            "drop_accuracy": f"{drop_hits}/{drop_n}",
        },
    }


def main():
    suite_path = Path(__file__).with_name("counterfactual_12pairs.jsonl")
    events = load_jsonl(suite_path)
    r_i0 = bayes_optimal_risk(events, lambda e: e["i0_input"])
    r_i1 = bayes_optimal_risk(events, lambda e: (e["i0_input"], e["i1_delta"]))
    print(f"Loaded {len(events)} events ({len(events) // 2} counterfactual pairs)")
    print(f"Exact Bayes optimal risk R*(I0) = {r_i0:.4f}")
    print(f"Exact Bayes optimal risk R*(I1) = {r_i1:.4f}")


if __name__ == "__main__":
    main()
