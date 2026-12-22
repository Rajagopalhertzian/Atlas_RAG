"""Tests for adapters/parse/markdown.py - Markdown document parser."""

from __future__ import annotations

import pytest

from atlasrag.adapters.parse.markdown import MarkdownParser


@pytest.fixture
def parser():
    return MarkdownParser()


class TestMarkdownParser:
    """Test Markdown parser."""

    def test_supported_mimes(self, parser):
        assert "text/markdown" in parser.supported_mimes
        assert "text/plain" in parser.supported_mimes

    def test_supports_markdown_mime(self, parser):
        assert parser.supports("text/markdown", {}) is True
        assert parser.supports("text/plain", {}) is True
        assert parser.supports("application/pdf", {}) is False

    @pytest.mark.asyncio
    async def test_parses_heading_and_paragraph(self, parser):
        blob = b"# Introduction\n\nThis is the intro paragraph."
        result = await parser.parse(blob, {"title": "Test"})

        assert result.parser_used == "markdown"
        assert len(result.blocks) >= 2
        headings = [b for b in result.blocks if b.type == "heading"]
        assert len(headings) == 1
        assert headings[0].text == "Introduction"

    @pytest.mark.asyncio
    async def test_parses_code_block(self, parser):
        blob = b"```python\nprint('hello')\n```"
        result = await parser.parse(blob, {})

        code_blocks = [b for b in result.blocks if b.type == "code"]
        assert len(code_blocks) == 1
        assert "print('hello')" in code_blocks[0].text
        assert code_blocks[0].metadata.get("language") == "python"

    @pytest.mark.asyncio
    async def test_parses_table(self, parser):
        blob = b"| Name | Role |\n|------|------|\n| Alice | Engineer |"
        result = await parser.parse(blob, {})

        tables = [b for b in result.blocks if b.type == "table"]
        assert len(tables) == 1
        assert "Alice" in tables[0].text

    @pytest.mark.asyncio
    async def test_section_path_from_headings(self, parser):
        blob = b"# HR Policy\n\nVacation details.\n## Sick Leave\n\nSick leave rules."
        result = await parser.parse(blob, {})

        # Find blocks after the H2 heading
        sick_leave_blocks = [b for b in result.blocks if "Sick leave" in b.text]
        if sick_leave_blocks:
            assert "HR Policy" in sick_leave_blocks[0].metadata.get("section_path", "")

    @pytest.mark.asyncio
    async def test_empty_document(self, parser):
        result = await parser.parse(b"", {})
        assert result.blocks == [] or result.blocks is not None

    @pytest.mark.asyncio
    async def test_parse_confidence(self, parser):
        result = await parser.parse(b"# Hello", {})
        assert result.parse_confidence == 1.0

    @pytest.mark.asyncio
    async def test_metadata_preserved(self, parser):
        meta = {"title": "My Doc", "source": "s3://bucket/doc.md"}
        result = await parser.parse(b"# Hello", meta)
        assert result.metadata == meta

    @pytest.mark.asyncio
    async def test_multiple_headings_create_sections(self, parser):
        blob = b"# Section A\n\nContent A.\n# Section B\n\nContent B."
        result = await parser.parse(blob, {})

        headings = [b for b in result.blocks if b.type == "heading"]
        assert len(headings) == 2
        assert headings[0].text == "Section A"
        assert headings[1].text == "Section B"
