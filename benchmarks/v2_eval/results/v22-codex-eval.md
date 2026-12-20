# v2.2 互补盲包评分汇总

Codex CLI 0.171.0，指定 gpt-6.3-astra，推理档位 medium。六个不同临时会话，每包 12 题，运行记录无工具调用。共 72 条，格式全部有效。

模型元数据回退警告涉及 I0_pack1、I1_pack1。模型名与档位按请求配置记录，未独立核实服务端版本。

| Model | Interface | Strict Acc | Pair Both | T1 | T2 | T3 | Full F1 | NonEmpty F1 | Grant(NE) | DS F1 | False Wake | Esc Recall | False Esc |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gpt-6.3-astra-medium | I0 | 33.3% | 0.0% | 50.0% | 41.7% | 0.0% | 69.1% | 76.0% | 2/6 | 52.6% | 3/6 | 3/3 | 3/21 |
| gpt-6.3-astra-medium | I1 | 87.5% | 75.0% | 100.0% | 100.0% | 50.0% | 88.9% | 88.9% | 12/12 | 50.0% | 0/6 | 3/3 | 0/21 |
| gpt-6.3-astra-medium | I2+I1 | 95.8% | 91.7% | 100.0% | 100.0% | 83.3% | 98.4% | 100.0% | 15/15 | 94.7% | 1/6 | 3/3 | 0/21 |

每个接口 24 题、12 对，T1/T2/T3 分别为 6/12/6 题。批量互补协议，逐题 API 的理论下界不直接适用。

## 项目结果文件

- results/v22_blind_24_manual_gpt-6.3-astra-medium_I0.jsonl
- results/v22_blind_24_manual_gpt-6.3-astra-medium_I1.jsonl
- results/v22_blind_24_manual_gpt-6.3-astra-medium_I2_I1.jsonl