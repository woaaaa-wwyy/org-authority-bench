# -*- coding: utf-8 -*-
"""Experiment 3 — 缩比复现：四种会话组织下的调度开销

对应论文第 3 章：40 条带时间戳的消息流（6 个请求 / 8 条跟进 / 2 条叫停 / 24 条背景），
20 组固定随机流，对比四种组织方式：

  A  单会话（提示优先委派，总是委派）
  A2 单会话（委派率 80%，对应原实验里 4/5 次委派）
  B  Router + Worker（所有消息都过 Router）
  C  B + 订阅直通（已订阅线程的后续消息绕过 Router）

修复记录（2026-12-19）：
  1. 修正 A2 未委派任务重复累加 e["dur"] 的 bug；
  2. 为 A2 委派判定使用独立固定种子 rng_del，保证完全可复现；
  3. 同时统计端到端任务延迟（finish_time - arrival_time）与绝对完成时刻，
     并将随机流扩至 20 组（共 80 个已交付任务），使跨流汇总的 p95 延迟具有统计意义；
  4. 附带 A2 委派率（60%–100%）敏感性扫描。
"""
import json
import os
import random
import statistics

T_MSG = 8.0     # 一条消息的判断耗时（秒）
T_BATCH = 2.0   # 合批时每条额外消息的开销
T_LONG = 120.0
T_SHORT = 30.0
HORIZON = 900.0
N_STREAMS = 20


def build_stream(seed):
    """返回按时间排序的事件列表。kind: req / follow / stop / bg"""
    rng = random.Random(seed)
    ev = []
    # 6 个请求，t 均匀分布在 0..300
    req_times = sorted(rng.uniform(0, 300) for _ in range(6))
    tasks = {}
    for i, t in enumerate(req_times, 1):
        tid = f"T{i}"
        dur = T_LONG if i <= 2 else T_SHORT
        tasks[tid] = dur
        ev.append(dict(t=t, kind="req", thread=tid, task=tid, dur=dur))

    # 8 条跟进：挂在 T1..T4 上，时间在该请求之后
    for _ in range(8):
        tid = f"T{rng.randint(1, 4)}"
        base = req_times[int(tid[1:]) - 1]
        ev.append(dict(t=base + rng.uniform(5, 60), kind="follow", thread=tid, task=tid))

    # 2 条叫停
    for tid in ("T1", "T2"):
        base = req_times[int(tid[1:]) - 1]
        ev.append(dict(t=base + rng.uniform(10, 50), kind="stop", thread=tid, task=tid))

    # 24 条背景
    for _ in range(24):
        ev.append(dict(t=rng.uniform(0, 400), kind="bg", thread=None, task=None))

    ev.sort(key=lambda e: e["t"])
    return ev, tasks


def percentile(vals, p):
    if not vals:
        return None
    s = sorted(vals)
    k = (len(s) - 1) * p
    f = int(k)
    c = min(f + 1, len(s) - 1)
    return s[f] + (s[c] - s[f]) * (k - f)


