# 异构组织实验 v3

先读《当上层可以少知道一些-异构组织实验设计.md》。本目录与旧论文分离。Python 3.14 标准库实测。离线默认不触发任何模型调用。frozen.json 包含旧工单、金标准和 8 种模型的 96 份旧派工，仅供主控使用。不要把整个目录作为被试模型的可读工作区。

## 离线复现

~~~powershell
python3.14 engine.py
python3.14 build.py
python3.14 -m unittest -v
~~~

engine.py 生成 dispatch.csv，direct 和 grant_ceiling 均使用理想配置，不是模型执行结果。build.py 生成 design.csv、models.json、packets 和两组 pilot 队列。首次为每个执行模型准备 19 个独立工单（20 次唤醒中有相同输入）。无须 Worker 的事件可能提前产生三个机制行，不代表已跑完。queue.csv 是未答清单，后续继续实验时以对应 score 文件的 pending 为准。要从原目录重建输入，可以运行 python3.14 freeze.py ../v2_eval。脚本仅选 I2+I1，保留源文件 SHA256。

## 启动方式

~~~powershell
python3.14 lab.py --source legacy --router q7 --worker m4 --run pilot
python3.14 lab.py --source legacy --router q7 --worker dsh --run pilot
python3.14 lab.py --source fresh --router q7 --worker m4 --run fresh01
python3.14 lab.py --source fresh --router m4 --worker q7 --run fresh01
python3.14 lab.py --source solo --worker m4 --run single01
~~~

legacy 复用旧派工；fresh 先生成新 Router 任务，接着按真实授权生成 Worker 任务；solo 不分工。加 --case A1-B 可只生成一个事件。每次录入后重复原命令，补齐复核任务。只在 proposals 固定的实验里跨组使用同一 run；独立重复时更换 run。单体不会使用 --router 的模型，即使文件名保留了默认标记。所有离线结果在 sessions/批号 下。

## 手工接入 MiniMax Code、DSH、Gemini、Codex

每个新会话只给 sessions/批号/tasks/模型代号/角色 下的一份 txt 内容，工作区留空。不向被试展示其他会话、原论文、任务编号、目标代码、派工表或验证器。核实界面上显示的确切模型名，保留响应原文，在主控端使用以下命令。示例中的文件名为 7B 派给支付模块的盲包，reply.txt 需为独立会话真实回答。

~~~powershell
python3.14 record.py pilot m4 worker 70fdccece2dbc8 "MiniMax-M4" reply.txt
python3.14 lab.py --source legacy --router q7 --worker m4 --run pilot
~~~

提交文件按摘要绑定，只允许写一次。role 为 router、worker、review、solo。任务要求只输出 JSON，非 JSON 记作无效。候选改动不会触发任意代码执行。score 文件逐事件记录申请、批准、拦截以及失败。实验汇总前核查 answers 下 reported 字段和宿主日志，未知身份或与指定模型不符的结果单列，不得仅凭目录名认定。缺答不计失败也不报完成率，对于未齐的组不作横向比较。

## 可选的单次运行入口

以下命令会消耗相应平台额度。仅在可用凭据、已确认模型和预算下执行。程序不会读取 MiniMax 或 DSH 的登录文件。

~~~powershell
python3.14 dsh_probe.py pilot worker --max-calls 1
python3.14 lab.py --source fresh --router q7 --worker m4 --run fresh01 --max-calls 1
~~~

dsh_probe.py 仅支持本机官方桌面版 CLI，使用临时空目录、只读模式、无审批、独立会话和标准输入。只取待答任务。headless 默认路由为 deepseek-official/deepseek-flash，本地安装目录中的建议名称为 DeepSeek-V4.1-Flash；真实版本仍须核实。官版两个配置试跑都返回 MISSING_CREDENTIAL，未生成实测结果。该入口不是全称模型版本的证明。MiniMax Code 检出 MiniMax-M4 配置，mcode-tools 未就绪，使用手工导入协议。

lab.py 的 --max-calls 仅对 4 个 SiliconFlow 模型代号启用网络。默认从环境变量 SILICONFLOW_API_KEY 取值，未设置才按本机原插件约定读取本地配置；仅发往固定的 api.siliconflow.cn，不跟随重定向。该插件已有配置查询 models 返回 HTTP 401，未发推理。命令上限按本次进程计，重跑会重置；若平台替换模型或返回不支持，保留异常并单列。不要将密钥粘贴到回答、论文、配置快照或命令参数。包内没有登录配置。

## 审计限制

本试验为开发集机制回放，快照有历史选择偏差。脚本无法代替真实平台核对实际版本、隐藏提示、工具调用、全过程延迟和计费。模型间的同成本比较需要额外宿主日志。运行时不得把含金标准的数据目录共享给 Worker。项目未接入真实生产权限，bounded 只在内存中的枚举配置生效。
