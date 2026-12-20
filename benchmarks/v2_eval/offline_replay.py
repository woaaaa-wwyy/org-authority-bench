"""Section 5 offline cost-ledger analysis (v2.1):
Separates two distinct decision points to avoid sunk-cost confusion:
  1. greenfield : initial architecture choice (single_agent vs init_split_light vs init_split_strong)
  2. mid_run    : refactor decision after already split (c_reg is sunk; compares keep_split,
                  temp_upgrade_model, fetch_context, and merge)
"""

from dataclasses import dataclass
import json
from pathlib import Path


@dataclass(frozen=True)
class LedgerParams:
    c_single: float            # Single flagship agent cost per event
    c_single_setup: float      # Initial setup cost for single-agent baseline (greenfield)
    c_router_light: float      # Lightweight Router + isolated Worker cost per event
    c_router_strong: float     # Upgraded Router + isolated Worker cost per event
    c_reg: float               # One-time registration / boundary setup cost when splitting
    r_reuse: int               # Expected reuse count over the horizon
    p_exc_light: float         # Exception rate of lightweight Router under current interface
    p_exc_strong: float        # Exception rate of upgraded Router under same interface
    p_exc_fetch: float         # Exception rate when fetching extra context on ambiguous events
    c_exc: float               # Recovery cost per routing exception
    m_contract: float          # Contract maintenance cost per event
    # Explicit trigger & context-fetch accounting
    p_need_wake: float         # Fraction of events genuinely needing Router wake-up
    trigger_recall: float      # P(wake | need_wake)
    false_wake_rate: float     # P(wake | not need_wake)
    c_trigger_eval: float      # Per-event trigger predicate evaluation cost
    c_false_wake: float        # Explicit extra cost of a false Router wake-up
    c_missed_wake: float       # Downstream penalty when a required wake-up is missed
    p_fetch_rate: float        # Fraction of events triggering bounded context fetch
    c_fetch_cost: float        # Cost per bounded context fetch
    # Refactor transition costs
    c_migrate: float           # One-time cost to merge split workers into single agent
    c_resplit: float           # One-time cost to re-split if workload later stabilizes

    @property
    def delta_c(self) -> float:
        return self.c_single - self.c_router_light

    @property
    def trigger_overhead_per_event(self) -> float:
        missed = self.p_need_wake * (1.0 - self.trigger_recall) * self.c_missed_wake
        false_wake = (1.0 - self.p_need_wake) * self.false_wake_rate * self.c_false_wake
        return self.c_trigger_eval + missed + false_wake

    @property
    def y_steady(self) -> float:
        """Steady-state per-event net gain (excluding amortized c_reg / r)."""
        return self.delta_c - self.p_exc_light * self.c_exc - self.m_contract - self.trigger_overhead_per_event

    @property
    def g_total(self) -> float:
        """Full per-event net gain from greenfield (including amortized c_reg / r)."""
        return self.y_steady - (self.c_reg / max(1, self.r_reuse))

    @property
    def regime(self) -> str:
        if self.y_steady < 0:
            return "permanent_loss (y < 0)"
        if self.g_total < 0:
            return "insufficient_reuse (y > 0, g < 0)"
        return "net_saving (y > 0, g > 0)"


def _split_per_event_cost(p: LedgerParams, router_cost: float, p_exc: float, extra: float = 0.0) -> float:
    return router_cost + p_exc * p.c_exc + p.m_contract + p.trigger_overhead_per_event + extra


def replay_greenfield(p: LedgerParams, horizon: int) -> dict:
    """Initial architecture selection (c_reg is NOT sunk; single agent has no migration cost)."""
    totals = {
        "single_agent": round(p.c_single_setup + horizon * p.c_single, 2),
        "init_split_light": round(p.c_reg + horizon * _split_per_event_cost(p, p.c_router_light, p.p_exc_light), 2),
        "init_split_strong": round(p.c_reg + horizon * _split_per_event_cost(p, p.c_router_strong, p.p_exc_strong), 2),
    }
    return {
        "decision_point": "greenfield",
        "regime": p.regime,
        "horizon": horizon,
        "y_steady": round(p.y_steady, 4),
        "g_total": round(p.g_total, 4),
        "totals": totals,
        "best_policy": min(totals, key=totals.get),
    }


