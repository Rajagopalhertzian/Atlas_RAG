"""Tests for adapters/parse/pptx.py - PPTX document parser."""

from __future__ import annotations

import pytest

from atlasrag.adapters.parse.pptx import PptxParser


@pytest.fixture
def parser():
    return PptxParser()


class TestPptxParser:
    """Test PPTX parser."""

    def test_supported_mimes(self, parser):
        assert "application/vnd.openxmlformats-officedocument.presentationml.presentation" in parser.supported_mimes

    def test_supports_pptx_mime(self, parser):
        mime = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        assert parser.supports(mime, {}) is True
        assert parser.supports("application/pdf", {}) is False

    @pytest.mark.asyncio
    async def test_parses_pptx_blob(self, parser):
        """Test parsing a minimal PPTX file."""
        from pptx import Presentation

        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[0])  # Title slide
        slide.shapes.title.text = "Slide Title"
        if slide.placeholders:
            body = slide.placeholders[1]
            body.text = "Bullet point content"

        import io
        stream = io.BytesIO()
        prs.save(stream)
        blob = stream.getvalue()

        result = await parser.parse(blob, {})

        assert result.parser_used == "pptx"
        assert len(result.blocks) > 0
        # Each slide becomes at least one block
        slide_blocks = [b for b in result.blocks if b.metadata.get("slide_number") == 1]
        assert len(slide_blocks) == 1

    @pytest.mark.asyncio
    async def test_multiple_slides(self, parser):
        from pptx import Presentation

        prs = Presentation()
        slide1 = prs.slides.add_slide(prs.slide_layouts[0])
        slide1.shapes.title.text = "First Slide"

        slide2 = prs.slides.add_slide(prs.slide_layouts[0])
        slide2.shapes.title.text = "Second Slide"

        import io
        stream = io.BytesIO()
        prs.save(stream)

        result = await parser.parse(stream.getvalue(), {})

        slide_numbers = {b.metadata.get("slide_number") for b in result.blocks if b.metadata.get("slide_number")}
        assert 1 in slide_numbers
        assert 2 in slide_numbers

    @pytest.mark.asyncio
    async def test_page_set_to_slide_number(self, parser):
        from pptx import Presentation

        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[0])
        slide.shapes.title.text = "Test Slide"

        import io
        stream = io.BytesIO()
        prs.save(stream)

        result = await parser.parse(stream.getvalue(), {})

        for block in result.blocks:
            assert block.page == 1

    @pytest.mark.asyncio
    async def test_parse_confidence(self, parser):
        from pptx import Presentation

        prs = Presentation()
        prs.slides.add_slide(prs.slide_layouts[0])

        import io
        stream = io.BytesIO()
        prs.save(stream)

        result = await parser.parse(stream.getvalue(), {})
        assert result.parse_confidence == 0.9

    @pytest.mark.asyncio
    async def test_metadata_preserved(self, parser):
        from pptx import Presentation

        prs = Presentation()
        prs.slides.add_slide(prs.slide_layouts[0])

        import io
        stream = io.BytesIO()
        prs.save(stream)

        meta = {"title": "My Deck", "source": "s3://bucket/deck.pptx"}
        result = await parser.parse(stream.getvalue(), meta)
        assert result.metadata == meta
