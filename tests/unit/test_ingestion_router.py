"""Tests for ingestion/router.py - ParserRouter with quality thresholds."""

from __future__ import annotations

from typing import Any

import pytest

from atlasrag.core.interfaces import DocumentParser
from atlasrag.core.models import ParsedBlock, ParsedDocument
from atlasrag.ingestion.router import ParserRouter


class StubParser(DocumentParser):
    """Stub parser for testing."""

    def __init__(
        self,
        name: str = "stub",
        supported_mimes: list[str] | None = None,
        confidence: float = 1.0,
        blocks: list[ParsedBlock] | None = None,
    ) -> None:
        self._name = name
        self._supported_mimes = supported_mimes or ["text/plain", "text/markdown"]
        self._confidence = confidence
        self._blocks = blocks or [
            ParsedBlock(type="paragraph", text="test content here", confidence=1.0)
        ]
        self.parse_called = False

    @property
    def supported_mimes(self) -> list[str]:
        return list(self._supported_mimes)

    def supports(self, mime: str, meta: dict[str, Any]) -> bool:
        return mime in self._supported_mimes

    async def parse(self, blob: bytes, meta: dict[str, Any]) -> ParsedDocument:
        self.parse_called = True
        return ParsedDocument(
            blocks=list(self._blocks),
            metadata=meta,
            parser_used=self._name,
            parse_confidence=self._confidence,
        )


@pytest.fixture
def router():
    return ParserRouter(
        parsers=[StubParser("markdown", ["text/markdown"], 0.9)],
        min_confidence=0.5,
        min_text_length=10,
    )


class TestParserRouter:
    """Test ParserRouter selection and quality assessment."""

    def test_select_parser_supported_mime(self, router):
        parser = router.select_parser("text/markdown", {})
        assert parser is not None
        assert parser.supported_mimes == ["text/markdown"]

    def test_select_parser_unsupported_mime(self, router):
        parser = router.select_parser("application/pdf", {})
        assert parser is None

    def test_select_parser_first_match(self, router):
        # Add a second parser that also supports text/markdown
        router.parsers.append(
            StubParser("alt_markdown", ["text/markdown"], 0.8)
        )
        parser = router.select_parser("text/markdown", {})
        assert parser is not None
        assert parser._name == "markdown"  # first match wins

    def test_assess_quality_passes(self, router):
        parsed = ParsedDocument(
            blocks=[ParsedBlock(type="paragraph", text="good content here", confidence=1.0)],
            metadata={},
            parser_used="test",
            parse_confidence=0.9,
        )
        result = router.assess_quality(parsed, "text/markdown")
        assert result.passed is True
        assert result.confidence == 0.9
        assert result.issues == []

    def test_assess_quality_low_confidence(self, router):
        parsed = ParsedDocument(
            blocks=[ParsedBlock(type="paragraph", text="content", confidence=1.0)],
            metadata={},
            parser_used="test",
            parse_confidence=0.3,
        )
        result = router.assess_quality(parsed, "text/markdown")
        assert result.passed is False
        assert "confidence" in result.issues[0].lower()

    def test_assess_quality_short_text(self, router):
        parsed = ParsedDocument(
            blocks=[ParsedBlock(type="paragraph", text="hi", confidence=1.0)],
            metadata={},
            parser_used="test",
            parse_confidence=1.0,
        )
        result = router.assess_quality(parsed, "text/markdown")
        assert result.passed is False
        assert "length" in result.issues[0].lower()

    def test_assess_quality_empty_blocks(self, router):
        parsed = ParsedDocument(
            blocks=[
                ParsedBlock(type="paragraph", text="good content", confidence=1.0),
                ParsedBlock(type="paragraph", text="", confidence=1.0),
            ],
            metadata={},
            parser_used="test",
            parse_confidence=1.0,
        )
        result = router.assess_quality(parsed, "text/markdown")
        assert result.passed is False
        assert "empty" in result.issues[0].lower()

    @pytest.mark.asyncio
    async def test_route_and_parse_success(self, router):
        parsed, quality, parser = await router.route_and_parse(
            b"# Hello\n\nThis is test content.", "text/markdown", {}
        )
        assert parsed is not None
        assert quality is not None
        assert parser is not None
        assert quality.passed is True
        assert parsed.parser_used == "markdown"

    @pytest.mark.asyncio
    async def test_route_and_parse_no_parser(self, router):
        parsed, quality, parser = await router.route_and_parse(
            b"data", "application/pdf", {}
        )
        assert parsed is None
        assert quality is not None
        assert parser is None
        assert quality.passed is False
        assert "No parser" in quality.issues[0]

    @pytest.mark.asyncio
    async def test_route_and_parse_quality_failure(self, router):
        # Use a parser with low confidence
        router.parsers = [StubParser("low_conf", ["text/plain"], 0.3)]
        parsed, quality, parser = await router.route_and_parse(
            b"test", "text/plain", {}
        )
        assert parsed is not None
        assert quality is not None
        assert parser is not None
        assert quality.passed is False
