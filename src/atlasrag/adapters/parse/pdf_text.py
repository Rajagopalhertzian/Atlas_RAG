"""Digital PDF text parser using PyMuPDF.

Extracts text from PDFs with a text layer, preserving page numbers,
section paths from heading heuristics (font size), and block types.
"""

from __future__ import annotations

from typing import Any

import fitz  # type: ignore[import-untyped]

from atlasrag.core.interfaces import DocumentParser
from atlasrag.core.models import ParsedBlock, ParsedDocument


class PdfTextParser(DocumentParser):
    """Parse digital (text-layer) PDFs into structured blocks."""

    def __init__(self) -> None:
        self._supported_mimes = ["application/pdf"]

    @property
    def supported_mimes(self) -> list[str]:
        return list(self._supported_mimes)

    def supports(self, mime: str, meta: dict[str, Any]) -> bool:
        return mime in self._supported_mimes

    async def parse(self, blob: bytes, meta: dict[str, Any]) -> ParsedDocument:
        doc = fitz.open(stream=blob, filetype="pdf")
        blocks: list[ParsedBlock] = []
        current_section: list[str] = []

        try:
            for pno in range(len(doc)):
                page = doc[pno]
                page_blocks = self._parse_page(page, pno + 1, current_section)
                for b in page_blocks:
                    blocks.append(b)
                    if b.type == "heading":
                        level = int(b.metadata.get("level", 1))
                        current_section = current_section[: level - 1] + [b.text]
        finally:
            doc.close()

        return ParsedDocument(
            blocks=blocks,
            metadata=meta,
            parser_used="pdf_text",
            parse_confidence=0.9,
        )

    def _parse_page(
        self, page: fitz.Page, page_num: int, current_section: list[str]
    ) -> list[ParsedBlock]:
        blocks: list[ParsedBlock] = []

        # Get text blocks with formatting info
        d = page.get_text("dict")
        for block in d["blocks"]:
            if block["type"] != 0:  # 0 = text block
                continue

            block_text = ""
            max_font_size = 0
            is_bold = False

            for line in block["lines"]:
                for span in line["spans"]:
                    text = span["text"]
                    if text.strip():
                        block_text += text + " "
                        size = span["size"]
                        if size > max_font_size:
                            max_font_size = size
                        if "Bold" in span["font"] or "bold" in span["font"]:
                            is_bold = True

            block_text = block_text.strip()
            if not block_text:
                continue

            # Heuristic: larger font or bold = heading
            if max_font_size > 13 or is_bold:
                blocks.append(
                    ParsedBlock(
                        type="heading",
                        text=block_text,
                        page=page_num,
                        confidence=0.8,
                        metadata={
                            "level": 1,
                            "font_size": max_font_size,
                            "bold": is_bold,
                            "section_path": " > ".join(current_section + [block_text]),
                        },
                    )
                )
            else:
                blocks.append(
                    ParsedBlock(
                        type="paragraph",
                        text=block_text,
                        page=page_num,
                        confidence=0.9,
                        metadata={"section_path": " > ".join(current_section)},
                    )
                )

        return blocks
