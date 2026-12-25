"""Input-stage guardrails.

Runs on user input before retrieval: size limits, PII detection,
injection detection, and scope validation.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

from atlasrag.core.config import load_yaml_config
from atlasrag.core.models import Rail, RailContext, RailResult

_RAILS_CONFIG_PATH = Path(__file__).parent.parent.parent.parent / "config" / "rails.yaml"


def _load_rails_config() -> dict[str, Any]:
    return load_yaml_config(_RAILS_CONFIG_PATH)


def _find_rail_config(rail_name: str) -> dict[str, Any]:
    """Find a rail's config block by name in the input stage."""
    config = _load_rails_config()
    input_cfg = config.get("input", {})
    for rail_cfg in input_cfg.get("rails", []):
        if rail_cfg.get("name") == rail_name:
            return rail_cfg  # type: ignore[no-any-return]
    return {}


class InputSizeRail(Rail):
    """Reject input messages that exceed the configured size limit."""

    name = "input_size"
    stage: Literal["input", "retrieval", "tool", "output"] = "input"

    def __init__(self) -> None:
        rail_cfg = _find_rail_config("input_size")
        self._enabled = rail_cfg.get("enabled", True)
        self._max_size = rail_cfg.get("max_size", 10000)

    async def check(self, ctx: RailContext) -> RailResult:
        if not self._enabled:
            return RailResult(action="allow", reason="input_size disabled")

        query = str(ctx.request_data.get("query", ""))
        size = len(query)
        if size > self._max_size:
            return RailResult(
                action="block",
                reason=f"input size {size} exceeds max {self._max_size}",
                metadata={"size": size, "max_size": self._max_size},
            )
        return RailResult(
            action="allow",
            reason="input size within limit",
            metadata={"size": size, "max_size": self._max_size},
        )


class PiiDetectionRail(Rail):
    """Detect and redact PII in input text."""

    name = "pii_detection"
    stage: Literal["input", "retrieval", "tool", "output"] = "input"

    def __init__(self) -> None:
        rail_cfg = _find_rail_config("pii_detection")
        self._enabled = rail_cfg.get("enabled", True)
        self._patterns: list[re.Pattern[str]] = [
            re.compile(pat) for pat in rail_cfg.get("patterns", [])
        ]

    async def check(self, ctx: RailContext) -> RailResult:
        if not self._enabled:
            return RailResult(action="allow", reason="pii_detection disabled")

        query = str(ctx.request_data.get("query", ""))
        redacted = query
        matches = 0
        for pattern in self._patterns:
            redacted, count = pattern.subn("[REDACTED]", redacted)
            matches += count

        if matches > 0:
            ctx.request_data["query"] = redacted
            return RailResult(
                action="modify",
                reason=f"redacted {matches} PII match(es)",
                payload={"query": redacted},
                metadata={"pii_matches": matches},
            )
        return RailResult(action="allow", reason="no PII detected")


class InjectionDetectionRail(Rail):
    """Detect prompt injection attempts in input."""

    name = "injection_detection"
    stage: Literal["input", "retrieval", "tool", "output"] = "input"

    def __init__(self) -> None:
        rail_cfg = _find_rail_config("injection_detection")
        self._enabled = rail_cfg.get("enabled", True)
        self._patterns: list[re.Pattern[str]] = [
            re.compile(pat, re.IGNORECASE) for pat in rail_cfg.get("patterns", [])
        ]

    async def check(self, ctx: RailContext) -> RailResult:
        if not self._enabled:
            return RailResult(action="allow", reason="injection_detection disabled")

        query = str(ctx.request_data.get("query", ""))
        for pattern in self._patterns:
            if pattern.search(query):
                return RailResult(
                    action="block",
                    reason="prompt injection detected",
                    metadata={"pattern": pattern.pattern},
                )
        return RailResult(action="allow", reason="no injection detected")


class ScopeRail(Rail):
    """Verify the input query is within allowed scope topics."""

    name = "scope_check"
    stage: Literal["input", "retrieval", "tool", "output"] = "input"

    def __init__(self) -> None:
        rail_cfg = _find_rail_config("scope_check")
        self._enabled = rail_cfg.get("enabled", True)
        self._allowed_topics: list[str] = rail_cfg.get("allowed_topics", [])

    async def check(self, ctx: RailContext) -> RailResult:
        if not self._enabled:
            return RailResult(action="allow", reason="scope_check disabled")

        if not self._allowed_topics:
            return RailResult(action="allow", reason="no topic restrictions")

        query = str(ctx.request_data.get("query", "")).lower()
        for topic in self._allowed_topics:
            if topic.lower() in query:
                return RailResult(action="allow", reason=f"topic '{topic}' in scope")

        return RailResult(
            action="block",
            reason="query outside allowed scope",
            metadata={"allowed_topics": self._allowed_topics},
        )
