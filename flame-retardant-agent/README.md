# 阻燃剂绿色设计 Agent · v0.2

保留 V0 的「用户提问 → 选工具 → 回答」。v0.1 为显式启动的多步研究任务加入 Plan-and-Execute 和条件式 ReAct；v0.2 在不改科研模块的前提下增加三种模型运行方式。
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

## 4. v0.2 选择运行方式

三种方式共用同一套工具注册和计划执行代码。失败只报错，不会换模型、换厂商或自动联网。

| 方式 | 命令 | 使用范围 |
| --- | --- | --- |
| 规则离线 | python main.py | 无模型、无网络连接 |
| 本地 LLM | python main.py --mode local --profile ollama --model "<本地模型ID>" | 只连回环地址，不传云端密钥，不走 HTTP 代理 |
| 联网 LLM | python main.py --mode online --profile deepseek | 连接所选厂商，使用该配置指定的环境变量密钥 |

用 python main.py --list-profiles 查看名字。不需要修改 Python 源码：复制 profiles.example.json 为 profiles.local.json，按示例新增/替换 mode、url、model、key_env，再加 --config profiles.local.json --profile <名字>。也可以用 --model 临时更换模型。url 写到 /chat/completions；当前只支持 OpenAI 兼容的 Chat Completions 协议，原生其他协议需另做适配器。不要把 API Key 填进 JSON、源码或 Git。

**本地**：启动 Ollama 或 LM Studio，提前下载并选择确实在本机运行、支持工具调用的模型；LM Studio 用 --profile lmstudio。此程序不会检查本地服务内部是否另行访问网络。严格断网时用已下载的模型、关闭该服务的云端功能，并在断网环境执行探针。

**联网**：例如用 DeepSeek 配置时，在当前终端设置 DEEPSEEK_API_KEY；设置后不要把终端截图或日志公开。它默认使用兼容工具调用的非思考配置。运行 --mode online --profile deepseek --model <模型ID> 可临时换型号。其他兼容厂商配置各自独立的 key_env。

**验收工具调用**：先在所选命令后加 --probe-tool。例如：

    python main.py --mode local --profile ollama --model "<本地模型ID>" --probe-tool
    python main.py --mode online --profile deepseek --probe-tool

探针只发一条合成问题，要求模型调用 tool_ping，再检查模型能否收到工具回包。能聊天不代表能调用工具。联网方式会把问题、有限会话历史和工具结果发给选定的厂商；不要用未公开数据做试跑。目前上线厂商和本地真模型需要你自己的环境验证；自动测试用模拟响应覆盖协议、密钥隔离及切换。

参考：[Ollama OpenAI 兼容接口](https://github.com/ollama/ollama/blob/main/docs/api/openai-compatibility.mdx) · [LM Studio 工具调用](https://lmstudio.ai/docs/developer/openai-compat/tools) · [DeepSeek 工具调用](https://api-docs.deepseek.com/guides/tool_calls/)。

## 5. 本地验收与阅读顺序

    python -m unittest -v
    python main.py --ask "我的 Agent 框架怎么运行？"

先读 main.py（输入输出），再读 agent.py 的 answer() 和 call()（路由与执行），最后看 research_tools.py（怎样把方法接进来）。可以先只跑离线版，确认终端实际显示了一次工具调用。


多步调度和反馈看 workflow.py；测试看 test_workflow.py。在线 API 仍仅以本地模拟的方式测试。
