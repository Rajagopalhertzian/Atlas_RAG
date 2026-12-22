"""Tests for eval/judge.py - rubric-based LLM judge.

TDD: tests written first, then implementation.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from atlasrag.core.interfaces import CostLedger, CostLedgerEntry, LLMClient, LLMRequest, LLMResponse
from atlasrag.eval.judge import JudgeResult, judge_answer


class FakeJudgeLLM(LLMClient):
    """Fake LLM that returns structured judge scores."""

    def __init__(self, score: float = 0.8, reasoning: str = "good answer"):
        self.score = score
        self.reasoning = reasoning
        self.call_count = 0
        self.last_request: LLMRequest | None = None

    @property
    def provider_name(self) -> str:
        return "openai"

    @property
    def model_id(self) -> str:
        return "gpt-4o-mini"

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.call_count += 1
        self.last_request = request
        return LLMResponse(
            text=f'{{"score": {self.score}, "reasoning": "{self.reasoning}"}}',
            model="gpt-4o-mini",
            latency_ms=50,
            usage={"input_tokens": 100, "output_tokens": 50},
        )

    async def stream(self, request: LLMRequest):  # type: ignore[override]
        self.call_count += 1
        self.last_request = request
        yield f'{{"score": {self.score}, "reasoning": "{self.reasoning}"}}'


class FakeCostLedger(CostLedger):
    """Fake cost ledger for judge tests."""

    def __init__(self):
        self.entries: list[CostLedgerEntry] = []

    async def record(self, entry: CostLedgerEntry) -> None:
        self.entries.append(entry)

    async def get_tenant_costs(self, tenant_id, start, end):  # type: ignore[override]
        return [e for e in self.entries if e.tenant_id == tenant_id]

    async def get_user_costs(self, tenant_id, user_id, start, end):  # type: ignore[override]
        return [e for e in self.entries if e.tenant_id == tenant_id and e.user_id == user_id]


@pytest.fixture
def cost_ledger():
    return FakeCostLedger()


@pytest.fixture
def judge_llm():
    return FakeJudgeLLM(score=0.85, reasoning="Answer is accurate and well-cited")


@pytest.fixture
def rubric():
    return [
        {"name": "factual_accuracy", "description": "Answer is factually correct", "weight": 0.4},
        {"name": "citation_quality", "description": "Citations reference correct sources", "weight": 0.3},
        {"name": "completeness", "description": "Answer fully addresses the question", "weight": 0.3},
    ]


class TestJudgeAnswer:
    """Test the judge_answer function."""

    @pytest.mark.asyncio
    async def test_returns_judge_result(self, judge_llm, cost_ledger, rubric):
        result = await judge_answer(
            question="What is the PTO policy?",
            answer="Employees get 15 days PTO per year [1].",
            rubric=rubric,
            llm_client=judge_llm,
            cost_ledger=cost_ledger,
            tenant_id="acme",
            user_id="alice",
            trace_id=str(uuid4()),
        )
        assert isinstance(result, JudgeResult)
        assert result.score == 0.85
        assert result.reasoning == "Answer is accurate and well-cited"
        assert 0.0 <= result.score <= 1.0

    @pytest.mark.asyncio
    async def test_records_cost(self, judge_llm, cost_ledger, rubric):
        trace_id = str(uuid4())
        await judge_answer(
            question="What is the PTO policy?",
            answer="15 days PTO [1].",
            rubric=rubric,
            llm_client=judge_llm,
            cost_ledger=cost_ledger,
            tenant_id="acme",
            user_id="alice",
            trace_id=trace_id,
        )
        assert len(cost_ledger.entries) == 1
        entry = cost_ledger.entries[0]
        assert entry.tenant_id == "acme"
        assert entry.user_id == "alice"
        assert entry.trace_id == trace_id
        assert entry.model_role == "judge"
        assert entry.provider == "openai"
        assert entry.model == "gpt-4o-mini"

    @pytest.mark.asyncio
    async def test_uses_judge_role(self, judge_llm, cost_ledger, rubric):
        await judge_answer(
            question="Q",
            answer="A",
            rubric=rubric,
            llm_client=judge_llm,
            cost_ledger=cost_ledger,
            tenant_id="acme",
            user_id="alice",
            trace_id=str(uuid4()),
        )
        assert judge_llm.last_request is not None
        assert judge_llm.last_request.role == "judge"

    @pytest.mark.asyncio
    async def test_threshold_pass(self, judge_llm, cost_ledger, rubric):
        judge_llm.score = 0.9
        result = await judge_answer(
            question="Q",
            answer="A",
            rubric=rubric,
            llm_client=judge_llm,
            cost_ledger=cost_ledger,
            tenant_id="acme",
            user_id="alice",
            trace_id=str(uuid4()),
            threshold=0.8,
        )
        assert result.passed is True

    @pytest.mark.asyncio
    async def test_threshold_fail(self, judge_llm, cost_ledger, rubric):
        judge_llm.score = 0.5
        result = await judge_answer(
            question="Q",
            answer="A",
            rubric=rubric,
            llm_client=judge_llm,
            cost_ledger=cost_ledger,
            tenant_id="acme",
            user_id="alice",
            trace_id=str(uuid4()),
            threshold=0.8,
        )
        assert result.passed is False

    @pytest.mark.asyncio
    async def test_default_threshold(self, judge_llm, cost_ledger, rubric):
        judge_llm.score = 0.7
        result = await judge_answer(
            question="Q",
            answer="A",
            rubric=rubric,
            llm_client=judge_llm,
            cost_ledger=cost_ledger,
            tenant_id="acme",
            user_id="alice",
            trace_id=str(uuid4()),
        )
        assert result.passed is True  # 0.7 >= default 0.7

    @pytest.mark.asyncio
    async def test_includes_rubric_in_prompt(self, judge_llm, cost_ledger, rubric):
        await judge_answer(
            question="Q",
            answer="A",
            rubric=rubric,
            llm_client=judge_llm,
            cost_ledger=cost_ledger,
            tenant_id="acme",
            user_id="alice",
            trace_id=str(uuid4()),
        )
        assert judge_llm.last_request is not None
        prompt_text = str(judge_llm.last_request.messages)
        assert "factual_accuracy" in prompt_text
        assert "citation_quality" in prompt_text


class TestJudgeResult:
    """Test JudgeResult model."""

    def test_score_bounds(self):
        """Score must be in [0, 1]."""
        result = JudgeResult(score=0.5, reasoning="ok", passed=True)
        assert 0.0 <= result.score <= 1.0

    def test_default_passed(self):
        """Default passed is False."""
        result = JudgeResult(score=0.5, reasoning="ok")
        assert result.passed is False

    def test_criteria_scores_default(self):
        """Default criteria_scores is empty dict."""
        result = JudgeResult(score=0.5, reasoning="ok")
        assert result.criteria_scores == {}
