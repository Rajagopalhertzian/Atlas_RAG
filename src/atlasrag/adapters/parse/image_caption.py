"""Image caption parser adapter.

Uses a vision-capable LLM to generate captions for images embedded in
documents. Produces ParsedBlock entries of type "image" with the caption
as text and the image metadata in the block metadata.

This is a stub implementation: it does not call an external vision service.
In production, wire this to a real vision LLM (e.g., via llm_vision from
the ServiceContainer).
"""

from __future__ import annotations

from typing import Any

from atlasrag.core.interfaces import DocumentParser
from atlasrag.core.models import ParsedBlock, ParsedDocument


class ImageCaptionParser(DocumentParser):
    """Parse image-containing documents by generating vision captions.

    Supported MIME types: image/png, image/jpeg, image/gif, image/webp,
    image/tiff, image/bmp.

    For each image, generates a caption block. The actual captioning is
    delegated to a vision LLM; this stub returns a deterministic placeholder
    caption based on image dimensions/name.
    """

    def __init__(
        self,
        vision_llm: Any | None = None,  # noqa: ANN401
        supported_mimes: list[str] | None = None,
    ) -> None:
        self._vision_llm = vision_llm
        self._supported_mimes = supported_mimes or [
            "image/png",
            "image/jpeg",
            "image/gif",
            "image/webp",
            "image/tiff",
            "image/bmp",
        ]

    @property
    def supported_mimes(self) -> list[str]:
        return list(self._supported_mimes)

    def supports(self, mime: str, meta: dict[str, Any]) -> bool:
        return mime in self._supported_mimes

    async def parse(self, blob: bytes, meta: dict[str, Any]) -> ParsedDocument:
        """Parse an image blob into a ParsedDocument with an image block.

        Args:
            blob: Raw image bytes.
            meta: Metadata dict. May include 'caption' override, 'filename',
                  'width', 'height'.

        Returns:
            ParsedDocument with a single image block containing the caption.
        """
        caption = meta.get("caption")
        if not caption:
            caption = self._generate_caption(blob, meta)

        block = ParsedBlock(
            type="image",
            text=caption,
            confidence=0.85,
            metadata={
                "mime": meta.get("mime", "image/unknown"),
                "filename": meta.get("filename", ""),
                "width": meta.get("width"),
                "height": meta.get("height"),
                "vision_model": getattr(self._vision_llm, "model_id", None)
                if self._vision_llm
                else None,
            },
        )

        return ParsedDocument(
            blocks=[block],
            metadata=meta,
            parser_used="image_caption",
            parse_confidence=0.85,
        )

    def _generate_caption(self, blob: bytes, meta: dict[str, Any]) -> str:
        """Generate a deterministic placeholder caption for the image.

        In production, this calls the vision LLM. Here we produce a
        deterministic description based on available metadata.
        """
        filename = meta.get("filename", "image")
        mime = meta.get("mime", "image/unknown")
        width = meta.get("width")
        height = meta.get("height")

        dims = ""
        if width and height:
            dims = f" ({width}x{height})"

        return f"Image: {filename}{dims} [{mime}]"

