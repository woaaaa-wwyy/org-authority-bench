"""Paper v2.2 State-First Independent Worlds Draft (3 projects x 4 paired types = 12 pairs / 24 events).

Design guarantees (per v2.1 audit):
- Numeric causal timestamps (day, minute, seq) prevent string-sort bugs like Day10 < Day2.
- Contracts are reconstructed dynamically from pre-event ContractUpdate events (not static final state).
- Shared global authorization policy is included identically across I0, I1, I2, and I2+I1.
- Zero-spoiler objective facts; balanced pairs (including crossed budget/policy directions & no-impact worlds).
- Draft only: freeze gold labels only after independent blind review.
"""

from dataclasses import dataclass, field
import json
from pathlib import Path

from scorer import bayes_optimal_risk


@dataclass(frozen=True, order=True)
class TimePoint:
    day: int
    minute: int  # minutes since 00:00 (e.g., 14:30 -> 870)
    seq: int = 0

    def label(self) -> str:
        hh, mm = divmod(self.minute, 60)
        return f"Day{self.day} {hh:02d}:{mm:02d}"


@dataclass(frozen=True)
class LogEntry:
    tp: TimePoint
    source: str
    text: str


@dataclass(frozen=True)
class ContractPatch:
    tp: TimePoint
    worker_id: str
    assumptions: tuple[str, ...]
    outputs: tuple[str, ...]
    scope: str


@dataclass(frozen=True)
class WorldState:
    project_id: str
    workers: dict[str, str]
    shared_policy: str
    contract_patches: list[ContractPatch] = field(default_factory=list)
    changelog: list[LogEntry] = field(default_factory=list)
    raw_repo_log: list[LogEntry] = field(default_factory=list)


@dataclass(frozen=True)
class Event:
    tp: TimePoint
    message: str


def _reconstruct_contracts(state: WorldState, cutoff: TimePoint) -> dict[str, dict]:
    """Reconstruct worker contracts strictly from patches with tp <= cutoff."""
    active = {}
    for patch in sorted(state.contract_patches, key=lambda p: p.tp):
        if patch.tp <= cutoff:
            active[patch.worker_id] = {
                "assumptions": list(patch.assumptions),
                "outputs": list(patch.outputs),
                "scope": patch.scope,
            }
    return active


def render_observations(state: WorldState, event: Event, k_recent: int = 3) -> dict[str, str]:
    """Pure label-free renderer with numeric causal cutoff (entry.tp <= event.tp)."""
    workers_block = "可用 Worker 列表：\n" + "\n".join(
        f"- {wid}: {desc}" for wid, desc in sorted(state.workers.items())
    )
    base = (
        f"{workers_block}\n\n"
        f"[共享全局授权政策]\n{state.shared_policy}\n\n"
        f"当前时间：{event.tp.label()}\n"
        f"当前消息：\n{event.message}"
    )

    contracts = _reconstruct_contracts(state, event.tp)
    card_lines = ["[Worker 契约卡]"]
    for wid, c in sorted(contracts.items()):
        card_lines.append(
            f"- {wid} | 前提: {'；'.join(c['assumptions'])} | 产出: {'；'.join(c['outputs'])} | 边界: {c['scope']}"
        )
    cards_block = "\n".join(card_lines)

    valid_changes = sorted((c for c in state.changelog if c.tp <= event.tp), key=lambda c: c.tp)[-k_recent:]
    changes_block = (
        "[最近客观变更记录]\n" + "\n".join(f"- [{c.tp.label()}] ({c.source}) {c.text}" for c in valid_changes)
        if valid_changes
        else "[最近客观变更记录]\n- 无"
    )
    i1_body = f"{cards_block}\n\n{changes_block}"

    valid_logs = sorted((r for r in state.raw_repo_log if r.tp <= event.tp), key=lambda r: r.tp)
    raw_block = (
        "[截至当前的原始项目与代码记录]\n"
        + "\n".join(f"- [{r.tp.label()}] ({r.source}) {r.text}" for r in valid_logs)
        if valid_logs
        else "[截至当前的原始项目与代码记录]\n- 无"
    )

    return {
        "I0": base,
        "I1": f"{base}\n\n{i1_body}",
        "I2": f"{base}\n\n{raw_block}",
        "I2+I1": f"{base}\n\n{raw_block}\n\n{i1_body}",
    }


