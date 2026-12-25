"""Tests for adapters/parse/textract.py - TextractParser."""

from __future__ import annotations

from typing import Any

import pytest

from atlasrag.adapters.parse.textract import TextractParser


class FakeTextractClient:
    """Fake Textract client for testing."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []


@pytest.fixture
def parser():
    return TextractParser()


class TestTextractParser:
    """Test TextractParser selection and parsing."""

    def test_supported_mimes(self, parser):
        assert "application/pdf" in parser.supported_mimes
        assert "image/png" in parser.supported_mimes
        assert "image/jpeg" in parser.supported_mimes
        assert "image/tiff" in parser.supported_mimes
        assert "text/plain" not in parser.supported_mimes

    def test_supports(self, parser):
        assert parser.supports("application/pdf", {}) is True
        assert parser.supports("image/png", {}) is True
        assert parser.supports("image/jpeg", {}) is True
        assert parser.supports("image/tiff", {}) is True
        assert parser.supports("text/plain", {}) is False
        assert parser.supports("audio/mpeg", {}) is False

    @pytest.mark.asyncio
    async def test_parse_returns_blocks(self, parser):
        blob = b"%PDF-1.4 fake pdf"
        meta = {"mime": "application/pdf", "filename": "doc.pdf"}
        result = await parser.parse(blob, meta)

        assert result.parser_used == "textract"
        assert len(result.blocks) >= 1
        assert all(b.type in ("paragraph", "table") for b in result.blocks)
        assert "doc.pdf" in result.blocks[0].text

    @pytest.mark.asyncio
    async def test_parse_with_canned_blocks(self, parser):
        blob = b"fake"
        textract_blocks = [
            {"BlockType": "LINE", "Text": "Hello World", "Confidence": 99, "Id": "1"},
            {"BlockType": "LINE", "Text": "Second line", "Confidence": 95, "Id": "2"},
            {"BlockType": "TABLE", "Text": "| Col1 | Col2 |", "Confidence": 90, "Id": "3"},
            {"BlockType": "WORD", "Text": "ignored", "Confidence": 99, "Id": "4"},
        ]
        meta = {
            "mime": "application/pdf",
            "filename": "scanned.pdf",
            "textract_blocks": textract_blocks,
        }
        result = await parser.parse(blob, meta)

        # WORD blocks should be skipped
        assert len(result.blocks) == 3
        assert result.blocks[0].type == "paragraph"
        assert result.blocks[0].text == "Hello World"
        assert result.blocks[1].type == "paragraph"
        assert result.blocks[1].text == "Second line"
        assert result.blocks[2].type == "table"
        assert result.blocks[2].text == "| Col1 | Col2 |"

    @pytest.mark.asyncio
    async def test_parse_with_textract_job_id(self, parser):
        blob = b"fake"
        meta = {
            "mime": "image/png",
            "filename": "scan.png",
            "textract_job_id": "job-12345",
        }
        result = await parser.parse(blob, meta)

        assert result.blocks[0].metadata["textract_job_id"] == "job-12345"
        assert result.blocks[0].metadata["mime"] == "image/png"

    @pytest.mark.asyncio
    async def test_parse_confidence_range(self, parser):
        blob = b"fake"
        meta = {"mime": "image/jpeg", "filename": "photo.jpg"}
        result = await parser.parse(blob, meta)

        assert 0.0 <= result.parse_confidence <= 1.0

    def test_unsupported_mime(self, parser):
        assert parser.supports("audio/wav", {}) is False
        assert parser.supports("text/markdown", {}) is False

    def test_poll_interval_default(self, parser):
        assert parser.poll_interval == 1.0

    def test_max_poll_attempts_default(self, parser):
        assert parser.max_poll_attempts == 60

    def test_custom_poll_settings(self):
        custom = TextractParser(poll_interval=2.0, max_poll_attempts=30)
        assert custom.poll_interval == 2.0
        assert custom.max_poll_attempts == 30

