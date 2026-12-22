"""Rubric-based LLM judge for answer evaluation.

Uses a different provider family than the generator (per M2 plan) to avoid
self-evaluation bias. Returns structured scores with reasoning.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

from atlasrag.core.interfaces import CostLedger, CostLedgerEntry, LLMClient
from atlasrag.core.models import LLMRequest, LLMResponse


class JudgeResult:
    """Result of evaluating an answer against a rubric."""

    def __init__(
        self,
        score: float,
        reasoning: str,
        criteria_scores: dict[str, float] | None = None,
        passed: bool = False,
    ) -> None:
        self.score = max(0.0, min(1.0, score))
        self.reasoning = reasoning
        self.criteria_scores = criteria_scores or {}
        self.passed = passed


def _build_judge_prompt(question: str, answer: str, rubric: list[dict[str, Any]]) -> str:
    """Build the judge prompt with rubric criteria."""
    criteria_lines = []
    for criterion in rubric:
        name = criterion.get("name", "unnamed")
        desc = criterion.get("description", "")
        weight = criterion.get("weight", 1.0)
        criteria_lines.append(f"  - {name} (weight {weight}): {desc}")

    criteria_text = "\n".join(criteria_lines)

    return f"""
You are an impartial judge evaluating RAG answer quality. Score the answer on each criterion.

QUESTION:
{question}

ANSWER:
{answer}

RUBRIC:
{criteria_text}

Instructions:
- Score each criterion from 0.0 to 1.0.
- Compute a weighted overall score using the criterion weights.
- Return JSON only: {{
    "score": <0.0-1.0>,
    "reasoning": "<brief explanation>",
    "criteria_scores": {{"<name>": <0.0-1.0>, ...}}
}}

Respond with valid JSON only, no markdown fences.
""".strip()


def _parse_judge_response(text: str) -> tuple[float, str, dict[str, float]]:
    """Parse the judge LLM's JSON response.

    Returns (score, reasoning, criteria_scores).
    Falls back to score=0.0 if parsing fails.
    """
    try:
        data = json.loads(text)
        score = float(data.get("score", 0.0))
        reasoning = str(data.get("reasoning", ""))
        criteria_scores = {
            str(k): float(v) for k, v in data.get("criteria_scores", {}).items()
        }
    except (json.JSONDecodeError, ValueError, TypeError):
        return 0.0, "Failed to parse judge response", {}
    else:
        return score, reasoning, criteria_scores


async def judge_answer(
    question: str,
    answer: str,
    rubric: list[dict[str, Any]],
    llm_client: LLMClient,
    cost_ledger: CostLedger,
    tenant_id: str,
    user_id: str,
    trace_id: str | UUID,
    threshold: float = 0.7,
) -> JudgeResult:
    """Evaluate an answer against a rubric using an LLM judge.

    Args:
        question: The user's question.
        answer: The RAG-generated answer to evaluate.
        rubric: List of criterion dicts with name, description, weight.
        llm_client: LLM client configured for the judge role.
        cost_ledger: Cost ledger for recording the evaluation.
        tenant_id: Tenant ID for cost tracking.
        user_id: User ID for cost tracking.
        trace_id: Trace ID for cost tracking.
        threshold: Score threshold for "passed" (default 0.7).

    Returns:
        JudgeResult with score, reasoning, criteria_scores, and passed flag.
    """
    prompt = _build_judge_prompt(question, answer, rubric)

    request = LLMRequest(
        role="judge",
        messages=[{"role": "user", "content": prompt}],
        response_schema={
            "type": "object",
            "properties": {
                "score": {"type": "number", "minimum": 0, "maximum": 1},
                "reasoning": {"type": "string"},
                "criteria_scores": {"type": "object"},
            },
            "required": ["score", "reasoning"],
        },
        temperature=0.0,
        max_tokens=400,
    )

    response: LLMResponse = await llm_client.generate(request)
    score, reasoning, criteria_scores = _parse_judge_response(response.text)

    # Record cost
    entry = CostLedgerEntry(
        id=uuid4(),
        tenant_id=tenant_id,
        user_id=user_id,
        trace_id=str(trace_id),
        model_role="judge",
        provider=llm_client.provider_name,
        model=llm_client.model_id,
        input_tokens=response.usage.get("input_tokens", 0),
        output_tokens=response.usage.get("output_tokens", 0),
        estimated_cost_usd=0.0,  # Will be filled by billing integration
    )
    await cost_ledger.record(entry)

    passed = score >= threshold
    return JudgeResult(
        score=score,
        reasoning=reasoning,
        criteria_scores=criteria_scores,
        passed=passed,
    )
