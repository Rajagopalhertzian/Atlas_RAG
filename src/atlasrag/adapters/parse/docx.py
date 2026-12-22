"""DOCX document parser using python-docx.

Extracts paragraphs, headings, tables from .docx files.
"""

from __future__ import annotations

from typing import Any

from docx import Document as DocxDocument
from docx.oxml.ns import qn

from atlasrag.core.interfaces import DocumentParser
from atlasrag.core.models import ParsedBlock, ParsedDocument


class DocxParser(DocumentParser):
    """Parse DOCX documents into structured blocks."""

    def __init__(self) -> None:
        self._supported_mimes = [
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ]

    @property
    def supported_mimes(self) -> list[str]:
        return list(self._supported_mimes)

    def supports(self, mime: str, meta: dict[str, Any]) -> bool:
        return mime in self._supported_mimes

    async def parse(self, blob: bytes, meta: dict[str, Any]) -> ParsedDocument:
        import io

        stream = io.BytesIO(blob)
        doc = DocxDocument(stream)
        blocks = self._parse_document(doc)
        return ParsedDocument(
            blocks=blocks,
            metadata=meta,
            parser_used="docx",
            parse_confidence=0.9,
        )

    def _parse_document(self, doc: Any) -> list[ParsedBlock]:  # noqa: ANN401
        blocks: list[ParsedBlock] = []
        current_section: list[str] = []

        for element in doc.element.body:
            tag = element.tag.split("}")[-1] if "}" in element.tag else element.tag

            if tag == "p":
                block = self._parse_paragraph(element)
                if block and block.text.strip():
                    # Check if heading style (w:pStyle is inside w:pPr)
                    p_pr = element.find(qn("w:pPr"))
                    style = None
                    if p_pr is not None:
                        style = p_pr.find(qn("w:pStyle"))
                    if style is not None and style.get(qn("w:val")):
                        style_val = style.get(qn("w:val"))
                        if style_val and style_val.startswith("Heading"):
                            level = int(style_val[-1]) if style_val[-1].isdigit() else 1
                            current_section = current_section[: level - 1] + [block.text]
                            blocks.append(
                                ParsedBlock(
                                    type="heading",
                                    text=block.text,
                                    confidence=1.0,
                                    metadata={
                                        "level": level,
                                        "style": style_val,
                                        "section_path": " > ".join(current_section),
                                    },
                                )
                            )
                        else:
                            blocks.append(block)
                    else:
                        blocks.append(block)

            elif tag == "tbl":
                table_text = self._parse_table(element)
                if table_text.strip():
                    blocks.append(
                        ParsedBlock(
                            type="table",
                            text=table_text,
                            confidence=0.9,
                            metadata={"section_path": " > ".join(current_section)},
                        )
                    )

        return blocks

    def _parse_paragraph(self, element: Any) -> ParsedBlock | None:  # noqa: ANN401
        texts = []
        for child in element.iter():
            tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
            if tag == "t" and child.text:
                texts.append(child.text)
        text = "".join(texts)
        if not text.strip():
            return None
        return ParsedBlock(
            type="paragraph",
            text=text,
            confidence=1.0,
            metadata={"section_path": ""},
        )

    def _parse_table(self, element: Any) -> str:  # noqa: ANN401
        rows: list[str] = []
        for row in element.findall(qn("w:tr")):
            cells: list[str] = []
            for cell in row.findall(qn("w:tc")):
                cell_text = "".join(
                    t.text or "" for t in cell.iter(qn("w:t"))
                )
                cells.append(cell_text.strip())
            rows.append(" | ".join(cells))
        return "\n".join(rows)