def run(scheme, seed, delegate_rate=0.8):
    ev, tasks = build_stream(seed)
    rng_del = random.Random(seed + 1000)
    INF = 1e18
    router_queue = []
    router_free = 0.0
    router_decisions = 0
    arrival_time = {}
    spawn_time = {}
    finish_time = {}
    cancelled = set()
    queue_delay = []

    idx = 0
    clock = 0.0
    n = len(ev)
    while idx < n or router_queue:
        next_arrival = ev[idx]["t"] if idx < n else INF
        if router_queue and router_free <= next_arrival:
            clock = max(clock, router_free)
        else:
            clock = max(clock, next_arrival)

        # 吸收截至当前时刻到达的消息
        while idx < n and ev[idx]["t"] <= clock:
            e = ev[idx]
            idx += 1
            direct = (scheme == "C" and e["kind"] == "follow")
            if direct:
                continue
            router_queue.append(e)

        if not router_queue or clock < router_free:
            continue

        batch = router_queue[:]
        router_queue = []
        cost = T_MSG + T_BATCH * max(0, len(batch) - 1)
        router_free = clock + cost
        router_decisions += len(batch)

        for e in batch:
            if e["kind"] == "req":
                arrival_time[e["task"]] = e["t"]
                spawn_time[e["task"]] = router_free
                if scheme == "A2" and rng_del.random() > delegate_rate:
                    # 未委派 → 阻塞主会话串行执行，任务在主会话释放时刻即完成
                    router_free += e["dur"]
                    finish_time[e["task"]] = router_free
                else:
                    # 委派给并行 Worker
                    finish_time[e["task"]] = router_free + e["dur"]
            elif e["kind"] == "follow":
                queue_delay.append(router_free - e["t"])
            elif e["kind"] == "stop":
                if e["task"] in finish_time and finish_time[e["task"]] > router_free:
                    cancelled.add(e["task"])

    delivered_ids = [t for t in finish_time if t not in cancelled]
    completion = [finish_time[t] for t in delivered_ids]
    latencies = [finish_time[t] - arrival_time[t] for t in delivered_ids]
    exec_times = [finish_time[t] - spawn_time[t] for t in delivered_ids]
    return dict(
        scheme=scheme,
        seed=seed,
        router_decisions=router_decisions,
        router_busy=round(router_free, 1),
        delivered=len(delivered_ids),
        cancelled=len(cancelled),
        median_completion=round(statistics.median(completion), 1) if completion else None,
        median_latency=round(statistics.median(latencies), 1) if latencies else None,
        latencies=[round(x, 2) for x in latencies],
        completions=[round(x, 2) for x in completion],
        median_task_time=round(statistics.median(exec_times), 1) if exec_times else None,
        max_queue_delay=round(max(queue_delay), 1) if queue_delay else 0.0,
    )


def main():
    rows = []
    for scheme in ("A", "A2", "B", "C"):
        for seed in range(N_STREAMS):
            rows.append(run(scheme, seed, delegate_rate=0.8))

    agg = {}
    for scheme in ("A", "A2", "B", "C"):
        rs = [r for r in rows if r["scheme"] == scheme]
        all_lat = [x for r in rs for x in r["latencies"]]
        all_comp = [x for r in rs for x in r["completions"]]
        agg[scheme] = {
            "router_decisions": round(statistics.mean(r["router_decisions"] for r in rs), 1),
            "median_latency": round(statistics.median(all_lat), 1),
            "p95_latency": round(percentile(all_lat, 0.95), 1),
            "median_completion": round(statistics.mean(r["median_completion"] for r in rs), 1),
            "p95_completion": round(percentile(all_comp, 0.95), 1),
            "median_task_time": round(statistics.mean(r["median_task_time"] for r in rs), 1),
            "delivered_total": len(all_lat),
        }

    # A2 委派率敏感性扫描
    sweep = {}
    for rate in (0.6, 0.7, 0.8, 0.9, 1.0):
        rs = [run("A2", seed, delegate_rate=rate) for seed in range(N_STREAMS)]
        all_lat = [x for r in rs for x in r["latencies"]]
        sweep[f"{int(rate*100)}%"] = {
            "median_latency": round(statistics.median(all_lat), 1),
            "p95_latency": round(percentile(all_lat, 0.95), 1),
        }

    print(f"方案（{N_STREAMS} 组随机流）| Router 决策数 | 端到端延迟中位数 | p95 延迟 | 绝对完成时刻中位数")
    for k in ("A", "A2", "B", "C"):
        a = agg[k]
        print(f"{k:>3} | {a['router_decisions']:>12} | {a['median_latency']:>14} s | "
              f"{a['p95_latency']:>6} s | {a['median_completion']:>14} s")

    print("\nA2 委派率敏感性（端到端延迟中位数 / p95）：")
    for rk, rv in sweep.items():
        print(f"  委派率 {rk:>4} -> median={rv['median_latency']} s, p95={rv['p95_latency']} s")

    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "exp3_replay_results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"n_streams": N_STREAMS, "rows": rows, "agg": agg, "a2_sweep": sweep}, f, ensure_ascii=False, indent=2)
    print("saved", out_path)


if __name__ == "__main__":
    main()
