"""VS Code 终端入口：普通问答保持原样，多步任务显式进入计划。"""
import argparse
import json
from agent import MasterAgent
from providers import ChatAPI, DEFAULT_CONFIG, probe_tool, read_profiles
from research_tools import configure_backends
from workflow import VERSION, demo_backends, run_plan


def show(agent, question):
    try:
        r = agent.answer(question)
    except (RuntimeError, ValueError, TypeError, KeyError) as exc:
        print(f"本次未完成：{exc}")
        return
    for t in r["tool_calls"]:
        print(f"[工具] {t['tool']} → {t['status']}")
    print("Agent:", r["answer"])


def show_plan(agent, goal, args):
    try:
        report = run_plan(agent, goal, reactive=not args.fixed, use_llm=agent.chat_api is not None,
                          is_demo=args.demo)
    except ValueError as exc:
        print(f"本次未完成：{exc}")
        return
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    if args.demo:
        print("[模拟演示] 不使用真实模型，不输出分子性能。")
    print("计划：", " → ".join(s["title"] for s in report["steps"]))
    for step in report["steps"]:
        print(f"[{step['status']}] {step['title']}：{step['detail']}")
    for e in report["react_events"]:
        o = e["observe"]
        print(f"[ReAct] 观察 {o['endpoint']}：{o['status']} → {e['action']}"
              f" → {e.get('tool_status', e['result'])}")
    print("执行状态：", report["status"])


def main():
    parser = argparse.ArgumentParser(description="阻燃剂绿色设计 Agent：问答与有界工作流")
    parser.add_argument("--version", action="version", version=f"v{VERSION}")
    entry = parser.add_mutually_exclusive_group()
    entry.add_argument("--ask", help="单次提问")
    entry.add_argument("--plan", help="执行多步任务")
    backend = parser.add_mutually_exclusive_group()
    backend.add_argument("--mode", choices=("rules", "local", "online"),
                         help="默认 rules；local 只访问本机；online 显式联网")
    backend.add_argument("--llm", action="store_true", help="兼容旧版 AGENT_* 联网配置")
    parser.add_argument("--profile", help="选择配置文件中的服务")
    parser.add_argument("--config", default=DEFAULT_CONFIG, help="模型配置 JSON")
    parser.add_argument("--model", help="本次临时替换配置中的模型 ID")
    parser.add_argument("--list-profiles", action="store_true", help="列出配置，不读取密钥")
    parser.add_argument("--probe-tool", action="store_true", help="验证指定 LLM 的工具调用往返")
    parser.add_argument("--demo", action="store_true", help="执行模拟工具；不会联网")
    parser.add_argument("--fixed", action="store_true", help="执行固定计划，不触发 ReAct")
    parser.add_argument("--json", action="store_true", help="多步计划输出 JSON 轨迹")
    args = parser.parse_args()
    mode = args.mode or "rules"
    if args.demo and (args.llm or mode != "rules" or args.ask or args.probe_tool):
        parser.error("--demo 仅用于模拟计划，不使用 LLM，也不与 --ask 或探针同用。")
    if args.probe_tool and args.ask:
        parser.error("探针不处理用户提问，请去掉 --ask。")
    try:
        if args.list_profiles:
            if args.llm or mode != "rules" or args.profile or args.model or args.probe_tool or args.ask or args.plan or args.demo:
                parser.error("--list-profiles 只与 --config 一起使用。")
            for name, row in read_profiles(args.config).items():
                print(f"{name}｜{row['mode']}｜{row['model']}")
            return
        if args.llm:
            if args.profile or args.model:
                parser.error("旧版 --llm 不接收 --profile/--model，请使用 --mode online。")
            api = ChatAPI.from_env()
        elif mode == "rules":
            if args.profile or args.model:
                parser.error("请显式选择 --mode local 或 --mode online，再指定模型。")
            api = None
        else:
            if not args.profile:
                parser.error("请指定 --profile，用 --list-profiles 可查看。")
            api = ChatAPI.for_profile(mode, args.profile, args.config, args.model)
        if args.probe_tool:
            if api is None or args.plan:
                parser.error("探针只用于明确选择的 LLM，不运行多步计划。")
            print(probe_tool(api))
            return
    except (ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    modules = demo_backends() if args.demo else configure_backends()
    agent = MasterAgent(backends=modules, chat_api=api)
    if args.ask:
        show(agent, args.ask)
        return
    if args.demo or args.plan:
        show_plan(agent, args.plan or "模拟一轮阻燃剂候选评价", args)
        return

    print(f"阻燃剂 Agent v{VERSION}｜" + (f"{api.mode}｜{api.model}" if api else "离线路由（无 LLM）")
          + "｜/tools 工具，/plan <目标> 多步任务，/exit 退出")
    while True:
        try:
            question = input("\n你: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if question in ("/exit", "退出"):
            break
        if question == "/plan":
            print("用法：/plan <目标>")
        elif question.startswith("/plan "):
            show_plan(agent, question[6:], args)
        elif question:
            show(agent, question)


if __name__ == "__main__":
    main()

