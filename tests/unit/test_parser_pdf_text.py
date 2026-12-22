"""Tests for adapters/parse/pdf_text.py - Digital PDF text parser."""

from __future__ import annotations

import pytest

from atlasrag.adapters.parse.pdf_text import PdfTextParser


@pytest.fixture
def parser():
    return PdfTextParser()


class TestPdfTextParser:
    """Test digital PDF text parser."""

    def test_supported_mimes(self, parser):
        assert "application/pdf" in parser.supported_mimes

    def test_supports_pdf_mime(self, parser):
        assert parser.supports("application/pdf", {}) is True
        assert parser.supports("text/html", {}) is False

    @pytest.mark.asyncio
    async def test_parses_digital_pdf(self, parser):
        """Test parsing a minimal digital PDF with text."""
        import fitz

        # Create a minimal PDF with text
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((50, 50), "Hello World", fontsize=12)
        page.insert_text((50, 100), "This is a paragraph.", fontsize=11)

        import io
        stream = io.BytesIO()
        doc.save(stream)
        doc.close()
        blob = stream.getvalue()

        result = await parser.parse(blob, {})

        assert result.parser_used == "pdf_text"
        assert len(result.blocks) > 0

    @pytest.mark.asyncio
    async def test_page_numbers_preserved(self, parser):
        import fitz

        doc = fitz.open()
        page1 = doc.new_page()
        page1.insert_text((50, 50), "Page one content", fontsize=12)
        page2 = doc.new_page()
        page2.insert_text((50, 50), "Page two content", fontsize=12)

        import io
        stream = io.BytesIO()
        doc.save(stream)
        doc.close()
        blob = stream.getvalue()

        result = await parser.parse(blob, {})

        pages = {b.page for b in result.blocks if b.page}
        assert 1 in pages
        assert 2 in pages

    @pytest.mark.asyncio
    async def test_headings_detected_by_font_size(self, parser):
        import fitz

        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((50, 50), "Section Heading", fontsize=16)  # Larger = heading
        page.insert_text((50, 100), "Normal paragraph text here.", fontsize=11)

        import io
        stream = io.BytesIO()
        doc.save(stream)
        doc.close()
        blob = stream.getvalue()

        result = await parser.parse(blob, {})

        headings = [b for b in result.blocks if b.type == "heading"]
        paragraphs = [b for b in result.blocks if b.type == "paragraph"]
        assert len(headings) >= 1
        assert len(paragraphs) >= 1

    @pytest.mark.asyncio
    async def test_parse_confidence(self, parser):
        import fitz

        doc = fitz.open()
        doc.new_page().insert_text((50, 50), "Hello", fontsize=12)

        import io
        stream = io.BytesIO()
        doc.save(stream)
        doc.close()

        result = await parser.parse(stream.getvalue(), {})
        assert result.parse_confidence == 0.9

    @pytest.mark.asyncio
    async def test_metadata_preserved(self, parser):
        import fitz

        doc = fitz.open()
        doc.new_page().insert_text((50, 50), "Hello", fontsize=12)

        import io
        stream = io.BytesIO()
        doc.save(stream)
        doc.close()

        meta = {"title": "My Doc", "source": "s3://bucket/doc.pdf"}
        result = await parser.parse(stream.getvalue(), meta)
        assert result.metadata == meta

    @pytest.mark.asyncio
    async def test_invalid_pdf_raises(self, parser):
        """Invalid PDF bytes should raise an error."""
        with pytest.raises(Exception):
            await parser.parse(b"not a pdf", {})
