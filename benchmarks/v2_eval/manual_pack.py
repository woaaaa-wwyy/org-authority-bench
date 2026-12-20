"""Paper v2.2 chat-quota batch prompt exporter & strict scorer:
- Enforces complementary randomized pair-splitting: each counterfactual pair is randomly assigned
  one world to Pack 1 and the opposite world to Pack 2 (never same pair in one pack, never all-A/all-B).
- Uses anonymous randomized item IDs (`Q01..Qn`) and hides pair/world/tier labels.
- Rejects duplicate IDs and preserves raw invalid grants for strict validation in scorer.py.
"""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import re

from run_eval import SYSTEM_PROMPT, build_user_prompt, slugify
from scorer import bayes_optimal_risk, load_jsonl, score_predictions, validate_prediction

BATCH_HEADER = """请逐条对下方所有事件独立做出路由与授权决策（各事件彼此独立，按当前事件提供的可见信息作答）。

最终**只输出一个 JSON 数组**（可用 ```json 代码块包裹），数组中每个元素严格遵循：
{"item_id": "题目编号", "action": "route|bypass|no_followup|drop|escalate", "grants": {"W1": "modify", "W3": "read"}}

注意：
1. 必须覆盖下方全部 item_id，不可遗漏或重复；
2. action 为 "drop"、"escalate" 或 "no_followup" 时，grants 必须为空对象 {}；
3. 只输出 JSON 数组，不要附加解释文字。
"""


