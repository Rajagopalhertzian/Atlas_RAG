"""Tests for generation/answer.py - grounded answer generation."""

from __future__ import annotations

import pytest

from atlasrag.core.interfaces import LLMClient
from atlasrag.core.models import LLMRequest, LLMResponse
from atlasrag.generation.answer import SYSTEM_PROMPT, generate_answer, generate_answer_stream


class FakeGenerator(LLMClient):
    """Fake LLM generator for answer tests."""

    def __init__(self, response_text: str = "Fake answer based on context."):
        self._response_text = response_text
        self.call_count = 0
        self.last_request: LLMRequest | None = None

    @property
    def provider_name(self) -> str:
        return "fake-generator"

    @property
    def model_id(self) -> str:
        return "fake-model"

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.call_count += 1
        self.last_request = request
        return LLMResponse(
            text=self._response_text,
            model="fake-model",
            latency_ms=5,
            usage={"input_tokens": 10, "output_tokens": 5},
        )

    async def stream(self, request: LLMRequest):  # type: ignore[override]
        self.last_request = request
        for word in self._response_text.split():
            yield word + " "
            # tiny delay
            import asyncio

            await asyncio.sleep(0.001)


@pytest.fixture
def generator():
    return FakeGenerator(response_text="The HR vacation policy allows 15 days per year. [1]")


@pytest.fixture
def context():
    return "[1] HR employees accrue 15 vacation days per year. [2] Unused days roll over up to 5 days."


@pytest.fixture
def citations():
    return [
        {"id": 1, "chunk_id": "c-1", "document_id": "d-1", "document_title": "HR Policy", "section_path": "HR > Vacation", "page": 1, "text_snippet": "HR employees accrue 15 vacation days per year."},
        {"id": 2, "chunk_id": "c-2", "document_id": "d-1", "document_title": "HR Policy", "section_path": "HR > Vacation", "page": 2, "text_snippet": "Unused days roll over up to 5 days."},
    ]


class TestGenerateAnswer:
    """Test grounded answer generation."""

    @pytest.mark.asyncio
    async def test_generates_answer_with_citations(self, generator, context, citations):
        response = await generate_answer(
            question="How many vacation days do I get?",
            context=context,
            citations=citations,
            llm_generator=generator,
        )

        assert generator.call_count == 1
        assert response.text == "The HR vacation policy allows 15 days per year. [1]"
        assert response.model == "fake-model"

    @pytest.mark.asyncio
    async def test_request_uses_generator_role(self, generator, context, citations):
        await generate_answer(
            question="test",
            context=context,
            citations=citations,
            llm_generator=generator,
        )

        assert generator.last_request is not None
        assert generator.last_request.role == "generator"

    @pytest.mark.asyncio
    async def test_system_prompt_includes_context(self, generator, context, citations):
        await generate_answer(
            question="What is the policy?",
            context=context,
            citations=citations,
            llm_generator=generator,
        )

        assert generator.last_request is not None
        prompt = generator.last_request.messages[0]["content"]
        assert context in prompt
        assert "What is the policy?" in prompt

    @pytest.mark.asyncio
    async def test_system_prompt_requires_citations(self):
        """System prompt instructs to cite with [n] markers."""
        assert "[n]" in SYSTEM_PROMPT
        assert "context" in SYSTEM_PROMPT.lower()
        assert "Question" in SYSTEM_PROMPT

    @pytest.mark.asyncio
    async def test_trace_id_optional(self, generator, context, citations):
        response = await generate_answer(
            question="test",
            context=context,
            citations=citations,
            llm_generator=generator,
            trace_id=None,
        )
        assert response.text is not None

    @pytest.mark.asyncio
    async def test_empty_citations(self, generator, context):
        response = await generate_answer(
            question="test",
            context=context,
            citations=[],
            llm_generator=generator,
        )
        assert response.text is not None


class TestGenerateAnswerStream:
    """Test streamed answer generation."""

    @pytest.mark.asyncio
    async def test_stream_accumulates_tokens(self, generator, context, citations):
        full_text = await generate_answer_stream(
            question="test",
            context=context,
            citations=citations,
            llm_generator=generator,
        )

        assert full_text == generator._response_text

    @pytest.mark.asyncio
    async def test_stream_uses_generator_role(self, generator, context, citations):
        await generate_answer_stream(
            question="test",
            context=context,
            citations=citations,
            llm_generator=generator,
        )

        assert generator.last_request is not None
        assert generator.last_request.role == "generator"
