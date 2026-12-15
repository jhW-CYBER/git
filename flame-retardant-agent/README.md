# 阻燃剂绿色设计 Agent · 问答骨架 V0

这一版只做一件事：跑通「用户提问 → Master Agent 选择工具 → 接收工具结果 → 回答」。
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

## 2. 以后怎么接 RAG、生成模型和评价模型？

只看 research_tools.py。实现对应的方法，再在 configure_backends() 里注入实例：

| 后端 | 方法 | 建议返回字段 |
| --- | --- | --- |
| RAG | search(query) | status、evidence（每条保留 source 和 text） |
| 分子生成 | generate(goal) | status、candidates（每条保留 id 和 smiles） |
| 性质评价 | evaluate(candidate, endpoint) | status、value、unit、source（可另加配方条件和适用域） |

输出必须是能转成 JSON、包含 status 的字典。agent.py 负责标准化错误、注册工具与调用，不绑定具体模型。先接一个模块即可，另外两个继续返回 not_connected。

## 3. 可选：让大模型选工具

仅在明确启用 --llm 时才联网。服务须支持 OpenAI 兼容的 Chat Completions 工具调用；AGENT_API_URL 填完整 HTTPS 接口地址。AGENT_MODEL 填服务商给出的模型 ID，密钥只放在运行环境里，不写入代码或分享给别人。

    $env:AGENT_API_URL = "<服务商的完整 Chat Completions 接口>"
    $env:AGENT_MODEL = "<模型 ID>"
    $env:AGENT_API_KEY = "<密钥>"
    python main.py --llm

启用后问题、有限的会话历史，以及本轮工具输出会发给你指定的服务；本地离线模式不会上传。云端实况未使用密钥测试，协议与工具回传由本地模拟测试覆盖。

## 4. 本地验收与阅读顺序

    python -m unittest -v
    python main.py --ask "我的 Agent 框架怎么运行？"

先读 main.py（输入输出），再读 agent.py 的 answer() 和 call()（路由与执行），最后看 research_tools.py（怎样把方法接进来）。可以先只跑离线版，确认终端实际显示了一次工具调用。

