"""Tests for rails/output.py — output-stage guardrails. TDD: tests written first, then implementation."""

import pytest

from atlasrag.core.models import AccessContext, RailContext
from atlasrag.rails.output import (
    CitationVerificationRail,
    PiiRedactionRail,
    SecretPatternRail,
)


def _ctx(
    tenant_id: str = "acme",
    user_id: str = "alice",
    answer: str = "The answer is 42.",
    citations: list | None = None,
) -> RailContext:
    return RailContext(
        access_context=AccessContext(user_id=user_id, tenant_id=tenant_id),
        request_data={"answer": answer, "citations": citations or []},
    )


@pytest.mark.asyncio
class TestCitationVerificationRail:
    async def test_allows_no_citations_no_mentions(self):
        rail = CitationVerificationRail()
        ctx = _ctx(answer="The answer is 42.", citations=[])
        result = await rail.check(ctx)
        assert result.action == "allow"

    async def test_allows_verified_citations(self):
        rail = CitationVerificationRail()
        ctx = _ctx(
            answer="The answer is [1].",
            citations=[{"id": "1", "text": "source"}],
        )
        result = await rail.check(ctx)
        assert result.action == "allow"

    async def test_blocks_missing_citation(self):
        rail = CitationVerificationRail()
        ctx = _ctx(
            answer="The answer is [1] and [2].",
            citations=[{"id": "1", "text": "source"}],
        )
        result = await rail.check(ctx)
        assert result.action == "block"
        assert "2" in str(result.metadata.get("missing_ids", []))

    async def test_blocks_cites_without_citations(self):
        rail = CitationVerificationRail()
        ctx = _ctx(answer="The answer is [1].", citations=[])
        result = await rail.check(ctx)
        assert result.action == "block"

    async def test_disabled_returns_allow(self):
        rail = CitationVerificationRail()
        rail._enabled = False
        ctx = _ctx(answer="The answer is [99].", citations=[])
        result = await rail.check(ctx)
        assert result.action == "allow"


@pytest.mark.asyncio
class TestPiiRedactionRail:
    async def test_allows_no_pii(self):
        rail = PiiRedactionRail()
        ctx = _ctx(answer="The answer is 42.")
        result = await rail.check(ctx)
        assert result.action == "allow"

    async def test_modifies_with_pii(self):
        rail = PiiRedactionRail()
        ctx = _ctx(answer="Contact alice@example.com for details")
        result = await rail.check(ctx)
        assert result.action == "modify"
        assert "[REDACTED]" in ctx.request_data["answer"]
        assert "alice@example.com" not in ctx.request_data["answer"]

    async def test_disabled_returns_allow(self):
        rail = PiiRedactionRail()
        rail._enabled = False
        ctx = _ctx(answer="alice@example.com")
        result = await rail.check(ctx)
        assert result.action == "allow"


@pytest.mark.asyncio
class TestSecretPatternRail:
    async def test_allows_no_secrets(self):
        rail = SecretPatternRail()
        ctx = _ctx(answer="The answer is 42.")
        result = await rail.check(ctx)
        assert result.action == "allow"

    async def test_blocks_api_key(self):
        rail = SecretPatternRail()
        ctx = _ctx(answer="The key is sk-abcdefghijklmnopqrstuvwxyz123456")
        result = await rail.check(ctx)
        assert result.action == "block"

    async def test_blocks_aws_key(self):
        rail = SecretPatternRail()
        ctx = _ctx(answer="AKIAIOSFODNN7EXAMPLE")
        result = await rail.check(ctx)
        assert result.action == "block"

    async def test_disabled_returns_allow(self):
        rail = SecretPatternRail()
        rail._enabled = False
        ctx = _ctx(answer="sk-abcdefghijklmnopqrstuvwxyz123456")
        result = await rail.check(ctx)
        assert result.action == "allow"
