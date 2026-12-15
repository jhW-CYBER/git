"""VS Code 终端入口。"""
import argparse
from agent import MasterAgent, ChatAPI
from research_tools import configure_backends


def show(agent, question):
    try:
        r = agent.answer(question)
    except (RuntimeError, ValueError, TypeError, KeyError) as exc:
        print(f"本次未完成：{exc}")
        return
    for t in r["tool_calls"]:
        print(f"[工具] {t['tool']} → {t['status']}")
    print("Agent:", r["answer"])


def main():
    parser = argparse.ArgumentParser(description="阻燃剂绿色设计 Agent：问答骨架")
    parser.add_argument("--ask", help="单次提问")
    parser.add_argument("--llm", action="store_true", help="显式启用外部模型 API")
    args = parser.parse_args()
    try:
        api = ChatAPI.from_env() if args.llm else None
    except ValueError as exc:
        parser.error(str(exc))
    agent = MasterAgent(backends=configure_backends(), chat_api=api)
    if args.ask:
        show(agent, args.ask)
        return
    print("阻燃剂 Agent｜" + ("LLM + 工具" if api else "离线路由") + "｜/tools 查看工具，/exit 退出")
    while True:
        try:
            question = input("\n你: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if question in ("/exit", "退出"):
            break
        if question:
            show(agent, question)


if __name__ == "__main__":
    main()