def replay_mid_run(p: LedgerParams, horizon: int, resplit_after: bool = False) -> dict:
    """Mid-run refactor after already split (prior c_reg is sunk and excluded from future delta)."""
    fetch_extra = p.p_fetch_rate * p.c_fetch_cost
    totals = {
        "keep_split": round(horizon * _split_per_event_cost(p, p.c_router_light, p.p_exc_light), 2),
        "temp_upgrade_model": round(horizon * _split_per_event_cost(p, p.c_router_strong, p.p_exc_strong), 2),
        "fetch_context": round(horizon * _split_per_event_cost(p, p.c_router_light, p.p_exc_fetch, extra=fetch_extra), 2),
        "merge": round(p.c_migrate + horizon * p.c_single + (p.c_resplit if resplit_after else 0.0), 2),
    }
    return {
        "decision_point": "mid_run_sunk_reg",
        "regime": p.regime,
        "horizon": horizon,
        "y_steady": round(p.y_steady, 4),
        "g_total": round(p.g_total, 4),
        "totals": totals,
        "best_policy": min(totals, key=totals.get),
    }


def default_scenarios() -> dict[str, tuple[LedgerParams, int, bool]]:
    s_perm_loss = LedgerParams(
        c_single=10.0, c_single_setup=0.0,
        c_router_light=4.0, c_router_strong=6.5,
        c_reg=40.0, r_reuse=60,
        p_exc_light=0.35, p_exc_strong=0.18, p_exc_fetch=0.08,
        c_exc=22.0, m_contract=1.2,
        p_need_wake=0.60, trigger_recall=0.92, false_wake_rate=0.10,
        c_trigger_eval=0.15, c_false_wake=1.0, c_missed_wake=18.0,
        p_fetch_rate=0.35, c_fetch_cost=2.0,
        c_migrate=35.0, c_resplit=40.0,
    )
    s_insuff_reuse = LedgerParams(
        c_single=10.0, c_single_setup=0.0,
        c_router_light=4.0, c_router_strong=6.5,
        c_reg=120.0, r_reuse=20,
        p_exc_light=0.12, p_exc_strong=0.05, p_exc_fetch=0.06,
        c_exc=15.0, m_contract=0.8,
        p_need_wake=0.35, trigger_recall=0.96, false_wake_rate=0.08,
        c_trigger_eval=0.10, c_false_wake=1.0, c_missed_wake=12.0,
        p_fetch_rate=0.15, c_fetch_cost=1.5,
        c_migrate=30.0, c_resplit=50.0,
    )
    s_net_saving = LedgerParams(
        c_single=10.0, c_single_setup=0.0,
        c_router_light=4.0, c_router_strong=6.5,
        c_reg=60.0, r_reuse=80,
        p_exc_light=0.10, p_exc_strong=0.05, p_exc_fetch=0.05,
        c_exc=15.0, m_contract=0.6,
        p_need_wake=0.30, trigger_recall=0.97, false_wake_rate=0.05,
        c_trigger_eval=0.10, c_false_wake=1.0, c_missed_wake=12.0,
        p_fetch_rate=0.10, c_fetch_cost=1.5,
        c_migrate=30.0, c_resplit=50.0,
    )
    return {
        "S1_permanent_loss": (s_perm_loss, 60, False),
        "S2_insufficient_reuse": (s_insuff_reuse, 20, False),
        "S3_net_saving": (s_net_saving, 80, False),
    }


def main():
    report = {}
    for name, (params, horizon, resplit) in default_scenarios().items():
        report[name] = {
            "greenfield": replay_greenfield(params, horizon),
            "mid_run": replay_mid_run(params, horizon, resplit_after=resplit),
        }
    out_path = Path(__file__).with_name("results") / "offline_replay_v21.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
