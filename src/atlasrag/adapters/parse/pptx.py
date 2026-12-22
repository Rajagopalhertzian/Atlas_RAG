"""PPTX document parser using python-pptx.

Extracts slide text, titles, and notes from .pptx files.
Each slide becomes a block with slide number as page.
"""

from __future__ import annotations

from typing import Any

from pptx import Presentation

from atlasrag.core.interfaces import DocumentParser
from atlasrag.core.models import ParsedBlock, ParsedDocument


class PptxParser(DocumentParser):
    """Parse PPTX documents into structured blocks."""

    def __init__(self) -> None:
        self._supported_mimes = [
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ]

    @property
    def supported_mimes(self) -> list[str]:
        return list(self._supported_mimes)

    def supports(self, mime: str, meta: dict[str, Any]) -> bool:
        return mime in self._supported_mimes

    async def parse(self, blob: bytes, meta: dict[str, Any]) -> ParsedDocument:
        import io

        stream = io.BytesIO(blob)
        prs = Presentation(stream)
        blocks: list[ParsedBlock] = []

        for idx, slide in enumerate(prs.slides, start=1):
            slide_blocks = self._parse_slide(slide, idx)
            blocks.extend(slide_blocks)

        return ParsedDocument(
            blocks=blocks,
            metadata=meta,
            parser_used="pptx",
            parse_confidence=0.9,
        )

    def _parse_slide(self, slide: Any, slide_num: int) -> list[ParsedBlock]:  # noqa: ANN401
        slide_texts: list[str] = []
        slide_title_holder: list[str | None] = [None]

        for shape in slide.shapes:
            self._extract_shape_text(shape, slide_texts, slide_title_holder)

        slide_title = slide_title_holder[0]

        blocks: list[ParsedBlock] = []
        if slide_texts:
            combined = "\n".join(slide_texts)
            section = f"Slide {slide_num}" + (f" > {slide_title}" if slide_title else "")
            blocks.append(
                ParsedBlock(
                    type="paragraph",
                    text=combined,
                    page=slide_num,
                    confidence=0.9,
                    metadata={
                        "slide_number": slide_num,
                        "title": slide_title,
                        "section_path": section,
                    },
                )
            )

        # Slide notes
        if slide.has_notes_slide:
            notes_text = slide.notes_slide.notes_text_frame.text
            if notes_text.strip():
                blocks.append(
                    ParsedBlock(
                        type="paragraph",
                        text=f"[Speaker notes] {notes_text}",
                        page=slide_num,
                        confidence=0.85,
                        metadata={
                            "slide_number": slide_num,
                            "section_path": f"Slide {slide_num} > Notes",
                        },
                    )
                )

        return blocks

    def _extract_shape_text(
        self, shape: Any, slide_texts: list[str], slide_title_holder: list[str | None]  # noqa: ANN401
    ) -> None:
        if shape.has_text_frame:
            for paragraph in shape.text_frame.paragraphs:
                para_text = "".join(run.text for run in paragraph.runs)
                if para_text.strip():
                    slide_texts.append(para_text)
                    if slide_title_holder[0] is None:
                        slide_title_holder[0] = para_text

        if shape.has_table:
            table_text = self._table_to_text(shape.table)
            if table_text.strip():
                slide_texts.append(table_text)

    def _table_to_text(self, table: Any) -> str:  # noqa: ANN401
        rows: list[str] = []
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            rows.append(" | ".join(cells))
        return "\n".join(rows)
