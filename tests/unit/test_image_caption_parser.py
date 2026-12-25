"""Tests for adapters/parse/image_caption.py - ImageCaptionParser."""

from __future__ import annotations

import pytest

from atlasrag.adapters.parse.image_caption import ImageCaptionParser


class FakeVisionLLM:
    """Fake vision LLM for testing."""

    def __init__(self, model_id: str = "fake-vision") -> None:
        self.model_id = model_id


@pytest.fixture
def parser():
    return ImageCaptionParser()


class TestImageCaptionParser:
    """Test ImageCaptionParser selection and parsing."""

    def test_supported_mimes(self, parser):
        assert "image/png" in parser.supported_mimes
        assert "image/jpeg" in parser.supported_mimes
        assert "image/webp" in parser.supported_mimes
        assert "text/plain" not in parser.supported_mimes

    def test_supports(self, parser):
        assert parser.supports("image/png", {}) is True
        assert parser.supports("image/jpeg", {}) is True
        assert parser.supports("text/plain", {}) is False
        assert parser.supports("application/pdf", {}) is False

    @pytest.mark.asyncio
    async def test_parse_returns_image_block(self, parser):
        blob = b"\x89PNG\r\n\x1a\nfake-png-data"
        meta = {"mime": "image/png", "filename": "test.png"}
        result = await parser.parse(blob, meta)

        assert result.parser_used == "image_caption"
        assert len(result.blocks) == 1
        assert result.blocks[0].type == "image"
        assert "test.png" in result.blocks[0].text
        assert result.parse_confidence == 0.85

    @pytest.mark.asyncio
    async def test_parse_with_caption_override(self, parser):
        blob = b"fake-image"
        meta = {
            "mime": "image/jpeg",
            "filename": "photo.jpg",
            "caption": "A photo of a mountain landscape.",
        }
        result = await parser.parse(blob, meta)

        assert result.blocks[0].text == "A photo of a mountain landscape."
        assert result.blocks[0].metadata["filename"] == "photo.jpg"
        assert result.blocks[0].metadata["mime"] == "image/jpeg"

    @pytest.mark.asyncio
    async def test_parse_with_dimensions(self, parser):
        blob = b"fake-image"
        meta = {
            "mime": "image/png",
            "filename": "chart.png",
            "width": 800,
            "height": 600,
        }
        result = await parser.parse(blob, meta)

        assert result.blocks[0].metadata["width"] == 800
        assert result.blocks[0].metadata["height"] == 600
        assert "800x600" in result.blocks[0].text

    @pytest.mark.asyncio
    async def test_parse_with_vision_llm(self):
        vision_llm = FakeVisionLLM("custom-vision-model")
        parser = ImageCaptionParser(vision_llm=vision_llm)
        blob = b"fake-image"
        meta = {"mime": "image/webp", "filename": "diagram.webp"}
        result = await parser.parse(blob, meta)

        assert result.blocks[0].metadata["vision_model"] == "custom-vision-model"

    def test_unsupported_mime(self, parser):
        assert parser.supports("audio/mpeg", {}) is False
        assert parser.supports("application/pdf", {}) is False

