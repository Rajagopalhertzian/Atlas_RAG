"""Evaluation gates: compare an EvalRun against configured thresholds.

Loads thresholds from a YAML config file (config/eval_gates.yaml) and checks an
EvalRun against them, returning a GateResult with overall pass/fail and
per-metric check details.

Per-k metrics (recall@k, precision@k, hit rate@k, nDCG@k) use ">=" comparison.
Scalar quality metrics (mean_mrr, pass_rate, citation_validity_rate) use ">=".
Max-rate metrics (max_refusal_rate, max_error_rate) use "<=".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]

from atlasrag.eval.runners import EvalRun


@dataclass
class GateCheck:
    """Result of a single threshold check."""

    metric: str
    actual: float
    threshold: float
    passed: bool
    operator: str  # ">=" or "<="


@dataclass
class GateResult:
    """Result of evaluating an EvalRun against all thresholds."""

    passed: bool
    checks: list[GateCheck] = field(default_factory=list)

    @property
    def failures(self) -> list[GateCheck]:
        return [c for c in self.checks if not c.passed]


def load_gates(path: str | Path) -> dict[str, Any]:
    """Load gate thresholds from a YAML config file."""
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        return {}
    return data


def _compare(actual: float, threshold: float, operator: str) -> bool:
    if operator == ">=":
        return actual >= threshold
    if operator == "<=":
        return actual <= threshold
    raise ValueError(f"unknown gate operator: {operator!r}")


def _mean_k(run: EvalRun, attr: str, k: int) -> float:
    mapping = getattr(run, attr, {}) or {}
    return float(mapping.get(k, 0.0))


def _per_k_checks(run: EvalRun, thr: dict[str, Any]) -> list[GateCheck]:
    """Build per-k retrieval threshold checks (>=)."""
    checks: list[GateCheck] = []

    def add(metric: str, actual: float, threshold: float, operator: str) -> None:
        checks.append(
            GateCheck(
                metric=metric,
                actual=float(actual),
                threshold=float(threshold),
                passed=_compare(float(actual), float(threshold), operator),
                operator=operator,
            )
        )

    per_k = (
        ("mean_recall_at_k", "mean_recall_at_k"),
        ("mean_precision_at_k", "mean_precision_at_k"),
        ("mean_hit_rate", "mean_hit_rate_at_k"),
        ("mean_ndcg_at_k", "mean_ndcg_at_k"),
    )
    for attr, key in per_k:
        if key not in thr:
            continue
        k_thresholds = thr[key]
        if not isinstance(k_thresholds, dict):
            continue
        for k_str, value in k_thresholds.items():
            k = int(k_str)
            actual = _mean_k(run, attr, k)
            add(f"{key}[{k}]", actual, value, ">=")
    return checks


def _scalar_checks(run: EvalRun, thr: dict[str, Any]) -> list[GateCheck]:
    """Build scalar quality threshold checks (>=)."""
    checks: list[GateCheck] = []

    def add(metric: str, actual: float, threshold: float, operator: str) -> None:
        checks.append(
            GateCheck(
                metric=metric,
                actual=float(actual),
                threshold=float(threshold),
                passed=_compare(float(actual), float(threshold), operator),
                operator=operator,
            )
        )

    if "mean_mrr" in thr:
        add("mean_mrr", run.mean_mrr, thr["mean_mrr"], ">=")

    for key in ("pass_rate", "citation_validity_rate"):
        if key in thr:
            add(key, getattr(run, key), thr[key], ">=")
    return checks


def _max_rate_checks(run: EvalRun, thr: dict[str, Any]) -> list[GateCheck]:
    """Build max-rate threshold checks (<=)."""
    checks: list[GateCheck] = []

    def add(metric: str, actual: float, threshold: float, operator: str) -> None:
        checks.append(
            GateCheck(
                metric=metric,
                actual=float(actual),
                threshold=float(threshold),
                passed=_compare(float(actual), float(threshold), operator),
                operator=operator,
            )
        )

    max_rate = (
        ("max_refusal_rate", run.refusal_rate),
        ("max_error_rate", run.error_rate),
    )
    for key, actual in max_rate:
        if key in thr:
            add(key, actual, thr[key], "<=")
    return checks


def check_gates(run: EvalRun, thresholds: dict[str, Any]) -> GateResult:
    """Compare an EvalRun against thresholds.

    Args:
        run: The EvalRun to evaluate.
        thresholds: Threshold dict. May be the full loaded YAML (with a
            ``thresholds`` key) or the thresholds mapping directly.

    Returns:
        GateResult with overall pass/fail and per-metric details.
    """
    thr = thresholds
    if isinstance(thr, dict) and "thresholds" in thr:
        thr = thr["thresholds"]
    if not isinstance(thr, dict):
        thr = {}

    checks: list[GateCheck] = []
    checks.extend(_per_k_checks(run, thr))
    checks.extend(_scalar_checks(run, thr))
    checks.extend(_max_rate_checks(run, thr))

    failures = [c for c in checks if not c.passed]
    return GateResult(passed=len(failures) == 0, checks=checks)
