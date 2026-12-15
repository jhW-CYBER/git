import unittest

from agent import MasterAgent
from workflow import demo_backends, run_plan


def step(report, key):
    return next(s for s in report["steps"] if s["id"] == key)


class FixtureEvaluator:
    def __init__(self, bcf_status="ok"):
        self.bcf_status = bcf_status

    def evaluate(self, candidate, endpoint):
        if endpoint == "BCF" and self.bcf_status != "ok":
            return {"status": self.bcf_status, "applicable": False, "value": -999}
        return {"status": "ok", "applicable": True, "value": 1.0, "unit": "test-only", "source": "fixture"}


class WorkflowTests(unittest.TestCase):
    def fixture(self, status="ok", api=None):
        modules = demo_backends()
        modules.evaluator = FixtureEvaluator(status)
        return MasterAgent(modules, chat_api=api)

    def test_happy_path_does_not_call_react_or_llm(self):
        def must_not_call(*_):
            self.fail("正常路径不应调用 ReAct 大模型")
        report = run_plan(self.fixture(api=must_not_call), "测试", use_llm=True)
        self.assertEqual(report["status"], "plan_complete")
        self.assertEqual(report["react_events"], [])
        self.assertTrue(all(x["status"] == "done" for x in report["steps"]))

    def test_missing_model_stops_before_generation(self):
        agent = MasterAgent()
        r = run_plan(agent, "测试")
        self.assertEqual(step(r, "retrieve")["status"], "blocked")
        self.assertEqual(step(r, "generate")["status"], "skipped")
        self.assertEqual(r["react_events"], [])
        self.assertEqual([c["tool"] for c in agent.calls], ["rag_search"])

    def test_validator_gates_both_evaluators(self):
        agent = self.fixture()
        agent.backends.validator = None
        r = run_plan(agent, "测试")
        self.assertEqual(step(r, "validate")["status"], "blocked")
        self.assertEqual(step(r, "flame")["status"], "skipped")
        self.assertEqual(step(r, "environment")["status"], "skipped")
        self.assertNotIn("evaluate_candidate", [c["tool"] for c in agent.calls])

    def test_ood_triggers_one_lookup_and_no_numeric_claim(self):
        agent = self.fixture("out_of_domain")
        report = run_plan(agent, "测试")
        self.assertEqual(step(report, "flame")["status"], "done")
        self.assertEqual(step(report, "environment")["status"], "unresolved")
        self.assertNotIn("value", report["evaluations"]["BCF"])
        self.assertEqual(len(report["react_events"]), 1)
        self.assertEqual(report["react_events"][0]["action"], "retrieve_evidence")
        self.assertEqual(report["react_events"][0]["tool_status"], "not_found")
        self.assertEqual([c["tool"] for c in agent.calls].count("rag_search"), 2)

    def test_fixed_flow_baseline_does_not_retrieve_again(self):
        agent = self.fixture("out_of_domain")
        report = run_plan(agent, "测试", reactive=False)
        self.assertEqual(report["react_events"], [])
        self.assertEqual([c["tool"] for c in agent.calls].count("rag_search"), 1)
        self.assertEqual(step(report, "environment")["status"], "unresolved")

    def test_live_policy_only_sees_exception_and_can_hold(self):
        seen = []
        def fake_api(messages, tools):
            self.assertFalse(tools)
            seen.append(messages[-1]["content"])
            return {"content": "mark_unresolved"}
        agent = self.fixture("out_of_domain", api=fake_api)
        report = run_plan(agent, "测试", use_llm=True)
        self.assertEqual(len(seen), 1)
        self.assertNotIn("DEMO-A", seen[0])
        self.assertEqual(report["react_events"][0]["action"], "mark_unresolved")
        self.assertEqual([c["tool"] for c in agent.calls].count("rag_search"), 1)

    def test_demo_does_not_disclose_numeric_simulation_values(self):
        r = run_plan(MasterAgent(demo_backends()), "演示", is_demo=True)
        self.assertEqual(r["mode"], "demo")
        self.assertEqual(step(r, "flame")["status"], "done")
        self.assertEqual(len(r["react_events"]), 1)
        self.assertNotIn("value", str(r["evaluations"]))

    def test_rag_context_reaches_generation(self):
        agent = self.fixture()
        class ContextGenerator:
            def generate(self, goal):
                self.goal = goal
                return {"status": "ok", "candidates": [
                    {"id": "DEMO-A", "smiles": "DEMO_ONLY_NOT_SMILES"}]}
        backend = ContextGenerator()
        agent.backends.generator = backend
        run_plan(agent, "原始目标")
        self.assertIn("原始目标", backend.goal)
        self.assertIn("DEMO-ONLY", backend.goal)

    def test_rag_clues_do_not_make_bcf_available(self):
        agent = self.fixture("out_of_domain")
        class Rag:
            def search(self, query):
                return {"status": "ok", "evidence": [{"source": "fixture", "text": "线索"}]}
        agent.backends.rag = Rag()
        r = run_plan(agent, "测试")
        self.assertEqual(r["evaluations"]["BCF"]["status"], "unresolved")
        self.assertIn("evidence", r["react_events"][0])


if __name__ == "__main__":
    unittest.main()

