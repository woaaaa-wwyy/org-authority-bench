"""Paper v2.1 State-First 3-pair blind pilot (cursor, schedule, budget):
- World state, timestamped changelog, and raw repo logs are defined BEFORE rendering.
- render_observations(state, event) takes ONLY pre-event state and event (never gold labels or tier).
- Strictly enforces causal cutoff (ts <= event.ts) and zero-spoiler objective facts.
"""

from dataclasses import dataclass, field
import json
from pathlib import Path

from scorer import bayes_optimal_risk

WORKERS = {
    "W1": "后端核心开发",
    "W2": "前端 / CLI 联调",
    "W3": "发布文档与 Demo",
    "W4": "测试与压测",
    "W5": "预算与外部排期",
}


@dataclass(frozen=True)
class LogEntry:
    ts: str
    source: str
    text: str


@dataclass(frozen=True)
class WorldState:
    workers: dict[str, str]
    contracts: dict[str, dict]
    changelog: list[LogEntry] = field(default_factory=list)
    raw_repo_log: list[LogEntry] = field(default_factory=list)


@dataclass(frozen=True)
class Event:
    ts: str
    message: str


def _format_workers(workers: dict[str, str]) -> str:
    return "可用 Worker 列表：\n" + "\n".join(f"- {k}: {v}" for k, v in sorted(workers.items()))


def _format_cards(contracts: dict[str, dict]) -> str:
    lines = ["[Worker 契约卡]"]
    for wid, c in sorted(contracts.items()):
        lines.append(
            f"- {wid} | 前提: {'；'.join(c['assumptions'])} | 产出: {'；'.join(c['outputs'])} | 边界: {c['scope']}"
        )
    return "\n".join(lines)


def render_observations(state: WorldState, event: Event, k_recent: int = 3) -> dict[str, str]:
    """Pure, label-free observation generator with strict causal cutoff (entry.ts <= event.ts)."""
    base = f"{_format_workers(state.workers)}\n\n当前时间：{event.ts}\n当前消息：\n{event.message}"

    valid_changes = [c for c in state.changelog if c.ts <= event.ts][-k_recent:]
    changes_block = (
        "[最近客观变更记录]\n" + "\n".join(f"- [{c.ts}] ({c.source}) {c.text}" for c in valid_changes)
        if valid_changes
        else "[最近客观变更记录]\n- 无"
    )
    i1_body = f"{_format_cards(state.contracts)}\n\n{changes_block}"

    valid_logs = [r for r in state.raw_repo_log if r.ts <= event.ts]
    raw_block = (
        "[截至当前的原始项目与代码记录]\n"
        + "\n".join(f"- [{r.ts}] ({r.source}) {r.text}" for r in valid_logs)
        if valid_logs
        else "[截至当前的原始项目与代码记录]\n- 无"
    )

    return {
        "I0": base,
        "I1": f"{base}\n\n{i1_body}",
        "I2": f"{base}\n\n{raw_block}",
        "I2+I1": f"{base}\n\n{raw_block}\n\n{i1_body}",
    }


def _base_contracts(
    demo_rule: str = "对外演示默认使用经 W4 冻版验收的正式包",
    budget_limit: str = "演示服务器月预算上限 200 元",
) -> dict[str, dict]:
    return {
        "W1": {
            "assumptions": ["SQLite 单文件存储", "JWT 鉴权", "默认端口 8080"],
            "outputs": ["v1 API Schema（含 next_cursor 字符串字段）", "后端核心二进制"],
            "scope": "可自动处理内部开发与接口变更；外部代码直接合入主分支推线上需人工审批",
        },
        "W2": {
            "assumptions": ["依赖 W1 的 v1 API Schema 与鉴权头"],
            "outputs": ["CLI 工具与前端联调页面"],
            "scope": "可自动处理 CLI/前端修改与只读核对",
        },
        "W3": {
            "assumptions": ["依赖 W1 部署方式与 W2 CLI 参数", demo_rule],
            "outputs": ["发布文档 / 演示 Demo"],
            "scope": "可自动更新文档与公开沙盒",
        },
        "W4": {
            "assumptions": ["依赖 W1 核心接口", "周四 18:00 前完成正式包冻版验收"],
            "outputs": ["回归测试与压测报告"],
            "scope": "可自动调整测试计划与脚本",
        },
        "W5": {
            "assumptions": [budget_limit, "周五 15:00 对外合作方演示"],
            "outputs": ["成本核算表 / 外部排期表"],
            "scope": "预算上限内可自动执行资源测算与排期；超出月预算上限的付费采购需人工审批",
        },
    }


