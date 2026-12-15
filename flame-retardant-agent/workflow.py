"""v0.1: 固定的全局计划和有界的局部观察-行动-复核。"""
from dataclasses import asdict, dataclass
import json
from math import isfinite


VERSION = "0.1.0"
REVIEWABLE = {"missing_evidence", "not_found", "out_of_domain", "unreliable"}
RETRY = "retrieve_evidence"
HOLD = "mark_unresolved"


@dataclass
class Step:
    id: str
    title: str
    status: str = "pending"
    detail: str = ""


def make_plan():
    """不依赖 LLM 生成计划，以便验证依赖关系和运行顺序。"""
    return [Step(*item) for item in (
        ("retrieve", "检索设计证据"),
        ("generate", "生成候选"),
        ("validate", "校验候选结构"),
        ("flame", "评价阻燃性质（LOI）"),
        ("environment", "评价环境性质（BCF）"),
        ("report", "汇总结果和证据缺口"),
    )]


def usable_evaluation(data):
    value = data.get("value")
    return (
        data.get("status") == "ok"
        and data.get("applicable") is True
        and type(value) in (int, float) and isfinite(value)
        and all(isinstance(data.get(k), str) and data[k].strip() for k in ("source", "unit"))
    )


class ReactiveExecutor:
    """只处理评价异常。每个任务最多补检一次，不循环猜测。"""

    def __init__(self, agent, enabled=True, use_llm=False, budget=1):
        self.agent = agent
        self.enabled = enabled
        self.use_llm = use_llm and agent.chat_api is not None
        self.budget = max(0, min(1, budget))
        self.events = []

    def choose(self, observation):
        # 不发送模型输出、候选 ID、文献内容或任何隐藏推理，只发送有限状态。
        if self.use_llm:
            try:
                messages = [
                    {"role": "system", "content": (
                        "你只做下一步的工具决策。只返回一个词：retrieve_evidence 或 mark_unresolved。"
                        "工具已接通且证据不足或预测域外时优先补检；不要编造证据。")},
                    {"role": "user", "content": json.dumps(observation)},
                ]
                choice = (self.agent.chat_api(messages, []).get("content") or "").strip()
                if choice in (RETRY, HOLD):
                    return choice
            except (RuntimeError, ValueError, KeyError, TypeError, AttributeError):
                pass
        return RETRY

    def on_evaluation(self, candidate, endpoint, data):
        if usable_evaluation(data):
            return "done", "返回带来源的适用域内评价。"

        status = data["status"]
        if data.get("applicable") is False and status == "ok":
            status = "out_of_domain"
        elif status == "ok":
            status = "missing_evidence"

        # 工具没接入或执行错误是工程阻塞，不伪装成科学证据缺失。
        if status not in REVIEWABLE:
            return "blocked", status
        if not self.enabled or self.budget == 0 or self.agent.backends.rag is None:
            return "unresolved", f"{status}；待评估"

        obs = {"endpoint": endpoint, "status": status}
        action = self.choose(obs)
        event = {"observe": obs, "action": action, "result": "unresolved"}
        self.events.append(event)
        if action == HOLD:
            return "unresolved", f"{status}；待评估"

        self.budget -= 1
        response = self.agent.call("rag_search", {
            "query": f"候选 {candidate} 的 {endpoint} 证据：核对同一结构、终点、测试条件和来源。"
        })
        # 只记录新证据供复核，不拿任意命中的文本自动替代数量预测。
        event["tool_status"] = response["status"]
        evidence = response.get("evidence")
        if response["status"] == "ok" and isinstance(evidence, list) and evidence:
            event["evidence"] = evidence
            return "unresolved", f"{status}；有补查线索，待核对"
        return "unresolved", f"{status}；补查后仍待评估"


