"""Tests for adapters/parse/docx.py - DOCX document parser."""

from __future__ import annotations

import pytest

from atlasrag.adapters.parse.docx import DocxParser


@pytest.fixture
def parser():
    return DocxParser()


class TestDocxParser:
    """Test DOCX parser."""

    def test_supported_mimes(self, parser):
        assert "application/vnd.openxmlformats-officedocument.wordprocessingml.document" in parser.supported_mimes

    def test_supports_docx_mime(self, parser):
        mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        assert parser.supports(mime, {}) is True
        assert parser.supports("application/pdf", {}) is False

    @pytest.mark.asyncio
    async def test_parses_docx_blob(self, parser):
        """Test parsing a minimal DOCX file."""
        # Create a minimal DOCX using python-docx
        import io

        from docx import Document as DocxDocument

        doc = DocxDocument()
        doc.add_heading("Test Heading", level=1)
        doc.add_paragraph("This is a test paragraph.")
        doc.add_paragraph("Another paragraph.")

        stream = io.BytesIO()
        doc.save(stream)
        blob = stream.getvalue()

        result = await parser.parse(blob, {})

        assert result.parser_used == "docx"
        assert len(result.blocks) > 0
        # Should have heading and paragraphs
        headings = [b for b in result.blocks if b.type == "heading"]
        assert len(headings) == 1
        assert headings[0].text == "Test Heading"

    @pytest.mark.asyncio
    async def test_parse_confidence(self, parser):
        import io

        from docx import Document as DocxDocument

        doc = DocxDocument()
        doc.add_paragraph("Hello")
        stream = io.BytesIO()
        doc.save(stream)

        result = await parser.parse(stream.getvalue(), {})
        assert result.parse_confidence == 0.9

    @pytest.mark.asyncio
    async def test_metadata_preserved(self, parser):
        import io

        from docx import Document as DocxDocument

        doc = DocxDocument()
        doc.add_paragraph("Hello")
        stream = io.BytesIO()
        doc.save(stream)

        meta = {"title": "My Doc", "source": "s3://bucket/doc.docx"}
        result = await parser.parse(stream.getvalue(), meta)
        assert result.metadata == meta

    @pytest.mark.asyncio
    async def test_tables_extracted(self, parser):
        import io

        from docx import Document as DocxDocument

        doc = DocxDocument()
        doc.add_paragraph("Intro text.")
        table = doc.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "Name"
        table.cell(0, 1).text = "Role"
        table.cell(1, 0).text = "Alice"
        table.cell(1, 1).text = "Engineer"

        stream = io.BytesIO()
        doc.save(stream)

        result = await parser.parse(stream.getvalue(), {})

        tables = [b for b in result.blocks if b.type == "table"]
        assert len(tables) == 1
        assert "Alice" in tables[0].text
        assert "Engineer" in tables[0].text
