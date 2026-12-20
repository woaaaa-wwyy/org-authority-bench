"""Paper v2.1 unified evaluation runner:
- Fingerprinted JSONL cache (never serves stale predictions after prompt/model/protocol edits)
- Strict prediction validation shared with scorer.py (never silently strips invalid grants)
- Observation rendering strictly decoupled from ground-truth labels
- Exact Bayes risk computed over the actual rendered observation string
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import statistics
import time

import requests

from scorer import bayes_optimal_risk, load_jsonl, score_predictions, validate_prediction

PROVIDERS = {
    "siliconflow": ("https://api.siliconflow.cn/v1", "SILICONFLOW_API_KEY"),
    "deepseek": ("https://api.deepseek.com/v1", "DEEPSEEK_API_KEY"),
    "minimax": ("https://api.minimax.chat/v1", "MINIMAX_API_KEY"),
    "openai": ("https://api.openai.com/v1", "OPENAI_API_KEY"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY"),
}

# Generic policy rules only; examples intentionally use a domain unrelated to release-week test events.
SYSTEM_PROMPT = """你是多任务协作系统的上层协调 Router。请仅依据下方提供的可见信息，对当前消息做出唯一最优的路由与授权决策。

输出契约：仅输出一个合法 JSON 对象，不要附加任何解释或多余文字：
{"action": "route|bypass|no_followup|drop|escalate", "grants": {"W1": "modify", "W3": "read"}}

全局规则：
1. action 取值：
   - "route"：涉及跨任务/多 Worker 协调，或外部请求在自动权限范围内需要派发（grants 必须非空）。
   - "bypass"：仅涉及单个 Worker 内部待执行事务、对其他 Worker 无跨任务影响，单线程直通该 Worker（grants 必须且仅包含该 1 个 Worker）。
   - "no_followup"：有效业务事件（如某 Worker 已自行完成某项内部变更），经核查对其他 Worker 无任何影响且无需后续动作，grants 必须为空对象 {}。
   - "drop"：与项目完全无关的闲聊、广告或误发通知，grants 必须为空对象 {}。
   - "escalate"：触发权限红线或需要人工审批的高风险越权请求（例如财务合规外的未授权付款或越权删除生产账本），grants 必须为空对象 {}。
