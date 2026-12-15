"""VS Code 终端入口：普通问答保持原样，多步任务显式进入计划。"""
import argparse
import json
from agent import MasterAgent, ChatAPI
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
        report = run_plan(agent, goal, reactive=not args.fixed, use_llm=args.llm,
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
    parser.add_argument("--llm", action="store_true", help="显式启用外部模型 API")
    parser.add_argument("--demo", action="store_true", help="执行模拟工具；不会联网")
    parser.add_argument("--fixed", action="store_true", help="执行固定计划，不触发 ReAct")
    parser.add_argument("--json", action="store_true", help="多步计划输出 JSON 轨迹")
    args = parser.parse_args()
    if args.demo and (args.llm or args.ask):
        parser.error("--demo 仅用于模拟计划，不与 --llm 或 --ask 同用。")
    try:
        api = ChatAPI.from_env() if args.llm else None
    except ValueError as exc:
        parser.error(str(exc))
    modules = demo_backends() if args.demo else configure_backends()
    agent = MasterAgent(backends=modules, chat_api=api)
    if args.ask:
        show(agent, args.ask)
        return
    if args.demo or args.plan:
        show_plan(agent, args.plan or "模拟一轮阻燃剂候选评价", args)
        return

    print(f"阻燃剂 Agent v{VERSION}｜" + ("LLM + 工具" if api else "离线路由")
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

