# 阻燃剂绿色设计 Agent · v0.1

保留 V0 的「用户提问 → 选工具 → 回答」。v0.1 为显式启动的多步研究任务加入 Plan-and-Execute 和条件式 ReAct。
没有分子数据集、模型训练、候选筛查或实验验证。三类科研模块是可替换接口，不返回虚构结果。

## 1. 在 Windows 的 VS Code 里运行

解压 ZIP。用 VS Code 打开解压后的文件夹，在内置 PowerShell 终端运行：

    python main.py

Python 3.10+，不需要 pip install 或 API Key。默认用本地关键词和明确指令做路由，不假装成大模型。输入 /exit 退出。

| 可以问什么 | 会调用哪个工具 |
| --- | --- |
| 我的 Agent 框架怎么运行？ | search_project_notes：读几条内置项目说明，不查论文 |
| 有哪些工具？ | tool_status：列出工具接入状态 |
| 检索：环氧树脂有机磷阻燃剂的 LOI 论文 | rag_search：现在返回尚未接入 |
| 生成：保留现有骨架，提出候选 | generate_candidates：现在返回尚未接入 |
| 评价：候选 A，LOI | evaluate_candidate：现在返回尚未接入 |
| 刚才调用了什么？ | recent_tool_calls：读本会话调用记录 |

终端会显示 [工具] 工具名 → 状态。会话记忆只在内存，退出后不会保存。要跳过路由，直接验收某个接口，可以输入：

    /call rag_search {"query":"环氧树脂阻燃剂"}
    /call generate_candidates {"goal":"生成候选"}
    /call evaluate_candidate {"candidate":"候选 A","endpoint":"LOI"}

## 2. v0.1 怎么看计划和反馈？

    python main.py --version
    python main.py --demo
    python main.py --demo --fixed
    python main.py --demo --json
    python main.py --plan "梳理固定配方下的阻燃和环境评价"

也可以在交互终端输入 /plan 后接目标。普通问题不进计划。
**全局计划**由代码给出已知依赖：证据 → 候选 → 校验 → 两项评价 → 汇总。当前先后调 LOI 与 BCF，二者逻辑独立。结构未通过则两项均跳过。每步记录状态。
**条件式 ReAct**只在评价缺证、找不到结果或超出适用域等异常时启动：观察状态，决定补检或暂缓，记录复核结果。每个任务最多补检一次。补查命中只作为待核对线索，不自动当作可信预测值。工具未接入时照实标记，正常路径不触发 ReAct。
**演示可比较**：--demo 用模拟模块演示 BCF 域外；--demo --fixed 关闭 ReAct，走同一个计划和工具。它们不会联网或输出实际性能数值。真实后端未接入时，--plan 会在检索处停止。
启用 --llm 且走计划时，只有异常节点可以让模型从两种固定动作中选择；全局计划、适用域门槛及工具预算仍由代码控制。

## 3. 以后怎么接 RAG、生成模型和评价模型？

只看 research_tools.py。实现对应的方法，再在 configure_backends() 里注入实例：

| 后端 | 方法 | 建议返回字段 |
| --- | --- | --- |
| RAG | search(query) | status、evidence（每条保留 source 和 text） |
| 分子生成 | generate(goal) | status、candidates（每条保留 id 和 smiles） |
| 结构校验（可单接） | validate(candidate, smiles) | status、valid（显式布尔值） |
| 性质评价 | evaluate(candidate, endpoint) | status、适用域 applicable（布尔值）、value、unit、source |

输出必须是能转成 JSON、包含 status 的字典。agent.py 负责标准化错误、注册工具与调用，不绑定具体模型。后端可逐个接入；候选生成器在 v0.1 演示中应返回一个候选，不自动挑选或排序。

## 4. 可选：让大模型选工具

仅在明确启用 --llm 时才联网。服务须支持 OpenAI 兼容的 Chat Completions 工具调用；AGENT_API_URL 填完整 HTTPS 接口地址。AGENT_MODEL 填服务商给出的模型 ID，密钥只放在运行环境里，不写入代码或分享给别人。

    $env:AGENT_API_URL = "<服务商的完整 Chat Completions 接口>"
    $env:AGENT_MODEL = "<模型 ID>"
    $env:AGENT_API_KEY = "<密钥>"
    python main.py --llm

启用后问题、有限的会话历史，以及本轮工具输出会发给你指定的服务；本地离线模式不会上传。云端实况未使用密钥测试，协议与工具回传由本地模拟测试覆盖。

## 5. 本地验收与阅读顺序

    python -m unittest -v
    python main.py --ask "我的 Agent 框架怎么运行？"

先读 main.py（输入输出），再读 agent.py 的 answer() 和 call()（路由与执行），最后看 research_tools.py（怎样把方法接进来）。可以先只跑离线版，确认终端实际显示了一次工具调用。


多步调度和反馈看 workflow.py；测试看 test_workflow.py。在线 API 仍仅以本地模拟的方式测试。
