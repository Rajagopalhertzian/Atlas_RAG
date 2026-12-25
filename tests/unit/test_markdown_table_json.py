"""Tests for adapters/parse/markdown.py - MarkdownParser table JSON output."""

from __future__ import annotations

from atlasrag.adapters.parse.markdown import MarkdownParser


class TestMarkdownTableJSON:
    """Test MarkdownParser table-to-JSON conversion."""

    def test_table_to_json_basic(self):
        md = "| Name | Age |\n| ---- | --- |\n| Alice | 30 |\n| Bob | 25 |"
        result = MarkdownParser.table_to_json(md)
        assert result == [
            {"Name": "Alice", "Age": "30"},
            {"Name": "Bob", "Age": "25"},
        ]

    def test_table_to_json_empty(self):
        assert MarkdownParser.table_to_json("") == []
        assert MarkdownParser.table_to_json("| Only | Header |") == []

    def test_table_to_json_single_row(self):
        md = "| A | B |\n| - | - |\n| 1 | 2 |"
        result = MarkdownParser.table_to_json(md)
        assert result == [{"A": "1", "B": "2"}]

    def test_json_output_format(self):
        parser = MarkdownParser(table_output_format="json")
        md_text = "# Report\n\n| Name | Age |\n| ---- | --- |\n| Alice | 30 |"
        import asyncio

        parsed = asyncio.run(parser.parse(md_text.encode(), {}))
        table_blocks = [b for b in parsed.blocks if b.type == "table"]
        assert len(table_blocks) == 1
        assert "table_json" in table_blocks[0].metadata
        table_json = table_blocks[0].metadata["table_json"]
        assert table_json == [{"Name": "Alice", "Age": "30"}]

    def test_markdown_output_format_default(self):
        parser = MarkdownParser()  # default is markdown
        md_text = "# Report\n\n| Name | Age |\n| ---- | --- |\n| Alice | 30 |"
        import asyncio

        parsed = asyncio.run(parser.parse(md_text.encode(), {}))
        table_blocks = [b for b in parsed.blocks if b.type == "table"]
        assert len(table_blocks) == 1
        assert "table_json" not in table_blocks[0].metadata
        assert "| Name | Age |" in table_blocks[0].text

    def test_supported_mimes(self):
        parser = MarkdownParser()
        assert "text/markdown" in parser.supported_mimes
        assert "text/plain" in parser.supported_mimes
        assert "application/pdf" not in parser.supported_mimes

    def test_supports(self):
        parser = MarkdownParser()
        assert parser.supports("text/markdown", {}) is True
        assert parser.supports("text/plain", {}) is True
        assert parser.supports("application/pdf", {}) is False

