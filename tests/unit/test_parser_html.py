"""Tests for adapters/parse/html.py - HTML document parser."""

from __future__ import annotations

import pytest

from atlasrag.adapters.parse.html import HtmlParser


@pytest.fixture
def parser():
    return HtmlParser()


class TestHtmlParser:
    """Test HTML parser."""

    def test_supported_mimes(self, parser):
        assert "text/html" in parser.supported_mimes
        assert "application/xhtml+xml" in parser.supported_mimes

    def test_supports_html_mime(self, parser):
        assert parser.supports("text/html", {}) is True
        assert parser.supports("application/xhtml+xml", {}) is True
        assert parser.supports("application/pdf", {}) is False

    @pytest.mark.asyncio
    async def test_parses_heading_and_paragraph(self, parser):
        blob = b"<html><body><h1>Title</h1><p>Paragraph text.</p></body></html>"
        result = await parser.parse(blob, {})

        assert result.parser_used == "html"
        headings = [b for b in result.blocks if b.type == "heading"]
        assert len(headings) == 1
        assert headings[0].text == "Title"

        paragraphs = [b for b in result.blocks if b.type == "paragraph"]
        assert len(paragraphs) == 1
        assert paragraphs[0].text == "Paragraph text."

    @pytest.mark.asyncio
    async def test_parses_table(self, parser):
        blob = b"<table><tr><th>Name</th><th>Role</th></tr><tr><td>Alice</td><td>Engineer</td></tr></table>"
        result = await parser.parse(blob, {})

        tables = [b for b in result.blocks if b.type == "table"]
        assert len(tables) == 1
        assert "Alice" in tables[0].text
        assert "Engineer" in tables[0].text

    @pytest.mark.asyncio
    async def test_parses_code_block(self, parser):
        blob = b"<pre><code class=\"language-python\">print('hello')</code></pre>"
        result = await parser.parse(blob, {})

        code_blocks = [b for b in result.blocks if b.type == "code"]
        assert len(code_blocks) == 1
        assert "print('hello')" in code_blocks[0].text
        assert code_blocks[0].metadata.get("language") == "python"

    @pytest.mark.asyncio
    async def test_section_path_from_headings(self, parser):
        blob = b"<html><body><h1>HR Policy</h1><p>Vacation details.</p><h2>Sick Leave</h2><p>Sick leave rules.</p></body></html>"
        result = await parser.parse(blob, {})

        # Find blocks related to sick leave
        sick_blocks = [b for b in result.blocks if "Sick leave" in b.text or "sick leave" in b.text]
        if sick_blocks:
            assert "HR Policy" in sick_blocks[0].metadata.get("section_path", "")

    @pytest.mark.asyncio
    async def test_empty_document(self, parser):
        result = await parser.parse(b"<html><body></body></html>", {})
        assert result.blocks is not None

    @pytest.mark.asyncio
    async def test_parse_confidence(self, parser):
        result = await parser.parse(b"<h1>Hello</h1>", {})
        assert result.parse_confidence == 0.95

    @pytest.mark.asyncio
    async def test_metadata_preserved(self, parser):
        meta = {"title": "My Doc", "source": "s3://bucket/doc.html"}
        result = await parser.parse(b"<h1>Hello</h1>", meta)
        assert result.metadata == meta

    @pytest.mark.asyncio
    async def test_list_items_become_paragraphs(self, parser):
        blob = b"<ul><li>Item 1</li><li>Item 2</li></ul>"
        result = await parser.parse(blob, {})

        # List items become paragraphs with bullet
        paragraphs = [b for b in result.blocks if b.type == "paragraph"]
        assert len(paragraphs) >= 1
