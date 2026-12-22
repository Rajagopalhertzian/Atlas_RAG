"""Markdown document parser.

Parses Markdown into ParsedBlock blocks: headings, paragraphs, code blocks,
and tables. Preserves section paths from heading hierarchy.
"""

from __future__ import annotations

import re
from typing import Any

from atlasrag.core.interfaces import DocumentParser
from atlasrag.core.models import ParsedBlock, ParsedDocument


class MarkdownParser(DocumentParser):
    """Parse Markdown documents into structured blocks."""

    def __init__(self) -> None:
        self._supported_mimes = ["text/markdown", "text/x-markdown", "text/plain"]

    @property
    def supported_mimes(self) -> list[str]:
        return list(self._supported_mimes)

    def supports(self, mime: str, meta: dict[str, Any]) -> bool:
        return mime in self._supported_mimes

    async def parse(self, blob: bytes, meta: dict[str, Any]) -> ParsedDocument:
        text = blob.decode("utf-8", errors="replace")
        blocks = self._parse_markdown(text)
        return ParsedDocument(
            blocks=blocks,
            metadata=meta,
            parser_used="markdown",
            parse_confidence=1.0,
        )

    def _parse_markdown(self, text: str) -> list[ParsedBlock]:
        blocks: list[ParsedBlock] = []
        lines = text.split("\n")
        i = 0
        current_section: list[str] = []

        while i < len(lines):
            block, new_i = self._try_parse_block(lines, i, current_section)
            if block is not None:
                blocks.append(block)
                if block.type == "heading":
                    level = int(block.metadata.get("level", 1))
                    current_section = current_section[: level - 1] + [block.text]
                i = new_i
            else:
                i += 1

        return blocks

    def _try_parse_block(
        self, lines: list[str], i: int, current_section: list[str]
    ) -> tuple[ParsedBlock | None, int]:
        """Try to parse a block starting at lines[i]. Returns (block, next_index)."""
        # Heading
        m = re.match(r"^(#{1,6})\s+(.+)$", lines[i])
        if m:
            level = len(m.group(1))
            title = m.group(2).strip()
            new_section = current_section[: level - 1] + [title]
            return (
                ParsedBlock(
                    type="heading",
                    text=title,
                    confidence=1.0,
                    metadata={"level": level, "section_path": " > ".join(new_section)},
                ),
                i + 1,
            )

        # Code block
        if lines[i].strip().startswith("```"):
            return self._parse_code_block(lines, i, current_section)

        # Table
        if lines[i].strip().startswith("|"):
            return self._parse_table_block(lines, i, current_section)

        # Horizontal rule
        if re.match(r"^(\*\*\*|---|___)\s*$", lines[i].strip()):
            return None, i + 1

        # Paragraph
        return self._parse_paragraph_block(lines, i, current_section)

    def _parse_code_block(
        self, lines: list[str], i: int, current_section: list[str]
    ) -> tuple[ParsedBlock | None, int]:
        code_lines: list[str] = []
        lang = lines[i].strip()[3:].strip()
        i += 1
        while i < len(lines) and not lines[i].strip().startswith("```"):
            code_lines.append(lines[i])
            i += 1
        if i < len(lines):
            i += 1  # skip closing ```
        return (
            ParsedBlock(
                type="code",
                text="\n".join(code_lines),
                confidence=1.0,
                metadata={"language": lang, "section_path": " > ".join(current_section)},
            ),
            i,
        )

    def _parse_table_block(
        self, lines: list[str], i: int, current_section: list[str]
    ) -> tuple[ParsedBlock | None, int]:
        table_lines: list[str] = []
        while i < len(lines) and lines[i].strip().startswith("|"):
            table_lines.append(lines[i])
            i += 1
        return (
            ParsedBlock(
                type="table",
                text="\n".join(table_lines),
                confidence=0.95,
                metadata={"section_path": " > ".join(current_section)},
            ),
            i,
        )

    def _parse_paragraph_block(
        self, lines: list[str], i: int, current_section: list[str]
    ) -> tuple[ParsedBlock | None, int]:
        para_lines: list[str] = []
        while i < len(lines) and lines[i].strip() and not self._is_block_start(lines[i]):
            para_lines.append(lines[i])
            i += 1
        if para_lines:
            return (
                ParsedBlock(
                    type="paragraph",
                    text="\n".join(para_lines),
                    confidence=1.0,
                    metadata={"section_path": " > ".join(current_section)},
                ),
                i,
            )
        # Skip blank lines
        while i < len(lines) and not lines[i].strip():
            i += 1
        return None, i

    def _is_block_start(self, line: str) -> bool:
        stripped = line.strip()
        return (
            stripped.startswith("#")
            or stripped.startswith("```")
            or stripped.startswith("|")
            or bool(re.match(r"^(\*\*\*|---|___)\s*$", stripped))
        )