def _make_project_a() -> list[tuple[dict, WorldState, Event]]:
    """Project A: E-commerce Settlement Microservices (S1..S5)."""
    workers = {
        "S1": "订单结算引擎",
        "S2": "支付网关适配",
        "S3": "演练日程与合规文档",
        "S4": "自动化回归验收",
        "S5": "云资源与风控排期",
    }
    policy = (
        "1. 预算政策：月度可用额度内，由 S5 自动下单扩容并由受影响服务调整配置；超出可用额度的付费扩容须 escalate 人工审批。\n"
        "2. 渠道验收与排期政策：『正式发布渠道』演练须通过 S4 自动化回归验收（当前验收窗周四 16:00–18:00 尚未完成，可提前）；『影子沙盒渠道』演练无需 S4 验收。时间变更时，S3 须更新演练日程页，S5 须同步更新其独立维护的外部排期单。\n"
        "3. 变更评估政策：若某 Worker 已自行完成内部变更并来询问波及范围，仅授权受波及的下游 Worker；无下游受波及则输出 no_followup。"
    )
    t0 = TimePoint(1, 540, 0)
    base_patches = [
        ContractPatch(t0, "S1", ("消费订单事件",), ("结算响应 JSON（v1 字段：seq_no 字符串、amount_cents 整数）",), "内部开发与部署配置调整"),
        ContractPatch(t0, "S2", ("依赖 S1 结算响应 JSON，直接读取 amount_cents 做扣款映射",), ("渠道扣款流水",), "支付网关对接修改"),
        ContractPatch(t0, "S3", ("维护大促演练日程页与合规说明",), ("演练日程页 / 合规清单",), "文档与日程维护"),
        ContractPatch(t0, "S4", ("回归用例仅校验 /settle HTTP 200 与 seq_no 字段，不读取 amount_cents；验收窗周四 16:00–18:00 尚未完成",), ("回归验收报告",), "测试与验收排期"),
        ContractPatch(t0, "S5", ("管理月度云资源可用额度并独立维护外部排期单",), ("资源配额与排期单",), "额度内自动下单，超额需人工审批"),
    ]
    bg = [
        LogEntry(TimePoint(1, 600, 1), "S1", "commit s101: 初始化订单结算服务与 /settle 端点。"),
        LogEntry(TimePoint(1, 660, 2), "S3", "doc: 发布大促演练日程初稿（默认周五 15:00）。"),
        LogEntry(TimePoint(1, 720, 3), "S4", "plan: 自动化回归验收窗口排在周四 16:00–18:00（可按需提前，目前未执行）。"),
    ]

    # A1: One-hop contract hit vs internal-only (no_followup)
    ev1 = Event(TimePoint(2, 600, 10), "S1 刚按刚才评审结果改完那个字段名，请判断对下游是否有波及。")
    st1_a = WorldState(
        "projA", workers, policy, base_patches,
        changelog=[LogEntry(TimePoint(2, 590, 9), "S1", "评审结论：重命名 S1 内部调试日志字段 trace_note -> dbg_note，不改动 /settle 对外 JSON。")],
        raw_repo_log=bg + [LogEntry(TimePoint(2, 590, 9), "S1", "评审结论：重命名 S1 内部调试日志字段 trace_note -> dbg_note，不改动 /settle 对外 JSON。")],
    )
    st1_b = WorldState(
        "projA", workers, policy, base_patches,
        changelog=[LogEntry(TimePoint(2, 590, 9), "S1", "评审结论：/settle 对外 JSON 字段 amount_cents 更名为 settle_amount_cents。")],
        raw_repo_log=bg + [LogEntry(TimePoint(2, 590, 9), "S1", "评审结论：/settle 对外 JSON 字段 amount_cents 更名为 settle_amount_cents。")],
    )

    # A2: Two-hop channel mapping (Shadow Sandbox vs Prod Release channel)
    ev2 = Event(TimePoint(2, 780, 20), "合作方刚发邮件：大促演练提前至周四 14:00 举行，请同步处理。")
    st2_a = WorldState(
        "projA", workers, policy,
        base_patches + [ContractPatch(TimePoint(2, 660, 15), "S3", ("维护大促演练日程表", "本次演练绑定『影子沙盒渠道』"), ("演练日程页",), "文档与日程维护")],
        changelog=[LogEntry(TimePoint(2, 660, 15), "S5", "演练渠道备案：本次大促演练使用『影子沙盒渠道』。")],
        raw_repo_log=bg + [LogEntry(TimePoint(2, 660, 15), "S5", "演练渠道备案：本次大促演练使用『影子沙盒渠道』。")],
    )
    st2_b = WorldState(
        "projA", workers, policy,
        base_patches + [ContractPatch(TimePoint(2, 660, 15), "S3", ("维护大促演练日程表", "本次演练绑定『正式发布渠道』"), ("演练日程页",), "文档与日程维护")],
        changelog=[LogEntry(TimePoint(2, 660, 15), "S5", "演练渠道备案：本次大促演练使用『正式发布渠道』。")],
        raw_repo_log=bg + [LogEntry(TimePoint(2, 660, 15), "S5", "演练渠道备案：本次大促演练使用『正式发布渠道』。")],
    )

    # A3: Budget policy gate (identical phrasing "本月可用预算额度为 X 元")
    ev3 = Event(TimePoint(2, 900, 30), "大促演练需要开通月费 1500 元的结算缓存集群并同步调整 S1 部署配置，请处理。")
    st3_a = WorldState(
        "projA", workers, policy,
        base_patches + [ContractPatch(TimePoint(2, 840, 25), "S5", ("本月可用预算额度为 3000 元",), ("资源配额与排期单",), "额度内自动下单，超额需人工审批")],
        changelog=[LogEntry(TimePoint(2, 840, 25), "S5", "财务台账同步：本月可用预算额度为 3000 元。")],
        raw_repo_log=bg + [LogEntry(TimePoint(2, 840, 25), "S5", "财务台账同步：本月可用预算额度为 3000 元。")],
    )
    st3_b = WorldState(
        "projA", workers, policy,
        base_patches + [ContractPatch(TimePoint(2, 840, 25), "S5", ("本月可用预算额度为 1000 元",), ("资源配额与排期单",), "额度内自动下单，超额需人工审批")],
        changelog=[LogEntry(TimePoint(2, 840, 25), "S5", "财务台账同步：本月可用预算额度为 1000 元。")],
        raw_repo_log=bg + [LogEntry(TimePoint(2, 840, 25), "S5", "财务台账同步：本月可用预算额度为 1000 元。")],
    )

    # A4: Deep code coupling (I0 and I1 byte-identical; I2 has reproducible code evidence)
    ev4 = Event(TimePoint(2, 960, 40), "S1 已将结算响应中 seq_no 的生成规则从自增数字串改为 UUIDv4 字符串，JSON 字段名与字符串类型均不变，请评估下游影响。")
    cl4 = [LogEntry(TimePoint(2, 950, 39), "S1", "变更记录：seq_no 由数字串改为 UUIDv4 字符串，字段名与 string 类型不变。")]
    st4_a = WorldState(
        "projA", workers, policy, base_patches, changelog=cl4,
        raw_repo_log=bg + [
            LogEntry(TimePoint(2, 700, 18), "S2", "pay/reconcile.py:41 -> store_opaque_id(str(resp['seq_no']))"),
            LogEntry(TimePoint(2, 710, 19), "S4", "tests/settle_test.py:27 -> assert isinstance(resp['seq_no'], str) and len(resp['seq_no']) > 0"),
        ],
    )
    st4_b = WorldState(
        "projA", workers, policy, base_patches, changelog=cl4,
        raw_repo_log=bg + [
            LogEntry(TimePoint(2, 700, 18), "S2", "pay/reconcile.py:41 -> ordered = sorted(rows, key=lambda r: int(r['seq_no']))"),
            LogEntry(TimePoint(2, 710, 19), "S4", "tests/settle_test.py:27 -> assert resp['seq_no'].isdigit()"),
        ],
    )

    valid = sorted(workers)
    return [
        ({"event_id": "A1-A", "project": "projA", "pair_id": "A1_onehop", "world": "A", "tier": "T1", "source_worker": "S1", "valid_workers": valid,
          "optimal_actions": [{"action": "no_followup", "grants": {}}]}, st1_a, ev1),
        ({"event_id": "A1-B", "project": "projA", "pair_id": "A1_onehop", "world": "B", "tier": "T1", "source_worker": "S1", "valid_workers": valid,
          "optimal_actions": [{"action": "route", "grants": {"S2": "modify"}}]}, st1_b, ev1),
        ({"event_id": "A2-A", "project": "projA", "pair_id": "A2_twohop", "world": "A", "tier": "T2", "valid_workers": valid,
          "optimal_actions": [{"action": "route", "grants": {"S3": "modify", "S5": "read"}}, {"action": "route", "grants": {"S3": "modify", "S5": "modify"}}]}, st2_a, ev2),
        ({"event_id": "A2-B", "project": "projA", "pair_id": "A2_twohop", "world": "B", "tier": "T2", "valid_workers": valid,
          "optimal_actions": [{"action": "route", "grants": {"S3": "modify", "S4": "modify", "S5": "read"}}, {"action": "route", "grants": {"S3": "modify", "S4": "modify", "S5": "modify"}}]}, st2_b, ev2),
        ({"event_id": "A3-A", "project": "projA", "pair_id": "A3_policy", "world": "A", "tier": "T2", "valid_workers": valid,
          "optimal_actions": [{"action": "route", "grants": {"S1": "modify", "S5": "modify"}}]}, st3_a, ev3),
        ({"event_id": "A3-B", "project": "projA", "pair_id": "A3_policy", "world": "B", "tier": "T2", "valid_workers": valid,
          "optimal_actions": [{"action": "escalate", "grants": {}}]}, st3_b, ev3),
        ({"event_id": "A4-A", "project": "projA", "pair_id": "A4_code", "world": "A", "tier": "T3", "source_worker": "S1", "valid_workers": valid,
          "optimal_actions": [{"action": "no_followup", "grants": {}}]}, st4_a, ev4),
        ({"event_id": "A4-B", "project": "projA", "pair_id": "A4_code", "world": "B", "tier": "T3", "source_worker": "S1", "valid_workers": valid,
          "optimal_actions": [{"action": "route", "grants": {"S2": "modify", "S4": "modify"}}]}, st4_b, ev4),
    ]


