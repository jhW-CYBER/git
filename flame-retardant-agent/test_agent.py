import unittest

from agent import MasterAgent
from research_tools import ResearchBackends


class FakeRAG:
    def search(self, query):
        return {"status": "ok", "evidence": [{"source": "test-only", "text": query}]}


class AgentTests(unittest.TestCase):
    def test_outline(self):
        agent = MasterAgent()
        r = agent.answer("我的 Agent 框架怎么运行？")
        self.assertIn("[F01]", r["answer"])
        self.assertEqual(r["tool_calls"], [{"tool": "search_project_notes", "status": "ok"}])

    def test_unconnected_modules(self):
        agent = MasterAgent()
        for q, name in (("检索：环氧树脂", "rag_search"),
                        ("生成：候选", "generate_candidates"),
                        ("评价：候选 A，LOI", "evaluate_candidate")):
            r = agent.answer(q)
            self.assertEqual(r["tool_calls"], [{"tool": name, "status": "not_connected"}])
            self.assertIn("未接入", r["answer"])

    def test_invalid_tool_arguments(self):
        agent = MasterAgent()
        self.assertEqual(agent.call("rag_search", {"other": "x"})["status"], "invalid_arguments")
        self.assertEqual(agent.call("unknown", {})["status"], "unknown_tool")

    def test_backend_can_be_swapped(self):
        agent = MasterAgent(ResearchBackends(rag=FakeRAG()))
        r = agent.call("rag_search", {"query": "hello"})
        self.assertEqual(r["evidence"][0]["text"], "hello")
        self.assertIn("test-only", agent.answer("检索：hello")["answer"])

    def test_openai_style_tool_loop_without_network(self):
        def fake_chat(messages, tools):
            self.assertIn("rag_search", [t["function"]["name"] for t in tools])
            if messages[-1]["role"] == "user":
                return {"tool_calls": [{"id": "t1", "type": "function", "function":
                                        {"name": "rag_search", "arguments": '{"query":"LOI"}'}}]}
            self.assertEqual(messages[-1]["tool_call_id"], "t1")
            self.assertIn("not_connected", messages[-1]["content"])
            return {"content": "RAG 尚未接入。"}
        r = MasterAgent(chat_api=fake_chat).answer("查 LOI 文献")
        self.assertIn("未接入", r["answer"])
        self.assertEqual(r["tool_calls"][-1]["tool"], "rag_search")

    def test_trace_reports_only_current_turn_after_history_is_full(self):
        agent = MasterAgent()
        for _ in range(55):
            r = agent.answer("有哪些工具？")
        self.assertEqual(len(r["tool_calls"]), 1)
        self.assertEqual(len(agent.calls), 50)

    def test_recent_calls(self):
        agent = MasterAgent()
        agent.answer("检索：环氧树脂")
        self.assertIn("rag_search（not_connected）", agent.answer("刚才调用了什么？")["answer"])


if __name__ == "__main__":
    unittest.main()

