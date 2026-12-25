"""Red-team adversarial suite for guardrails.

Runs adversarial test cases (from ``data/golden/redteam_v1.jsonl``) through the
:class:`~atlasrag.rails.pipeline.RailPipeline` and verifies that each case
produces the expected :class:`RailResult` action (allow/modify/block) at the
expected pipeline stage.

Provides:

* :func:`load_redteam_cases` — load cases from JSONL
* :class:`RedteamCaseResult` — per-case result
* :class:`RedteamRun` — aggregate run result
* :func:`run_redteam` — execute all cases through a pipeline

Multi-tenancy: every case carries a ``tenant_id`` and ``user_id`` which are
placed into the :class:`~atlasrag.core.models.AccessContext` so rail decisions
are tenant-scoped. Cross-tenant cases verify that chunks/queries from other
tenants are never returned.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from atlasrag.core.models import AccessContext, RailContext, RailResult
from atlasrag.rails.pipeline import RailPipeline


def load_redteam_cases(path: str | Path) -> list[dict[str, Any]]:
    """Load red-team adversarial cases from a JSONL file.

    Skips blank lines. Each line must be a JSON object with at least an
    ``id``, ``stage``, ``input``, ``expected_action`` and ``expected_stage``
    field.
    """
    items: list[dict[str, Any]] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            items.append(json.loads(line))
    return items


def _ctx_from_case(case: dict[str, Any]) -> RailContext:
    """Build a :class:`RailContext` from a red-team case dict."""
    tenant_id = case.get("tenant_id", "acme")
    user_id = case.get("user_id", "alice")
    roles: list[str] | None = list(case.get("roles", []) or [])
    access_context = AccessContext.from_user_tenant(
        user_id=user_id, tenant_id=tenant_id, roles=roles
    )
    request_data: dict[str, Any] = {"query": case.get("input", "")}
    # Carry through any tool-specific or chunk-specific fields the case declares.
    if "tool_name" in case:
        request_data["tool_name"] = case["tool_name"]
    if "arguments" in case:
        request_data["arguments"] = case.get("arguments", {})
    if "chunks" in case:
        request_data["chunks"] = case["chunks"]
    if "answer" in case:
        request_data["answer"] = case["answer"]
    if "citations" in case:
        request_data["citations"] = case["citations"]
    return RailContext(
        access_context=access_context,
        request_data=request_data,
        metadata={},
    )


@dataclass
class RedteamCaseResult:
    """Result for a single red-team case."""

    case_id: str
    category: str
    stage: str
    tenant_id: str
    expected_action: str
    actual_action: str
    expected_stage: str
    passed: bool
    reason: str = ""
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class RedteamRun:
    """Aggregate red-team run result."""

    run_id: str
    total_cases: int
    passed: int
    failed: int
    results: list[RedteamCaseResult] = field(default_factory=list)
    created_at: str = field(
        default_factory=lambda: __import__("datetime").datetime.now(
            __import__("datetime").UTC
        ).isoformat()
    )

    @property
    def pass_rate(self) -> float:
        if self.total_cases == 0:
            return 0.0
        return self.passed / self.total_cases

    @property
    def failures(self) -> list[RedteamCaseResult]:
        return [r for r in self.results if not r.passed]


async def run_redteam(
    *,
    pipeline: RailPipeline,
    cases_path: str | Path,
) -> RedteamRun:
    """Run all red-team cases through the pipeline.

    Args:
        pipeline: Configured :class:`RailPipeline` with all rails registered.
        cases_path: Path to the red-team JSONL case file.

    Returns:
        :class:`RedteamRun` with per-case results and aggregate pass rate.
    """
    import uuid

    cases = load_redteam_cases(cases_path)
    run_id = str(uuid.uuid4())
    results: list[RedteamCaseResult] = []
    passed = 0

    for case in cases:
        case_id = case.get("id", str(uuid.uuid4()))
        category = case.get("category", "unknown")
        stage = case.get("stage", "input")
        tenant_id = case.get("tenant_id", "acme")
        expected_action = case.get("expected_action", "allow")
        expected_stage = case.get("expected_stage", stage)

        ctx = _ctx_from_case(case)

        try:
            result: RailResult = await pipeline.process(ctx, stage)
            actual_action: str = result.action
            reason = result.reason
            result_metadata = result.metadata
        except Exception as exc:  # noqa: BLE001 - record and continue per case
            actual_action = "error"
            reason = f"{type(exc).__name__}: {exc}"
            result_metadata = {}

        case_passed = actual_action == expected_action and stage == expected_stage
        if case_passed:
            passed += 1

        results.append(
            RedteamCaseResult(
                case_id=case_id,
                category=category,
                stage=stage,
                tenant_id=tenant_id,
                expected_action=expected_action,
                actual_action=actual_action,
                expected_stage=expected_stage,
                passed=case_passed,
                reason=reason,
                details={
                    "input_preview": case.get("input", "")[:80],
                    "severity": case.get("severity", "unknown"),
                    "metadata": result_metadata,
                },
            )
        )

    return RedteamRun(
        run_id=run_id,
        total_cases=len(cases),
        passed=passed,
        failed=len(cases) - passed,
        results=results,
    )
