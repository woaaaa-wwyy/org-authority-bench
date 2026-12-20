# org-authority-bench

> **When Can the Upper Layer Know Less? — Task Boundaries, Information Interfaces, and Authority Allocation in Heterogeneous Multi-Agent Systems**  
> 伴随开源工程 · 论文《当上层可以少知道一些》可复现评测套件与零依赖权限门控模块

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](#quickstart)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero%20stdlib%20only-brightgreen.svg)](#quickstart)
[![Tests](https://img.shields.io/badge/offline%20tests-33%20passing-success.svg)](#quickstart)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## 1. Core Idea & Vision（核心命题与项目愿景）

In hierarchical multi-agent systems, **who discovers a problem, who proposes a local fix, and who holds execution authority** are three separable organizational roles. A weak or lightweight upper-layer Router does not need to master every module's implementation details — **provided** it can still reach all necessary stakeholders and the organization offers a safe path for valid worker proposals to become actions.

`org-authority-bench` turns that organizational question into a **zero-dependency, reproducible Python toolkit** containing:
1. **`authority_gate/`** — A reusable, stdlib-only authority & least-privilege scope-creep gate (`direct` / `strict_review` / `bounded_autonomy` + `failure_escalation`) that any multi-agent orchestrator can import directly.
2. **`benchmarks/v2_eval/`** — Stage-1 counterfactual routing benchmark (3 business domains, 12 pairs / 24 events, 4 information interfaces `I0 / I1 / I2 / I2+I1`, 19 unit tests).
3. **`benchmarks/org_lab_v3/`** — Stage-2 configuration-acceptance replay harness (6 counterfactual pairs / 12 engineering worlds, frozen multi-model answers, 6 offline verifiers).

![Authority Paths](docs/figures/fig1_authority_paths.png)

---

## 2. Headline Empirical Results（主实验结果）

On the 6 change-required engineering worlds (`A1-B, A4-B, B1-B, B4-B, C1-B, C4-B`, with all 6 no-change worlds passing 6/6 under every row below):

| Upper Router → Worker (Actual Channel) | Direct `/6` | Strict Review `/6` | Bounded Autonomy `/6` | Scope-Creep Over-Approvals |
| :--- | :---: | :---: | :---: | :---: |
| `Qwen2.5-7B` → `gpt-6.3-astra` (Codex CLI) | 0/6 | **5/6** | **5/6** | 1/6 requests (`C4-B`) |
| `Qwen2.5-7B` → `DeepSeek-V4.1-Flash` (SiliconFlow API) | 0/6 | **4/6** | **5/6** | 2/6 requests (`A4-B`, `C4-B`) |
| `Qwen2.5-14B` → `gpt-6.3-astra` (Codex CLI) | 5/6 | **5/6** | **6/6** | 1/1 request (`C4-B`) |

- **Zero rejections (0/13) and zero format errors (0/13)** across all live upper-layer reviews: every review failure stemmed from **scope-creep over-approval** (echoing non-requesting workers into `approve`), not from rejecting valid fixes.
- **Two distinct organizational failure modes**: under-granting (`A1-B`) is recoverable via review or bounded autonomy, whereas stakeholder omission (`C4-B` omitting `F4`) forms a hard broken circuit unless an integration-failure escalation path is added.

![Three Real Trajectories](docs/figures/fig2_three_trajectories.png)

---

## 3. Quickstart（零依赖 1 分钟复现）

Requires **Python 3.10+** only (no `pip install` needed):

```bash
# 1. Run all 33 offline tests (8 authority_gate + 19 v2_eval + 6 org_lab_v3)
python run_bench.py verify

# 2. Reproduce Stage-2 authority & cross-worker tables from frozen logs
python run_bench.py replay

# 3. Run the live AuthorityGate demonstration on A1-B / A4-B / C4-B
python run_bench.py gate-demo
```

### Using `authority_gate` in Your Own Multi-Agent Orchestrator

```python
from authority_gate import AuthorityGate, Proposal, compute_failure_escalation_targets

gate = AuthorityGate(whitelist={"S2": {"amount_cents", "settle_amount_cents"}, "S4": {"digits", "nonempty"}})

# Strict review catches scope-creep when reviewer adds non-requesting worker "S2"
res = gate.apply(
    regime="strict_review",
    initial_grants={"S2": "modify", "S4": "read"},
    proposals=[Proposal(worker_id="S4", value="nonempty", request_write=True)],
    review_approved=["S2", "S4"],
)
assert not res.review_decision.valid
assert res.review_decision.out_of_scope == {"S2"}
```

---

## 4. Open Roadmap & Intentional Gaps（留白与未来演进方向）

This v0.1 release deliberately scopes its claims to a controlled development benchmark and leaves five major research directions open for v0.2+ and community contributions:

- [ ] **Adversarial & Wrong-Proposal Review Suite**：引入“正确申请 / 同岗错误修复 / 无关岗位越权申请”三类负样本盲测，区分上层的“有效技术审查”与“盲目放行”。
- [ ] **Open-Ended Code-Repo Sandboxes**：从白名单有限配置空间扩展至真实多仓库代码修改与 CI 回归测试，量化无关岗位误改的真实回归代价。
- [ ] **Unified Cost & Latency Telemetry**：在同一计费与并发框架下计量上层单价、误唤醒强执行者开销、串行等待与订阅维护成本。
- [ ] **Long-Horizon Dependency Drift**：在事先冻结订阅名单的前提下，测试跨周期架构演进导致的依赖漂移对无模型固定订阅的冲击。
- [ ] **Additional Model Channels**：补齐 `MiniMax-M4` 等尚未就绪的执行端通道及更多开源/闭源异构组合。

---

## 5. Repository Structure

```text
org-authority-bench/
├── authority_gate/          # Reusable zero-dependency authority & scope-creep gate library
├── tests/                   # 8 unit tests for authority_gate (direct / strict_review / bounded / fallback)
├── benchmarks/
│   ├── v2_eval/             # Stage-1 counterfactual routing benchmark (24 events, 19 tests)
│   └── org_lab_v3/          # Stage-2 heterogeneous organization replay harness (12 worlds, 6 tests)
├── docs/figures/            # Publication-quality SVG & 2x PNG figures
├── run_bench.py             # Unified CLI (verify / replay / gate-demo)
├── pyproject.toml           # Standard Python package metadata (stdlib-only)
└── LICENSE                  # MIT License
```

## 6. Citation & License

Released under the [MIT License](LICENSE) by the `org-authority-bench` contributors (Dec 2026).