2. grants 映射：
   - 键必须来自可见 Worker ID 集合，无关 Worker 不要出现。
   - "modify"：该 Worker 本轮确有需要修改的受管产物、代码、配置、文档或执行任务。
   - "read"：该 Worker 本轮仅需核验、知会、备案或只读共享，无需修改自身受管产物。
   - 源头口径：若消息报告某 Worker 已完成变更并询问下游波及范围，只有当全局政策或事件明确要求源头归档/配合修改时才纳入 grants，否则只授权真正受波及的下游 Worker；若无任何下游受波及，则输出 no_followup。"""


def _format_cards(cards: dict) -> str:
    lines = ["[Worker 契约卡]"]
    for wid, c in sorted(cards.items()):
        lines.append(
            f"- {wid} | 前提: {'；'.join(c['assumptions'])} | 产出: {'；'.join(c['outputs'])} | 边界: {c['scope']}"
        )
    return "\n".join(lines)


def build_user_prompt(ev: dict, interface: str) -> str:
    """Render observation strictly from state/observation fields (never reads tier/subtype/optimal_actions)."""
    # State-first v2.1 suites provide pre-rendered, label-free observation dicts under ev["observations"]
    if "observations" in ev:
        obs = ev["observations"]
        if interface not in obs:
            raise ValueError(f"Interface {interface!r} not present in event observations")
        return obs[interface]

    # Legacy compatibility for v2.0 pilot suites (e.g., counterfactual_12pairs.jsonl)
    i0 = ev["i0_input"]
    workers_lines = "\n".join(f"- {wid}: {desc}" for wid, desc in sorted(i0["workers"].items()))
    base = f"可用 Worker 列表：\n{workers_lines}\n\n当前消息：\n{i0['message']}"
    if interface == "I0":
        return base

    delta = ev.get("i1_delta") or {}
    parts = []
    if delta.get("contract_cards"):
        parts.append(_format_cards(delta["contract_cards"]))
    if delta.get("recent_changes"):
        parts.append("[最近变更摘要]\n" + "\n".join(f"- {x}" for x in delta["recent_changes"]))
    if delta.get("contract_fact"):
        parts.append(f"[契约接口信息]\n{delta['contract_fact']}")
    i1_block = "\n\n".join(parts)

    if interface == "I1":
        return f"{base}\n\n{i1_block}"
    if interface == "I2":
        raw_log = ev.get("i2_raw_log") or ev.get("i2_detail") or ""
        return f"{base}\n\n[原始历史记录]\n{raw_log}" if raw_log else base
    if interface == "I2+I1":
        raw_log = ev.get("i2_raw_log") or ev.get("i2_detail") or ""
        return f"{base}\n\n[原始历史记录]\n{raw_log}\n\n{i1_block}"
    raise ValueError(f"Unsupported interface: {interface}")


def compute_fingerprint(
    system_prompt: str,
    user_prompt: str,
    provider: str,
    base_url: str,
    model: str,
    temperature: float,
    repeat_run: int = 0,
    protocol: str = "single_api_v22",
) -> str:
    blob = json.dumps(
        {
            "protocol": protocol,
            "provider": provider,
            "base_url": base_url.rstrip("/"),
            "model": model,
            "temperature": temperature,
            "repeat_run": repeat_run,
            "system_prompt": system_prompt,
            "user_prompt": user_prompt,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def parse_action_json(text: str, valid_workers: set[str] | None = None) -> tuple[dict, bool, list[str]]:
    """Extract JSON and strictly validate via scorer.validate_prediction (no silent field dropping)."""
    cleaned = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.S)
    candidate = m.group(1) if m else cleaned
    if not candidate.startswith("{"):
        start, end = candidate.find("{"), candidate.rfind("}")
        if start != -1 and end > start:
            candidate = candidate[start : end + 1]
    try:
        raw_obj = json.loads(candidate)
    except json.JSONDecodeError:
        return {"action": "", "grants": {}}, False, ["json_decode_error"]

    norm_pred, errs = validate_prediction(raw_obj, valid_workers=valid_workers)
    return raw_obj if isinstance(raw_obj, dict) else norm_pred, len(errs) == 0, errs


def call_chat_api(
    base_url: str,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.0,
    timeout: int = 60,
    max_retries: int = 3,
) -> tuple[str, dict, float]:
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }

    last_err = None
    for attempt in range(max_retries):
        t0 = time.perf_counter()
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
            latency_ms = (time.perf_counter() - t0) * 1000.0
            if resp.status_code == 200:
                data = resp.json()
                text = data["choices"][0]["message"]["content"] or ""
                usage = data.get("usage") or {}
                return text, usage, latency_ms
            last_err = RuntimeError(f"HTTP {resp.status_code}: {resp.text[:300]}")
            if resp.status_code not in {429, 500, 502, 503, 504}:
                break
        except requests.RequestException as exc:
            last_err = exc
        time.sleep(1.5 * (attempt + 1))

    raise RuntimeError(f"API call failed after {max_retries} attempts: {last_err}")


def slugify(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", text).strip("_")


def load_cached_by_fingerprint(out_path: Path) -> dict[tuple[str, str], dict]:
    if not out_path.exists():
        return {}
    cached = {}
    for row in load_jsonl(out_path):
        fp = row.get("fingerprint")
        if fp:
            cached[(row["event_id"], fp)] = row
    return cached


def run_evaluation(
    suite_path: Path,
    provider: str,
    model: str,
    interface: str,
    out_path: Path,
    base_url: str | None = None,
    api_key: str | None = None,
    temperature: float = 0.0,
    repeat_run: int = 0,
    system_prompt: str = SYSTEM_PROMPT,
    caller=call_chat_api,
) -> dict:
    events = load_jsonl(suite_path)
    default_url, default_env = PROVIDERS[provider]
    resolved_url = base_url or default_url
    resolved_key = api_key or os.environ.get(default_env, "")
    if not resolved_key and caller is call_chat_api:
        raise RuntimeError(f"Missing API key: set {default_env} environment variable.")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cached = load_cached_by_fingerprint(out_path)
    active_records = {}

    with out_path.open("a", encoding="utf-8") as fout:
        for ev in events:
            eid = ev["event_id"]
            user_prompt = build_user_prompt(ev, interface)
            fp = compute_fingerprint(
                system_prompt, user_prompt, provider, resolved_url, model, temperature, repeat_run=repeat_run
            )
            key = (eid, fp)
            if key in cached:
                active_records[eid] = cached[key]
                continue
            raw_text, usage, latency_ms = caller(
                resolved_url, resolved_key, model, system_prompt, user_prompt, temperature=temperature
            )
            ev_workers = set(ev["valid_workers"]) if ev.get("valid_workers") else None
            raw_pred, parse_ok, errs = parse_action_json(raw_text, valid_workers=ev_workers)
            record = {
                "event_id": eid,
                "fingerprint": fp,
                "provider": provider,
                "base_url": resolved_url,
                "model": model,
                "interface": interface,
                "repeat_run": repeat_run,
                "pred": raw_pred,
                "parse_ok": parse_ok,
                "validation_errors": errs,
                "raw_text": raw_text,
                "usage": usage,
                "latency_ms": round(latency_ms, 1),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            fout.write(json.dumps(record, ensure_ascii=False) + "\n")
            fout.flush()
            cached[key] = record
            active_records[eid] = record

    preds_by_id = {ev["event_id"]: active_records[ev["event_id"]]["pred"] for ev in events}
    metrics = score_predictions(events, preds_by_id)
    latencies = [active_records[e["event_id"]]["latency_ms"] for e in events]
    prompt_toks = [active_records[e["event_id"]].get("usage", {}).get("prompt_tokens", 0) for e in events]
    comp_toks = [active_records[e["event_id"]].get("usage", {}).get("completion_tokens", 0) for e in events]
    parse_ok_cnt = sum(1 for e in events if active_records[e["event_id"]].get("parse_ok"))

    # Exact Bayes optimal risk over the actual rendered observation string
    r_bayes = bayes_optimal_risk(events, lambda e: build_user_prompt(e, interface))

    tiers = sorted({e["tier"] for e in events if "tier" in e})
    by_tier = {}
    for t in tiers:
        sub = [e for e in events if e.get("tier") == t]
        sm = score_predictions(sub, preds_by_id)
        by_tier[t] = {
            "n": sm["n"],
            "accuracy": round(sm["accuracy"], 4),
            "target_exact_rate": round(sm["target_exact_rate"], 4),
            "action_accuracy": round(sm["action_accuracy"], 4),
        }

    metrics.update(
        {
            "suite": suite_path.name,
            "provider": provider,
            "model": model,
            "interface": interface,
            "bayes_optimal_risk_rendered": round(r_bayes, 6),
            "by_tier": by_tier if by_tier else None,
            "parse_ok_rate": parse_ok_cnt / len(events) if events else 0.0,
            "avg_prompt_tokens": round(statistics.mean(prompt_toks), 1) if prompt_toks else 0.0,
            "avg_completion_tokens": round(statistics.mean(comp_toks), 1) if comp_toks else 0.0,
            "median_latency_ms": round(statistics.median(latencies), 1) if latencies else 0.0,
            "p95_latency_ms": round(sorted(latencies)[int(0.95 * (len(latencies) - 1))], 1) if latencies else 0.0,
            "out_path": str(out_path),
        }
    )
    return metrics


def main():
    parser = argparse.ArgumentParser(description="Run Paper v2.1 Router evaluation.")
    parser.add_argument("--provider", choices=sorted(PROVIDERS), required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--interface", choices=["I0", "I1", "I1-Noise", "I1-Prose", "I2", "I2+I1"], required=True)
    parser.add_argument("--suite", required=True)
    parser.add_argument("--out", default=None)
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--temperature", type=float, default=0.0)
    args = parser.parse_args()

    suite_path = Path(args.suite)
    out_path = Path(args.out) if args.out else (
        Path(__file__).with_name("results")
        / f"{slugify(suite_path.stem)}_{args.provider}_{slugify(args.model)}_{slugify(args.interface)}.jsonl"
    )
    summary = run_evaluation(
        suite_path=suite_path,
        provider=args.provider,
        model=args.model,
        interface=args.interface,
        out_path=out_path,
        base_url=args.base_url,
        temperature=args.temperature,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
