"""Tests for retrieval/rewrite.py - query rewrite."""

from __future__ import annotations

import pytest

from atlasrag.core.interfaces import LLMClient
from atlasrag.core.models import LLMRequest, LLMResponse
from atlasrag.retrieval.rewrite import rewrite_query


class FakeRouter(LLMClient):
    """Fake LLM router for testing."""

    def __init__(self, response_text: str = ""):
        self.response_text = response_text

    @property
    def provider_name(self) -> str:
        return "fake-router"

    @property
    def model_id(self) -> str:
        return "fake"

    async def generate(self, request: LLMRequest) -> LLMResponse:
        return LLMResponse(
            text=self.response_text,
            model="fake",
            latency_ms=1,
            usage={},
        )

    async def stream(self, request: LLMRequest):  # type: ignore[override]
        yield self.response_text


class TestRewriteQuery:
    """Test query rewrite functionality."""

    @pytest.mark.asyncio
    async def test_returns_original_when_no_history(self):
        result = await rewrite_query("what is the HR policy?", None, FakeRouter())
        assert result == "what is the HR policy?"

    @pytest.mark.asyncio
    async def test_returns_original_when_empty_history(self):
        result = await rewrite_query("machine learning", [], FakeRouter())
        assert result == "machine learning"

    @pytest.mark.asyncio
    async def test_uses_llm_when_history_provided(self):
        router = FakeRouter(response_text="What is the vacation policy accrual?")
        result = await rewrite_query(
            "how much do I get?",
            [{"role": "user", "content": "What is the vacation policy?"}],
            router,
        )
        assert result == "What is the vacation policy accrual?"

    @pytest.mark.asyncio
    async def test_fallback_to_original_on_failure(self):
        class FailingRouter(LLMClient):
            @property
            def provider_name(self) -> str:
                return "failing"

            @property
            def model_id(self) -> str:
                return "fake"

            async def generate(self, request: LLMRequest) -> LLMResponse:
                raise RuntimeError("LLM down")

            async def stream(self, request: LLMRequest):  # type: ignore[override]
                if False:
                    yield ""  # pragma: no cover

        result = await rewrite_query(
            "test query",
            [{"role": "user", "content": "history"}],
            FailingRouter(),
            fallback_to_original=True,
        )
        assert result == "test query"
