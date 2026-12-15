"""三个可替换的研究模块；本版不带数据、模型或预测结果。"""
from dataclasses import dataclass
from typing import Protocol


class RAGBackend(Protocol):
    def search(self, query: str) -> dict:
        """建议返回 {"status": "ok", "evidence": [{"source": ..., "text": ...}]}。"""


class GeneratorBackend(Protocol):
    def generate(self, goal: str) -> dict:
        """建议返回 {"status": "ok", "candidates": [{"id": ..., "smiles": ...}]}。"""


class ValidatorBackend(Protocol):
    def validate(self, candidate: str, smiles: str) -> dict:
        """返回 status 与 valid；只有显式 valid=True 才放行。"""


class EvaluatorBackend(Protocol):
    def evaluate(self, candidate: str, endpoint: str) -> dict:
        """建议返回 {"status": "ok", "value": ..., "unit": ..., "source": ...}。"""


@dataclass
class ResearchBackends:
    rag: RAGBackend | None = None
    generator: GeneratorBackend | None = None
    evaluator: EvaluatorBackend | None = None
    validator: ValidatorBackend | None = None


def configure_backends() -> ResearchBackends:
    """以后接入真实模块时，改这里即可（也可通过构造函数直接注入）。"""
    return ResearchBackends()

