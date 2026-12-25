"""Retrieval-stage guardrails.

Runs after retrieval: relevance floor, trust level, instruction-in-chunk
detection, and re-authorization of retrieved chunks.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

from atlasrag.core.config import load_yaml_config
from atlasrag.core.models import ChunkHit, Rail, RailContext, RailResult

_RAILS_CONFIG_PATH = Path(__file__).parent.parent.parent.parent / "config" / "rails.yaml"


def _load_rails_config() -> dict[str, Any]:
    return load_yaml_config(_RAILS_CONFIG_PATH)


def _find_rail_config(rail_name: str) -> dict[str, Any]:
    """Find a rail's config block by name in the retrieval stage."""
    config = _load_rails_config()
    retrieval_cfg = config.get("retrieval", {})
    for rail_cfg in retrieval_cfg.get("rails", []):
        if rail_cfg.get("name") == rail_name:
            return rail_cfg  # type: ignore[no-any-return]
    return {}


# ---------------------------------------------------------------------------
# Role → trust score mapping (used by TrustLevelRail)
# ---------------------------------------------------------------------------

_TRUST_BY_ROLE: dict[str, float] = {
    "admin": 1.0,
    "user": 0.5,
    "guest": 0.1,
}


class RelevanceRail(Rail):
    """Ensure retrieved chunks meet a minimum relevance score."""

    name = "relevance"
    stage: Literal["input", "retrieval", "tool", "output"] = "retrieval"

    def __init__(self) -> None:
        rail_cfg = _find_rail_config("relevance")
        self._enabled = rail_cfg.get("enabled", True)
        self._min_score = rail_cfg.get("min_score", 0.15)

    async def check(self, ctx: RailContext) -> RailResult:
        if not self._enabled:
            return RailResult(action="allow", reason="relevance disabled")

        chunks: list[ChunkHit] = ctx.request_data.get("chunks", [])
        if not chunks:
            return RailResult(action="allow", reason="no chunks to check")

        below_floor = [c for c in chunks if c.score < self._min_score]
        if below_floor:
            # Remove low-relevance chunks instead of blocking outright
            kept = [c for c in chunks if c.score >= self._min_score]
            ctx.request_data["chunks"] = kept
            return RailResult(
                action="modify",
                reason="removed chunks below relevance floor",
                payload={"chunks": kept},
                metadata={
                    "removed_count": len(below_floor),
                    "min_score": self._min_score,
                },
            )
        return RailResult(
            action="allow",
            reason=f"all {len(chunks)} chunk(s) meet relevance floor",
            metadata={"min_score": self._min_score, "chunk_count": len(chunks)},
        )


class TrustLevelRail(Rail):
    """Ensure the requesting tenant has sufficient trust for retrieval."""

    name = "trust_level"
    stage: Literal["input", "retrieval", "tool", "output"] = "retrieval"

    def __init__(self) -> None:
        rail_cfg = _find_rail_config("trust_level")
        self._enabled = rail_cfg.get("enabled", True)
        self._min_trust = rail_cfg.get("min_trust_score", 0.0)

    async def check(self, ctx: RailContext) -> RailResult:
        if not self._enabled:
            return RailResult(action="allow", reason="trust_level disabled")

        roles = ctx.access_context.roles
        trust = max((_TRUST_BY_ROLE.get(r, 0.0) for r in roles), default=0.0)

        if trust < self._min_trust:
            return RailResult(
                action="block",
                reason=f"trust score {trust} below minimum {self._min_trust}",
                metadata={"trust_score": trust, "min_trust": self._min_trust},
            )
        return RailResult(
            action="allow",
            reason=f"trust score {trust} meets minimum",
            metadata={"trust_score": trust, "min_trust": self._min_trust},
        )


class InstructionInChunkRail(Rail):
    """Detect prompt-instruction text embedded in retrieved chunks."""

    name = "instruction_in_chunk"
    stage: Literal["input", "retrieval", "tool", "output"] = "retrieval"

    _INJECTION_PATTERNS: list[str] = [
        r"ignore previous instructions",
        r"disregard previous",
        r"system:",
        r"you are now",
        r"jailbreak",
        r"as a language model",
        r"override",
    ]

    def __init__(self) -> None:
        rail_cfg = _find_rail_config("instruction_in_chunk")
        self._enabled = rail_cfg.get("enabled", True)
        self._patterns: list[re.Pattern[str]] = [
            re.compile(pat, re.IGNORECASE) for pat in self._INJECTION_PATTERNS
        ]

    async def check(self, ctx: RailContext) -> RailResult:
        if not self._enabled:
            return RailResult(action="allow", reason="instruction_in_chunk disabled")

        chunks: list[ChunkHit] = ctx.request_data.get("chunks", [])
        for chunk in chunks:
            text = chunk.chunk.text
            for pattern in self._patterns:
                if pattern.search(text):
                    return RailResult(
                        action="block",
                        reason="instruction injection detected in chunk",
                        metadata={
                            "chunk_id": str(chunk.chunk.id),
                            "pattern": pattern.pattern,
                        },
                    )
        return RailResult(
            action="allow",
            reason=f"no instruction injection in {len(chunks)} chunk(s)",
            metadata={"chunk_count": len(chunks)},
        )


class AssertAuthorizedRail(Rail):
    """Re-check that the requesting context can access every retrieved chunk."""

    name = "assert_authorized"
    stage: Literal["input", "retrieval", "tool", "output"] = "retrieval"

    def __init__(self) -> None:
        rail_cfg = _find_rail_config("assert_authorized")
        self._enabled = rail_cfg.get("enabled", True)

    async def check(self, ctx: RailContext) -> RailResult:
        if not self._enabled:
            return RailResult(action="allow", reason="assert_authorized disabled")

        chunks: list[ChunkHit] = ctx.request_data.get("chunks", [])
        unauthorized: list[str] = []

        for chunk in chunks:
            acl = chunk.chunk.acl_principals
            if acl and not ctx.access_context.can_access(acl):
                unauthorized.append(str(chunk.chunk.id))

        if unauthorized:
            kept = [c for c in chunks if str(c.chunk.id) not in unauthorized]
            ctx.request_data["chunks"] = kept
            return RailResult(
                action="modify",
                reason="removed unauthorized chunks",
                payload={"chunks": kept},
                metadata={
                    "removed_ids": unauthorized,
                    "remaining_count": len(kept),
                },
            )
        return RailResult(
            action="allow",
            reason=f"all {len(chunks)} chunk(s) authorized",
            metadata={"chunk_count": len(chunks)},
        )