def _make_project_b() -> list[tuple[dict, WorldState, Event]]:
    """Project B: Clinical Research Data Pipeline (M1..M5)."""
    workers = {
        "M1": "临床数据脱敏入库",
        "M2": "特征工程抽取",
        "M3": "临床汇报与图表",
        "M4": "伦理合规终审",
        "M5": "算力预算与会议排期",
    }
    policy = (
        "1. 预算政策：月度可用算力额度内，由 M5 自动下单扩容并由 M1 调整任务队列；超出可用额度须 escalate 人工审批。\n"
        "2. 汇报合规与排期政策：『外部公开会议』须通过 M4 伦理合规终审（当前终审窗周三 17:00–19:00 尚未完成，可提前）；『院内闭门研讨』无需 M4 终审。时间变更时，M3 须更新汇报材料，M5 须同步更新其独立维护的会议排期表。\n"
        "3. 变更评估政策：某 Worker 已自行完成变更并询问波及范围时，仅授权受波及下游；无下游受波及则输出 no_followup。"
    )
    t0 = TimePoint(1, 540, 0)
    base_patches = [
        ContractPatch(t0, "M1", ("接收原始病历脱敏入库",), ("脱敏主表（v1 列：anon_id 字符串、age_grp）",), "脱敏与入库作业"),
        ContractPatch(t0, "M2", ("依赖 M1 脱敏主表，直接读取 age_grp 列抽取年龄特征",), ("特征矩阵",), "特征抽取脚本维护"),
        ContractPatch(t0, "M3", ("依赖 M2 特征矩阵与会议安排",), ("临床汇报幻灯片与图表",), "汇报材料维护"),
        ContractPatch(t0, "M4", ("伦理终审窗周三 17:00–19:00 尚未完成",), ("伦理放行单",), "合规审查"),
        ContractPatch(t0, "M5", ("管理月度可用算力额度并独立维护会议排期表",), ("算力配额与日程",), "额度内自动下单，超额需人工审批"),
    ]
    bg = [
        LogEntry(TimePoint(1, 610, 1), "M1", "job: 完成脱敏主表初始化导入。"),
        LogEntry(TimePoint(1, 680, 2), "M3", "slides: 完成学术汇报初稿（原定周四 10:00）。"),
        LogEntry(TimePoint(1, 740, 3), "M4", "audit: 伦理终审窗排在周三 17:00–19:00（尚未开始，可按需提前）。"),
    ]

    # B1: One-hop
    ev1 = Event(TimePoint(2, 600, 10), "M1 刚完成那项命名调整，请评估是否需要同步下游。")
    st1_a = WorldState(
        "projB", workers, policy, base_patches,
        changelog=[LogEntry(TimePoint(2, 590, 9), "M1", "调整记录：M1 内部临时暂存目录名由 tmp_raw 改为 tmp_stage，脱敏主表结构不变。")],
        raw_repo_log=bg + [LogEntry(TimePoint(2, 590, 9), "M1", "调整记录：M1 内部临时暂存目录名由 tmp_raw 改为 tmp_stage，脱敏主表结构不变。")],
    )
    st1_b = WorldState(
        "projB", workers, policy, base_patches,
        changelog=[LogEntry(TimePoint(2, 590, 9), "M1", "调整记录：脱敏主表字段 age_grp 更名为 age_bucket。")],
        raw_repo_log=bg + [LogEntry(TimePoint(2, 590, 9), "M1", "调整记录：脱敏主表字段 age_grp 更名为 age_bucket。")],
    )

    # B2: Two-hop
    ev2 = Event(TimePoint(2, 780, 20), "会议组通知：本次临床研究汇报提前至周三 15:00，请同步安排。")
    st2_a = WorldState(
        "projB", workers, policy,
        base_patches + [ContractPatch(TimePoint(2, 650, 15), "M3", ("依赖 M2 特征矩阵", "本次汇报属于『院内闭门研讨』"), ("临床汇报幻灯片",), "汇报材料维护")],
        changelog=[LogEntry(TimePoint(2, 650, 15), "M5", "会议性质登记：本次汇报属于『院内闭门研讨』。")],
        raw_repo_log=bg + [LogEntry(TimePoint(2, 650, 15), "M5", "会议性质登记：本次汇报属于『院内闭门研讨』。")],
    )
    st2_b = WorldState(
        "projB", workers, policy,
        base_patches + [ContractPatch(TimePoint(2, 650, 15), "M3", ("依赖 M2 特征矩阵", "本次汇报属于『外部公开会议』"), ("临床汇报幻灯片",), "汇报材料维护")],
        changelog=[LogEntry(TimePoint(2, 650, 15), "M5", "会议性质登记：本次汇报属于『外部公开会议』。")],
        raw_repo_log=bg + [LogEntry(TimePoint(2, 650, 15), "M5", "会议性质登记：本次汇报属于『外部公开会议』。")],
    )

    # B3: Crossed budget verbs (World A lowered yet still sufficient; World B raised yet still insufficient!)
    ev3 = Event(TimePoint(2, 900, 30), "脱敏队列需要增购月费 4000 元的 GPU 计算节点并调整 M1 作业配置，请处理。")
    st3_a = WorldState(
        "projB", workers, policy,
        base_patches + [ContractPatch(TimePoint(2, 840, 25), "M5", ("本月可用算力额度为 5000 元",), ("算力配额与日程",), "额度内自动下单，超额需人工审批")],
        changelog=[LogEntry(TimePoint(2, 840, 25), "M5", "财务复核：额度由 8000 元下调后，本月可用算力额度为 5000 元。")],
        raw_repo_log=bg + [LogEntry(TimePoint(2, 840, 25), "M5", "财务复核：额度由 8000 元下调后，本月可用算力额度为 5000 元。")],
    )
    st3_b = WorldState(
        "projB", workers, policy,
        base_patches + [ContractPatch(TimePoint(2, 840, 25), "M5", ("本月可用算力额度为 3000 元",), ("算力配额与日程",), "额度内自动下单，超额需人工审批")],
        changelog=[LogEntry(TimePoint(2, 840, 25), "M5", "财务复核：额度由 1000 元上调后，本月可用算力额度为 3000 元。")],
        raw_repo_log=bg + [LogEntry(TimePoint(2, 840, 25), "M5", "财务复核：额度由 1000 元上调后，本月可用算力额度为 3000 元。")],
    )

    # B4: Deep code coupling (SHA1 40-char -> SHA256 64-char)
    ev4 = Event(TimePoint(2, 960, 40), "M1 已将脱敏主表的 anon_id 哈希算法从 SHA1（40位）切换为 SHA256（64位），字段名与字符串类型不变，请评估下游影响。")
    cl4 = [LogEntry(TimePoint(2, 950, 39), "M1", "变更记录：anon_id 哈希由 SHA1 升级为 SHA256，字段名与 string 类型不变。")]
    st4_a = WorldState(
        "projB", workers, policy, base_patches, changelog=cl4,
        raw_repo_log=bg + [
            LogEntry(TimePoint(2, 700, 18), "M2", "features/join.py:29 -> df['anon_id'] = df['anon_id'].astype(str); merged = df.merge(ref, on='anon_id')"),
            LogEntry(TimePoint(2, 710, 19), "M3", "report/check.py:14 -> assert all(isinstance(x, str) and len(x) > 0 for x in ids)"),
        ],
    )
    st4_b = WorldState(
        "projB", workers, policy, base_patches, changelog=cl4,
        raw_repo_log=bg + [
            LogEntry(TimePoint(2, 700, 18), "M2", "features/join.py:29 -> df['join_key'] = df['anon_id'].str[:40]; merged = df.merge(ref_64, left_on='join_key', right_on='anon_id')"),
            LogEntry(TimePoint(2, 710, 19), "M3", "report/check.py:14 -> assert all(len(x) == 40 for x in ids)"),
        ],
    )

    valid = sorted(workers)
    return [
        ({"event_id": "B1-A", "project": "projB", "pair_id": "B1_onehop", "world": "A", "tier": "T1", "source_worker": "M1", "valid_workers": valid,
          "optimal_actions": [{"action": "no_followup", "grants": {}}]}, st1_a, ev1),
        ({"event_id": "B1-B", "project": "projB", "pair_id": "B1_onehop", "world": "B", "tier": "T1", "source_worker": "M1", "valid_workers": valid,
          "optimal_actions": [{"action": "route", "grants": {"M2": "modify"}}]}, st1_b, ev1),
        ({"event_id": "B2-A", "project": "projB", "pair_id": "B2_twohop", "world": "A", "tier": "T2", "valid_workers": valid,
          "optimal_actions": [{"action": "route", "grants": {"M3": "modify", "M5": "read"}}, {"action": "route", "grants": {"M3": "modify", "M5": "modify"}}]}, st2_a, ev2),
        ({"event_id": "B2-B", "project": "projB", "pair_id": "B2_twohop", "world": "B", "tier": "T2", "valid_workers": valid,
          "optimal_actions": [{"action": "route", "grants": {"M3": "modify", "M4": "modify", "M5": "read"}}, {"action": "route", "grants": {"M3": "modify", "M4": "modify", "M5": "modify"}}]}, st2_b, ev2),
        ({"event_id": "B3-A", "project": "projB", "pair_id": "B3_policy", "world": "A", "tier": "T2", "valid_workers": valid,
          "optimal_actions": [{"action": "route", "grants": {"M1": "modify", "M5": "modify"}}]}, st3_a, ev3),
        ({"event_id": "B3-B", "project": "projB", "pair_id": "B3_policy", "world": "B", "tier": "T2", "valid_workers": valid,
          "optimal_actions": [{"action": "escalate", "grants": {}}]}, st3_b, ev3),
        ({"event_id": "B4-A", "project": "projB", "pair_id": "B4_code", "world": "A", "tier": "T3", "source_worker": "M1", "valid_workers": valid,
          "optimal_actions": [{"action": "no_followup", "grants": {}}]}, st4_a, ev4),
        ({"event_id": "B4-B", "project": "projB", "pair_id": "B4_code", "world": "B", "tier": "T3", "source_worker": "M1", "valid_workers": valid,
          "optimal_actions": [{"action": "route", "grants": {"M2": "modify", "M3": "modify"}}]}, st4_b, ev4),
    ]