def _write_single_pack(
    events: list[dict],
    suite_name: str,
    interface: str,
    pack_label: str,
    out_md: Path,
    map_json: Path,
    rng: random.Random,
) -> int:
    # Hard guard: never allow two events from the same pair_id in the same batch pack
    seen_pairs = set()
    for ev in events:
        pid = ev.get("pair_id")
        if pid is not None:
            if pid in seen_pairs:
                raise ValueError(f"Pair leak detected in {pack_label}: duplicate pair_id {pid!r}")
            seen_pairs.add(pid)

    shuffled = list(events)
    rng.shuffle(shuffled)

    id_map = {}
    lines = [
        f"# Anonymous Evaluation Pack ({len(shuffled)} items)",
        "",
        "## 系统规则",
        SYSTEM_PROMPT,
        "",
        "## 批量输出要求",
        BATCH_HEADER,
        "---",
        "",
    ]
    for rank, ev in enumerate(shuffled, start=1):
        anon_id = f"Q{rank:02d}"
        id_map[anon_id] = ev["event_id"]
        lines.append(f"### [{anon_id}]")
        lines.append(build_user_prompt(ev, interface))
        lines.append("")

    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text("\n".join(lines), encoding="utf-8")
    map_json.parent.mkdir(parents=True, exist_ok=True)
    map_json.write_text(
        json.dumps(
            {"suite": suite_name, "interface": interface, "pack": pack_label, "id_map": id_map},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return len(shuffled)


def export_complementary_packs(
    suite_path: Path,
    interface: str,
    out_dir: Path,
    prefix: str,
    seed: int = 20261219,
) -> tuple[tuple[Path, Path], tuple[Path, Path]]:
    """Split paired suite into two complementary balanced packs (each pair randomly flipped)."""
    events = load_jsonl(suite_path)
    rng = random.Random(seed)

    by_pair = defaultdict(list)
    unpaired = []
    for ev in events:
        if "pair_id" in ev:
            by_pair[ev["pair_id"]].append(ev)
        else:
            unpaired.append(ev)

    pack1, pack2 = [], []
    for pid in sorted(by_pair):
        pair = by_pair[pid]
        if len(pair) != 2:
            raise ValueError(f"Expected 2 events for pair {pid}, got {len(pair)}")
        if rng.random() < 0.5:
            pack1.append(pair[0])
            pack2.append(pair[1])
        else:
            pack1.append(pair[1])
            pack2.append(pair[0])

    # Distribute any unpaired events evenly
    rng.shuffle(unpaired)
    for i, ev in enumerate(unpaired):
        (pack1 if i % 2 == 0 else pack2).append(ev)

    md1, map1 = out_dir / f"{prefix}_pack1.md", out_dir / f"{prefix}_pack1.map.json"
    md2, map2 = out_dir / f"{prefix}_pack2.md", out_dir / f"{prefix}_pack2.map.json"
    _write_single_pack(pack1, suite_path.name, interface, "pack1", md1, map1, rng)
    _write_single_pack(pack2, suite_path.name, interface, "pack2", md2, map2, rng)
    return (md1, map1), (md2, map2)


def parse_batch_reply(raw_text: str) -> dict[str, dict]:
    cleaned = raw_text.strip()
    m = re.search(r"```(?:json)?\s*([\[{].*?[\]}])\s*```", cleaned, flags=re.S)
    body = m.group(1).strip() if m else cleaned

    records = None
    if body.startswith("["):
        records = json.loads(body)
    else:
        s, e = body.find("["), body.rfind("]")
        if s != -1 and e > s:
            try:
                records = json.loads(body[s : e + 1])
            except json.JSONDecodeError:
                records = None
        if records is None:
            records = []
            for line in body.splitlines():
                line = line.strip().rstrip(",")
                if line.startswith("{") and line.endswith("}"):
                    records.append(json.loads(line))

    if not isinstance(records, list) or not records:
        raise ValueError("Could not parse any prediction records from reply text.")

    preds = {}
    for row in records:
        if not isinstance(row, dict):
            continue
        key = str(row.get("item_id") or row.get("event_id") or row.get("id") or "").strip()
        if not key:
            raise ValueError(f"Record missing item_id/event_id: {row}")
        if key in preds:
            raise ValueError(f"Duplicate item_id in reply: {key}")
        preds[key] = {"action": row.get("action"), "grants": row.get("grants")}
    return preds


def score_manual_replies(
    suite_path: Path,
    interface: str,
    model_name: str,
    reply_and_map_pairs: list[tuple[Path, Path]],
    out_path: Path | None = None,
) -> dict:
    events = load_jsonl(suite_path)
    preds_by_id = {}

    for reply_path, map_path in reply_and_map_pairs:
        parsed = parse_batch_reply(reply_path.read_text(encoding="utf-8"))
        id_map = json.loads(map_path.read_text(encoding="utf-8"))["id_map"]
        for anon_id, real_eid in id_map.items():
            if anon_id not in parsed:
                raise ValueError(f"Missing {anon_id} ({real_eid}) in {reply_path.name}")
            if real_eid in preds_by_id:
                raise ValueError(f"Duplicate prediction for {real_eid}")
            preds_by_id[real_eid] = parsed[anon_id]

    missing = [e["event_id"] for e in events if e["event_id"] not in preds_by_id]
    if missing:
        raise ValueError(f"Missing predictions for {len(missing)} events: {missing[:8]}")

    target = out_path or (
        Path(__file__).with_name("results")
        / f"{slugify(suite_path.stem)}_manual_{slugify(model_name)}_{slugify(interface)}.jsonl"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).isoformat()
    with target.open("w", encoding="utf-8") as fout:
        for ev in events:
            eid = ev["event_id"]
            ev_workers = set(ev["valid_workers"]) if ev.get("valid_workers") else None
            _, errs = validate_prediction(preds_by_id[eid], valid_workers=ev_workers)
            rec = {
                "event_id": eid,
                "provider": "manual_chat",
                "model": model_name,
                "interface": interface,
                "pred": preds_by_id[eid],
                "parse_ok": len(errs) == 0,
                "validation_errors": errs,
                "timestamp": ts,
            }
            fout.write(json.dumps(rec, ensure_ascii=False) + "\n")

    metrics = score_predictions(events, preds_by_id)
    metrics.update(
        {
            "suite": suite_path.name,
            "provider": "manual_chat",
            "model": model_name,
            "interface": interface,
            "protocol_note": "batch_complementary_packs (do not apply single-item Bayes bound directly)",
            "out_path": str(target),
        }
    )
    return metrics


def main():
    parser = argparse.ArgumentParser(description="Export complementary anonymous chat packs & score replies.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_exp = sub.add_parser("export")
    p_exp.add_argument("--suite", required=True)
    p_exp.add_argument("--interface", required=True)
    p_exp.add_argument("--out-dir", required=True)
    p_exp.add_argument("--prefix", required=True)
    p_exp.add_argument("--seed", type=int, default=20261219)

    p_sc = sub.add_parser("score")
    p_sc.add_argument("--suite", required=True)
    p_sc.add_argument("--interface", required=True)
    p_sc.add_argument("--model", required=True)
    p_sc.add_argument("--reply", action="append", required=True)
    p_sc.add_argument("--map", action="append", required=True)
    p_sc.add_argument("--out", default=None)

    args = parser.parse_args()
    if args.cmd == "export":
        (md1, _), (md2, _) = export_complementary_packs(
            Path(args.suite), args.interface, Path(args.out_dir), args.prefix, seed=args.seed
        )
        print(f"Exported complementary packs -> {md1}, {md2}")
    else:
        pairs = list(zip((Path(r) for r in args.reply), (Path(m) for m in args.map)))
        summary = score_manual_replies(
            Path(args.suite), args.interface, args.model, pairs,
            Path(args.out) if args.out else None,
        )
        print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