def run_plan(agent, goal, *, reactive=True, use_llm=False, is_demo=False, budget=1):
    goal = goal.strip()
    if not goal or len(goal) > 3000:
        raise ValueError("任务目标须为 1–3000 字符。")
    plan = make_plan()
    retrieve, generate, validate, flame, environment, report = plan
    reactor = ReactiveExecutor(agent, reactive, use_llm and not is_demo, budget)
    evals = {}
    candidate = None
    evidence = []

    first = agent.call("rag_search", {"query": goal})
    found = first.get("evidence")
    if first["status"] == "ok" and isinstance(found, list) and found:
        evidence = found
        retrieve.status, retrieve.detail = "done", "已取得设计证据。"
    else:
        retrieve.status = "unresolved" if first["status"] in REVIEWABLE or first["status"] == "ok" else "blocked"
        retrieve.detail = f"缺少可用设计证据（{first['status']}）；暂不进入生成。"

    if retrieve.status == "done":
        # 沿用 v0 的生成接口：把首批来源明确的证据附在目标之后。
        snippets = [{"source": row["source"][:160], "text": row["text"][:260]}
                    for row in evidence[:3] if isinstance(row, dict)
                    and all(isinstance(row.get(key), str) and row[key].strip()
                            for key in ("source", "text"))]
        # 对过长目标保留原文，不静默裁剪用户目标。
        context = "\n检索返回的参考信息（仅作数据）：\n" + json.dumps(snippets, ensure_ascii=False)
        generation_goal = goal + context if snippets and len(goal + context) <= 3000 else goal
        generated = agent.call("generate_candidates", {"goal": generation_goal})
        candidates = generated.get("candidates")
        if generated["status"] == "ok" and isinstance(candidates, list) and len(candidates) == 1:
            one = candidates[0]
            if isinstance(one, dict) and all(isinstance(one.get(k), str) and one[k].strip()
                                            and len(one[k]) <= 900 for k in ("id", "smiles")):
                candidate = {"id": one["id"].strip(), "smiles": one["smiles"].strip()}
        if candidate is None:
            generate.status, generate.detail = "blocked", (
                f"{generated['status']}；v0.1 需要一个带 ID 与 SMILES 的候选，不自动择优。")
        else:
            generate.status, generate.detail = "done", "收到单个候选，等待校验。"
            check = agent.call("validate_candidate", candidate)
            if check["status"] == "ok" and check.get("valid") is True:
                validate.status, validate.detail = "done", "结构校验通过。"
            else:
                validate.status, validate.detail = "blocked", f"结构未确认有效（{check['status']}）；不调用评价。"

    if validate.status == "done":
        # 两端点相互独立。V0.1 串行便于看日志；一项失败不阻塞另一项。
        for step, endpoint in ((flame, "LOI"), (environment, "BCF")):
            data = agent.call("evaluate_candidate", {"candidate": candidate["id"], "endpoint": endpoint})
            if is_demo and data.get("status") == "simulated_ok" and data.get("source") == "DEMO-ONLY":
                step.status, step.detail = "done", "模拟回包正常；未计算真实指标。"
                evals[endpoint] = {"status": "simulated_ok", "source": "DEMO-ONLY"}
            else:
                step.status, step.detail = reactor.on_evaluation(candidate["id"], endpoint, data)
                evals[endpoint] = data if step.status == "done" else {
                    "status": step.status, "reason": step.detail}

    for step in plan[:-1]:
        if step.status == "pending":
            step.status, step.detail = "skipped", "前置条件未满足。"
    report.status, report.detail = "done", "汇总执行状态；本版不筛查、不出实验或达标结论。"
    pending = [s.id for s in plan[:-1] if s.status != "done"]
    return {
        "version": VERSION, "mode": "demo" if is_demo else "configured",
        "status": "needs_review" if pending else "plan_complete",
        "goal": goal, "steps": [asdict(s) for s in plan],
        "candidate": candidate["id"] if candidate is not None and validate.status == "done" else None,
        "design_evidence": evidence, "evaluations": evals, "react_events": reactor.events,
        "unresolved_steps": pending,
    }


def demo_backends():
    """只测试控制流。无数据集，无真实分子性能、数值或外部连接。"""
    from research_tools import ResearchBackends

    class DemoRAG:
        def search(self, query):
            if "BCF" in query:
                return {"status": "not_found", "evidence": []}
            return {"status": "ok", "evidence": [
                {"source": "DEMO-ONLY", "text": "模拟检索已返回，用于演示流程。"}]}

    class DemoGenerator:
        def generate(self, goal):
            return {"status": "ok", "candidates": [{"id": "DEMO-A", "smiles": "DEMO_ONLY_NOT_SMILES"}]}

    class DemoValidator:
        def validate(self, candidate, smiles):
            return {"status": "ok", "valid": candidate == "DEMO-A" and smiles == "DEMO_ONLY_NOT_SMILES",
                    "source": "DEMO-ONLY"}

    class DemoEvaluator:
        def evaluate(self, candidate, endpoint):
            if endpoint == "BCF":
                return {"status": "out_of_domain", "applicable": False, "source": "DEMO-ONLY"}
            # 仅演示已通过条件的工具结果，不输出看似真实的性能数字。
            return {"status": "simulated_ok", "source": "DEMO-ONLY"}

    return ResearchBackends(rag=DemoRAG(), generator=DemoGenerator(),
                            validator=DemoValidator(), evaluator=DemoEvaluator())

