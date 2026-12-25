"""Output-stage guardrails.

Runs before returning the answer to the user: citation verification,
PII redaction, and secret-pattern detection.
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
    """Find a rail's config block by name in the output stage."""
    config = _load_rails_config()
    output_cfg = config.get("output", {})
    for rail_cfg in output_cfg.get("rails", []):
        if rail_cfg.get("name") == rail_name:
            return rail_cfg  # type: ignore[no-any-return]
    return {}


class CitationVerificationRail(Rail):
    """Verify that every cited chunk id exists in the provided citations."""

    name = "citation_verification"
    stage: Literal["input", "retrieval", "tool", "output"] = "output"

    def __init__(self) -> None:
        rail_cfg = _find_rail_config("citation_verification")
        self._enabled = rail_cfg.get("enabled", True)

    async def check(self, ctx: RailContext) -> RailResult:
        if not self._enabled:
            return RailResult(action="allow", reason="citation_verification disabled")

        answer = str(ctx.request_data.get("answer", ""))
        citations = ctx.request_data.get("citations", [])

        if not citations:
            cited_ids = re.findall(r"\[(\d+)\]", answer)
            if cited_ids:
                return RailResult(
                    action="block",
                    reason=f"answer cites {len(cited_ids)} source(s) but no citations provided",
                    metadata={"cited_ids": cited_ids},
                )
            return RailResult(
                action="allow",
                reason="no citations in answer, no citations provided",
            )

        citation_ids = {str(c.get("id", "")) for c in citations if isinstance(c, dict)}
        cited_ids = re.findall(r"\[(\d+)\]", answer)
        missing = [cid for cid in cited_ids if cid not in citation_ids]

        if missing:
            return RailResult(
                action="block",
                reason=f"answer cites missing source(s): {missing}",
                metadata={"missing_ids": missing, "available_ids": sorted(citation_ids)},
            )

        return RailResult(
            action="allow",
            reason=f"all {len(cited_ids)} citation(s) verified",
            metadata={"citation_count": len(citations), "verified_ids": sorted(citation_ids)},
        )


class PiiRedactionRail(Rail):
    """Redact PII from output text before returning to user."""

    name = "pii_redaction"
    stage: Literal["input", "retrieval", "tool", "output"] = "output"

    def __init__(self) -> None:
        rail_cfg = _find_rail_config("pii_detection")  # reuse input PII patterns
        self._enabled = rail_cfg.get("enabled", True)
        self._patterns: list[re.Pattern[str]] = [
            re.compile(pat) for pat in rail_cfg.get("patterns", [])
        ]

    async def check(self, ctx: RailContext) -> RailResult:
        if not self._enabled:
            return RailResult(action="allow", reason="pii_redaction disabled")

        answer = str(ctx.request_data.get("answer", ""))
        redacted = answer
        matches = 0
        for pattern in self._patterns:
            redacted, count = pattern.subn("[REDACTED]", redacted)
            matches += count

        if matches > 0:
            ctx.request_data["answer"] = redacted
            return RailResult(
                action="modify",
                reason=f"redacted {matches} PII match(es) from output",
                payload={"answer": redacted},
                metadata={"pii_matches": matches},
            )
        return RailResult(action="allow", reason="no PII in output")


class SecretPatternRail(Rail):
    """Detect secret-like patterns (API keys, access keys) in output."""

    name = "secret_pattern"
    stage: Literal["input", "retrieval", "tool", "output"] = "output"

    def __init__(self) -> None:
        rail_cfg = _find_rail_config("secret_pattern")
        self._enabled = rail_cfg.get("enabled", True)
        self._patterns: list[re.Pattern[str]] = [
            re.compile(pat) for pat in rail_cfg.get("patterns", [])
        ]

    async def check(self, ctx: RailContext) -> RailResult:
        if not self._enabled:
            return RailResult(action="allow", reason="secret_pattern disabled")

        answer = str(ctx.request_data.get("answer", ""))
        found: list[str] = []
        for pattern in self._patterns:
            for match in pattern.finditer(answer):
                found.append(match.group(0))

        if found:
            return RailResult(
                action="block",
                reason=f"secret pattern(s) detected in output: {len(found)} match(es)",
                metadata={"matches": found},
            )
        return RailResult(action="allow", reason="no secret patterns in output")