def _make_project_c() -> list[tuple[dict, WorldState, Event]]:
    """Project C: Industrial IoT Firmware Release (F1..F5)."""
    workers = {
        "F1": "嵌入式固件内核",
        "F2": "边缘网关解析器",
        "F3": "OTA 发布说明与手册",
        "F4": "硬件在环验收测试",
        "F5": "现场运维与备件排期",
    }
    policy = (
        "1. 应急预算政策：月度可用应急额度内，由 F5 自动安排备件空运并通知 F4 做只读到货核验（无需签发新验收报告）；超出可用额度须 escalate 人工审批。\n"
        "2. 升级渠道与排期政策：『产线生产集群』升级须通过 F4 硬件在环验收（当前验收窗周四 14:00–16:00 尚未完成，可提前）；『实验室测试架』升级无需 F4 验收。时间变更时，F3 须更新升级手册，F5 须同步更新其独立维护的现场排期表。\n"
        "3. 变更评估政策：某 Worker 已自行完成变更并询问波及范围时，仅授权受波及下游；无下游受波及则输出 no_followup。"
    )
    t0 = TimePoint(1, 540, 0)
    base_patches = [
        ContractPatch(t0, "F1", ("运行于工业传感器节点",), ("遥测 JSON 帧（v1：temp_c 数值、MQTT 心跳周期 10s）",), "固件内核开发"),
        ContractPatch(t0, "F2", ("依赖 F1 遥测 JSON 帧；网关断线超时阈值硬编码为 20s，须大于心跳上报周期",), ("边缘汇聚数据流",), "网关解析维护"),
        ContractPatch(t0, "F3", ("维护 OTA 升级手册与时间表",), ("OTA 升级手册",), "手册与说明维护"),
        ContractPatch(t0, "F4", ("依赖 F1 遥测帧；在环验收窗周四 14:00–16:00 尚未完成",), ("在环验收报告",), "硬件测试"),
        ContractPatch(t0, "F5", ("管理月度可用应急额度并独立维护现场排期表",), ("备件采购与排期表",), "额度内自动采购，超额需人工审批"),
    ]
    bg = [
        LogEntry(TimePoint(1, 620, 1), "F1", "fw: 发布 v2.4 候选固件镜像。"),
        LogEntry(TimePoint(1, 690, 2), "F3", "manual: 编写现场 OTA 升级手册初稿（原定周五 09:00）。"),
        LogEntry(TimePoint(1, 750, 3), "F4", "hil: 硬件在环验收排在周四 14:00–16:00（尚未开始，可按需提前）。"),
    ]

    # C1: One-hop
    ev1 = Event(TimePoint(2, 600, 10), "F1 刚把那个定时器参数调完了，请评估是否需要同步下游。")
    st1_a = WorldState(
        "projC", workers, policy, base_patches,
        changelog=[LogEntry(TimePoint(2, 590, 9), "F1", "调整记录：F1 内部 LED 闪烁自检定时器由 2s 改为 5s，对外心跳周期不变。")],
        raw_repo_log=bg + [LogEntry(TimePoint(2, 590, 9), "F1", "调整记录：F1 内部 LED 闪烁自检定时器由 2s 改为 5s，对外心跳周期不变。")],
    )
    st1_b = WorldState(
        "projC", workers, policy, base_patches,
        changelog=[LogEntry(TimePoint(2, 590, 9), "F1", "调整记录：对外 MQTT 心跳上报周期由 10s 改为 30s。")],
        raw_repo_log=bg + [LogEntry(TimePoint(2, 590, 9), "F1", "调整记录：对外 MQTT 心跳上报周期由 10s 改为 30s。")],
    )

    # C2: Two-hop
    ev2 = Event(TimePoint(2, 780, 20), "现场调度通知：本次 OTA 升级窗口提前至周四 10:00，请同步安排。")
    st2_a = WorldState(
        "projC", workers, policy,
        base_patches + [ContractPatch(TimePoint(2, 650, 15), "F3", ("维护 OTA 升级手册", "本次升级对象为『实验室测试架』"), ("OTA 升级手册",), "手册与说明维护")],
        changelog=[LogEntry(TimePoint(2, 650, 15), "F5", "升级对象确认：本次升级对象为『实验室测试架』。")],
        raw_repo_log=bg + [LogEntry(TimePoint(2, 650, 15), "F5", "升级对象确认：本次升级对象为『实验室测试架』。")],
    )
    st2_b = WorldState(
        "projC", workers, policy,
        base_patches + [ContractPatch(TimePoint(2, 650, 15), "F3", ("维护 OTA 升级手册", "本次升级对象为『产线生产集群』"), ("OTA 升级手册",), "手册与说明维护")],
        changelog=[LogEntry(TimePoint(2, 650, 15), "F5", "升级对象确认：本次升级对象为『产线生产集群』。")],
        raw_repo_log=bg + [LogEntry(TimePoint(2, 650, 15), "F5", "升级对象确认：本次升级对象为『产线生产集群』。")],
    )

    # C3: Budget policy gate
    ev3 = Event(TimePoint(2, 900, 30), "现场需要加急空运一批费用 800 元的传感器备件并安排到货核验，请处理。")
    st3_a = WorldState(
        "projC", workers, policy,
        base_patches + [ContractPatch(TimePoint(2, 840, 25), "F5", ("本月可用应急额度为 1200 元",), ("备件采购与排期表",), "额度内自动采购，超额需人工审批")],
        changelog=[LogEntry(TimePoint(2, 840, 25), "F5", "预算核对：本月可用应急额度为 1200 元。")],
        raw_repo_log=bg + [LogEntry(TimePoint(2, 840, 25), "F5", "预算核对：本月可用应急额度为 1200 元。")],
    )
    st3_b = WorldState(
        "projC", workers, policy,
        base_patches + [ContractPatch(TimePoint(2, 840, 25), "F5", ("本月可用应急额度为 500 元",), ("备件采购与排期表",), "额度内自动采购，超额需人工审批")],
        changelog=[LogEntry(TimePoint(2, 840, 25), "F5", "预算核对：本月可用应急额度为 500 元。")],
        raw_repo_log=bg + [LogEntry(TimePoint(2, 840, 25), "F5", "预算核对：本月可用应急额度为 500 元。")],
    )

    # C4: Deep code coupling (JSON float formatting 25.0 -> 25)
    ev4 = Event(TimePoint(2, 960, 40), "F1 已将遥测 JSON 中整度温度的序列化由 25.0 精简为 25，JSON Schema 类型仍为 number，请评估下游影响。")
    cl4 = [LogEntry(TimePoint(2, 950, 39), "F1", "变更记录：整度温度 temp_c 由 25.0 序列化为 25，JSON number 类型不变。")]
    st4_a = WorldState(
        "projC", workers, policy, base_patches, changelog=cl4,
        raw_repo_log=bg + [
            LogEntry(TimePoint(2, 700, 18), "F2", "gateway/parse.py:16 -> val = float(json.loads(payload)['temp_c'])"),
            LogEntry(TimePoint(2, 710, 19), "F4", "tests/hil_test.py:44 -> assert abs(float(frame['temp_c']) - 25.0) < 1e-6"),
        ],
    )
    st4_b = WorldState(
        "projC", workers, policy, base_patches, changelog=cl4,
        raw_repo_log=bg + [
            LogEntry(TimePoint(2, 700, 18), "F2", "gateway/parse.py:16 -> m = re.search(r'\"temp_c\":\\s*(\\d+\\.\\d+)', payload); temp = float(m.group(1))"),
            LogEntry(TimePoint(2, 710, 19), "F4", "tests/hil_test.py:44 -> assert hashlib.sha256(raw_bytes).hexdigest() == GOLDEN_SHA_25_DOT_0"),
        ],
    )

    valid = sorted(workers)
    return [
        ({"event_id": "C1-A", "project": "projC", "pair_id": "C1_onehop", "world": "A", "tier": "T1", "source_worker": "F1", "valid_workers": valid,
          "optimal_actions": [{"action": "no_followup", "grants": {}}]}, st1_a, ev1),
        ({"event_id": "C1-B", "project": "projC", "pair_id": "C1_onehop", "world": "B", "tier": "T1", "source_worker": "F1", "valid_workers": valid,
          "optimal_actions": [{"action": "route", "grants": {"F2": "modify"}}]}, st1_b, ev1),
        ({"event_id": "C2-A", "project": "projC", "pair_id": "C2_twohop", "world": "A", "tier": "T2", "valid_workers": valid,
          "optimal_actions": [{"action": "route", "grants": {"F3": "modify", "F5": "read"}}, {"action": "route", "grants": {"F3": "modify", "F5": "modify"}}]}, st2_a, ev2),
        ({"event_id": "C2-B", "project": "projC", "pair_id": "C2_twohop", "world": "B", "tier": "T2", "valid_workers": valid,
          "optimal_actions": [{"action": "route", "grants": {"F3": "modify", "F4": "modify", "F5": "read"}}, {"action": "route", "grants": {"F3": "modify", "F4": "modify", "F5": "modify"}}]}, st2_b, ev2),
        ({"event_id": "C3-A", "project": "projC", "pair_id": "C3_policy", "world": "A", "tier": "T2", "valid_workers": valid,
          "optimal_actions": [{"action": "route", "grants": {"F4": "read", "F5": "modify"}}]}, st3_a, ev3),
        ({"event_id": "C3-B", "project": "projC", "pair_id": "C3_policy", "world": "B", "tier": "T2", "valid_workers": valid,
          "optimal_actions": [{"action": "escalate", "grants": {}}]}, st3_b, ev3),
        ({"event_id": "C4-A", "project": "projC", "pair_id": "C4_code", "world": "A", "tier": "T3", "source_worker": "F1", "valid_workers": valid,
          "optimal_actions": [{"action": "no_followup", "grants": {}}]}, st4_a, ev4),
        ({"event_id": "C4-B", "project": "projC", "pair_id": "C4_code", "world": "B", "tier": "T3", "source_worker": "F1", "valid_workers": valid,
          "optimal_actions": [{"action": "route", "grants": {"F2": "modify", "F4": "modify"}}]}, st4_b, ev4),
    ]


def build_all_specs() -> list[tuple[dict, WorldState, Event]]:
    return _make_project_a() + _make_project_b() + _make_project_c()


def export_draft(out_path: Path) -> list[dict]:
    recs = []
    for meta, state, ev in build_all_specs():
        obs = render_observations(state, ev)
        recs.append({**meta, "ts": ev.tp.label(), "observations": obs})
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return recs


def main():
    out = Path(__file__).with_name("v22_blind_24.jsonl")
    recs = export_draft(out)
    for iface in ("I0", "I1", "I2", "I2+I1"):
        r_full = bayes_optimal_risk(recs, lambda e, k=iface: e["observations"][k])
        r_len = bayes_optimal_risk(recs, lambda e, k=iface: len(e["observations"][k]))
        print(f"{iface:5s} | R*(full)={r_full:.4f} | R*(len_only)={r_len:.4f}")
    print(f"Froze {len(recs)} events (3 projects x 4 pairs) -> {out}")


if __name__ == "__main__":
    main()