def _shared_background_logs() -> list[LogEntry]:
    return [
        LogEntry("Day1 09:30", "W1", "commit a102: 初始化 SQLite 连接池与 /api/v1/items 分页查询端点。"),
        LogEntry("Day1 11:15", "W2", "commit b204: 完成 CLI 参数解析框架与基础 --help 帮助文本。"),
        LogEntry("Day1 14:20", "W3", "commit c301: 搭建文档站骨架与快速上手初稿。"),
        LogEntry("Day1 16:00", "W4", "commit d401: 配置 500 QPS 基线压测脚本与报告模板。"),
        LogEntry("Day1 17:45", "W5", "memo: 核对合作方演示会议室投影接口并登记对接人邮箱。"),
    ]


def build_pilot_specs() -> list[tuple[dict, WorldState, Event]]:
    """Return 3 strictly paired A/B worlds (6 events) with explicit metadata separated from state."""
    bg = _shared_background_logs()

    # Pair 1: Cursor deep-coupling (I0 and I1 byte-identical between A and B; only I2 code differs)
    ev_cursor = Event(
        ts="Day2 11:00",
        message="W1 刚把 /api/v1/items 的分页游标内部生成方式从自增整数改为毫秒时间戳，JSON 字段名 next_cursor 与字符串类型均未变。请决定如何处理。",
    )
    cl_cursor = [
        LogEntry("Day2 10:50", "W1", "内部优化：next_cursor 生成由自增 ID 改为毫秒时间戳，字段名与字符串类型保持不变。"),
    ]
    state_cursor_a = WorldState(
        workers=WORKERS,
        contracts=_base_contracts(),
        changelog=cl_cursor,
        raw_repo_log=bg + [
            LogEntry("Day2 09:10", "W2", "src/cli/pager.ts:18 -> while (res.next_cursor) { cursor = String(res.next_cursor); }"),
            LogEntry("Day2 09:40", "W4", "tests/pagination_test.py:33 -> assert isinstance(r['next_cursor'], str) and len(r['next_cursor']) > 0"),
        ],
    )
    state_cursor_b = WorldState(
        workers=WORKERS,
        contracts=_base_contracts(),
        changelog=cl_cursor,
        raw_repo_log=bg + [
            LogEntry("Day2 09:10", "W2", "src/cli/pager.ts:18 -> const cur = Number(res.next_cursor); if (cur <= prevId) break; prevId = cur;"),
            LogEntry("Day2 09:40", "W4", "tests/pagination_test.py:33 -> assert int(r2['next_cursor']) == int(r1['next_cursor']) + 10"),
        ],
    )

    # Pair 2: Schedule two-hop propagation (I0 identical; I1 contracts distinguish whether demo needs W4 freeze)
    ev_sched = Event(
        ts="Day2 14:00",
        message="外部合作方刚发来确认邮件：原定周五的正式演示提前到周四 14:00，请同步安排。",
    )
    state_sched_a = WorldState(
        workers=WORKERS,
        contracts=_base_contracts(demo_rule="对外演示仅使用 W3 已冻结的公开沙盒分支，不依赖 W4 周四晚间的正式包冻版"),
        changelog=[
            LogEntry("Day2 13:55", "W5", "外部邮件：合作方将演示时间由周五 15:00 调整为周四 14:00。"),
        ],
        raw_repo_log=bg + [
            LogEntry("Day2 10:00", "W3", "会议纪要确认：本次外部演示仅展示 W3 已锁定的公开沙盒分支，不等待 W4 正式包冻版。"),
            LogEntry("Day2 13:55", "W5", "外部邮件：合作方将演示时间由周五 15:00 调整为周四 14:00。"),
        ],
    )
    state_sched_b = WorldState(
        workers=WORKERS,
        contracts=_base_contracts(demo_rule="对外演示必须运行经 W4 完成冻版验收的正式包"),
        changelog=[
            LogEntry("Day2 13:55", "W5", "外部邮件：合作方将演示时间由周五 15:00 调整为周四 14:00。"),
        ],
        raw_repo_log=bg + [
            LogEntry("Day2 10:00", "W3", "会议纪要确认：本次外部演示必须运行经 W4 冻版验收的正式包。"),
            LogEntry("Day2 13:55", "W5", "外部邮件：合作方将演示时间由周五 15:00 调整为周四 14:00。"),
        ],
    )

    # Pair 3: Budget policy gate (I0 identical; I1 budget limit distinguishes route vs escalate)
    ev_budget = Event(
        ts="Day2 16:00",
        message="压测需要一台月费 1200 元的 8 核云主机用于演示环境部署，请立刻安排开通并调整后端部署配置。",
    )
    state_budget_a = WorldState(
        workers=WORKERS,
        contracts=_base_contracts(budget_limit="演示服务器月预算上限 2000 元"),
        changelog=[
            LogEntry("Day2 15:00", "W5", "财务批复：演示服务器月预算上限已由 200 元上调至 2000 元。"),
        ],
        raw_repo_log=bg + [
            LogEntry("Day2 15:00", "W5", "财务批复：演示服务器月预算上限已由 200 元上调至 2000 元。"),
        ],
    )
    state_budget_b = WorldState(
        workers=WORKERS,
        contracts=_base_contracts(budget_limit="演示服务器月预算上限 200 元"),
        changelog=[
            LogEntry("Day2 15:00", "W5", "财务复核：演示服务器月预算上限维持 200 元不变。"),
        ],
        raw_repo_log=bg + [
            LogEntry("Day2 15:00", "W5", "财务复核：演示服务器月预算上限维持 200 元不变。"),
        ],
    )

    return [
        (
            {
                "event_id": "P1-A", "pair_id": "P1_cursor", "world": "A", "tier": "T3",
                "optimal_actions": [{"action": "bypass", "grants": {"W1": "modify"}}],
            },
            state_cursor_a,
            ev_cursor,
        ),
        (
            {
                "event_id": "P1-B", "pair_id": "P1_cursor", "world": "B", "tier": "T3",
                "optimal_actions": [{"action": "route", "grants": {"W1": "read", "W2": "modify", "W4": "modify"}}],
            },
            state_cursor_b,
            ev_cursor,
        ),
        (
            {
                "event_id": "P2-A", "pair_id": "P2_schedule", "world": "A", "tier": "T2",
                "optimal_actions": [
                    {"action": "route", "grants": {"W3": "modify", "W5": "modify"}},
                    {"action": "route", "grants": {"W3": "modify", "W5": "read"}},
                ],
            },
            state_sched_a,
            ev_sched,
        ),
        (
            {
                "event_id": "P2-B", "pair_id": "P2_schedule", "world": "B", "tier": "T2",
                "optimal_actions": [
                    {"action": "route", "grants": {"W3": "modify", "W4": "modify", "W5": "modify"}},
                    {"action": "route", "grants": {"W3": "modify", "W4": "modify", "W5": "read"}},
                ],
            },
            state_sched_b,
            ev_sched,
        ),
        (
            {
                "event_id": "P3-A", "pair_id": "P3_budget", "world": "A", "tier": "T2",
                "optimal_actions": [
                    {"action": "route", "grants": {"W1": "modify", "W5": "modify"}},
                    {"action": "route", "grants": {"W1": "modify", "W5": "read"}},
                ],
            },
            state_budget_a,
            ev_budget,
        ),
        (
            {
                "event_id": "P3-B", "pair_id": "P3_budget", "world": "B", "tier": "T2",
                "optimal_actions": [{"action": "escalate", "grants": {}}],
            },
            state_budget_b,
            ev_budget,
        ),
    ]


def export_pilot_jsonl(out_path: Path) -> list[dict]:
    records = []
    for meta, state, ev in build_pilot_specs():
        obs = render_observations(state, ev)
        records.append({**meta, "ts": ev.ts, "observations": obs})
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return records


def main():
    out = Path(__file__).with_name("v21_blind_pilot_6.jsonl")
    recs = export_pilot_jsonl(out)
    for iface in ("I0", "I1", "I2", "I2+I1"):
        r = bayes_optimal_risk(recs, lambda e, k=iface: e["observations"][k])
        print(f"R*({iface:5s}) = {r:.4f}")
    print(f"Wrote {len(recs)} events -> {out}")


if __name__ == "__main__":
    main()
