"""HTML document parser.

Parses HTML into ParsedBlock blocks using BeautifulSoup. Extracts headings,
paragraphs, tables, and code blocks. Preserves section paths from heading hierarchy.
"""

from __future__ import annotations

from typing import Any

from bs4 import BeautifulSoup
from bs4.element import Tag

from atlasrag.core.interfaces import DocumentParser
from atlasrag.core.models import ParsedBlock, ParsedDocument


class HtmlParser(DocumentParser):
    """Parse HTML documents into structured blocks."""

    def __init__(self) -> None:
        self._supported_mimes = ["text/html", "application/xhtml+xml"]

    @property
    def supported_mimes(self) -> list[str]:
        return list(self._supported_mimes)

    def supports(self, mime: str, meta: dict[str, Any]) -> bool:
        return mime in self._supported_mimes

    async def parse(self, blob: bytes, meta: dict[str, Any]) -> ParsedDocument:
        text = blob.decode("utf-8", errors="replace")
        soup = BeautifulSoup(text, "html.parser")
        blocks = self._parse_soup(soup)
        return ParsedDocument(
            blocks=blocks,
            metadata=meta,
            parser_used="html",
            parse_confidence=0.95,
        )

    def _parse_soup(self, soup: BeautifulSoup) -> list[ParsedBlock]:
        blocks: list[ParsedBlock] = []
        current_section: list[str] = []

        for element in soup.body.children if soup.body else soup.children:
            if not isinstance(element, Tag):
                continue
            result = self._convert_element(element, current_section)
            if result:
                for b in result:
                    blocks.append(b)
                    if b.type == "heading":
                        level = int(b.metadata.get("level", 1))
                        current_section = current_section[: level - 1] + [b.text]

        return blocks

    def _convert_element(
        self, element: Tag, current_section: list[str]
    ) -> list[ParsedBlock] | None:
        tag = element.name
        text = element.get_text(strip=True)

        if not text:
            return None

        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            return self._convert_heading(element, text, current_section)
        if tag == "p":
            return self._convert_paragraph(element, text, current_section)
        if tag == "table":
            return self._convert_table(element, current_section)
        if tag in ("pre", "code"):
            return self._convert_code(element, current_section)
        if tag == "li":
            return self._convert_list_item(element, text, current_section)
        if tag in ("div", "section", "article", "main", "ul", "ol"):
            return self._convert_container(element, current_section)

        return None

    def _convert_heading(
        self, element: Tag, text: str, current_section: list[str]
    ) -> list[ParsedBlock]:
        level = int(element.name[1])
        return [
            ParsedBlock(
                type="heading",
                text=text,
                confidence=1.0,
                metadata={"level": level, "section_path": " > ".join(current_section + [text])},
            )
        ]

    def _convert_paragraph(
        self, element: Tag, text: str, current_section: list[str]
    ) -> list[ParsedBlock]:
        return [
            ParsedBlock(
                type="paragraph",
                text=text,
                confidence=1.0,
                metadata={"section_path": " > ".join(current_section)},
            )
        ]

    def _convert_table(
        self, element: Tag, current_section: list[str]
    ) -> list[ParsedBlock]:
        return [
            ParsedBlock(
                type="table",
                text=self._table_to_text(element),
                confidence=0.9,
                metadata={"section_path": " > ".join(current_section)},
            )
        ]

    def _convert_code(
        self, element: Tag, current_section: list[str]
    ) -> list[ParsedBlock]:
        lang = ""
        class_attr = element.get("class")
        if class_attr:
            lang = class_attr[0] if isinstance(class_attr, list) else str(class_attr)
        if element.name == "pre" and not lang:
            code_child = element.find("code")
            if isinstance(code_child, Tag):
                code_class = code_child.get("class")
                if code_class:
                    lang = code_class[0] if isinstance(code_class, list) else str(code_class)
        lang = lang.replace("language-", "") if lang else ""
        return [
            ParsedBlock(
                type="code",
                text=element.get_text(),
                confidence=1.0,
                metadata={"language": lang, "section_path": " > ".join(current_section)},
            )
        ]

    def _convert_list_item(
        self, element: Tag, text: str, current_section: list[str]
    ) -> list[ParsedBlock]:
        return [
            ParsedBlock(
                type="paragraph",
                text=f"• {text}",
                confidence=1.0,
                metadata={"section_path": " > ".join(current_section)},
            )
        ]

    def _convert_container(
        self, element: Tag, current_section: list[str]
    ) -> list[ParsedBlock] | None:
        child_blocks: list[ParsedBlock] = []
        for child in element.children:
            if isinstance(child, Tag):
                cb = self._convert_element(child, current_section)
                if cb:
                    child_blocks.extend(cb)
        return child_blocks if child_blocks else None

    def _table_to_text(self, table: Tag) -> str:
        """Convert an HTML table to a Markdown-like text representation."""
        rows: list[str] = []
        for tr in table.find_all("tr"):
            cells = [c.get_text(strip=True) for c in tr.find_all(["th", "td"])]
            rows.append(" | ".join(cells))
        return "\n".join(rows)
