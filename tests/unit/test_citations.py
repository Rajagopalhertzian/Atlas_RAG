"""Tests for generation/citations.py - citation verification."""

from __future__ import annotations

from atlasrag.generation.citations import extract_citations, format_citations, verify_citations


class TestExtractCitations:
    """Test citation ID extraction from answer text."""

    def test_extracts_single_citation(self):
        assert extract_citations("The answer is [1].") == [1]

    def test_extracts_multiple_citations(self):
        assert extract_citations("See [1] and [2] for details.") == [1, 2]

    def test_deduplicates_preserving_order(self):
        assert extract_citations("[1] says [1] again [2].") == [1, 2]

    def test_returns_empty_when_no_citations(self):
        assert extract_citations("No citations here.") == []

    def test_ignores_bracket_not_citation(self):
        assert extract_citations("This is [not a citation] but [1] is.") == [1]

    def test_handles_adjacent_citations(self):
        assert extract_citations("[1][2][3]") == [1, 2, 3]


class TestVerifyCitations:
    """Test citation verification against available citations."""

    def test_all_citations_valid(self):
        answer = "The policy states [1] and [2]."
        available = [
            {"id": 1, "chunk_id": "c1"},
            {"id": 2, "chunk_id": "c2"},
        ]
        cleaned, valid, invalid = verify_citations(answer, available)

        assert invalid == []
        assert len(valid) == 2
        assert "[1]" in cleaned
        assert "[2]" in cleaned

    def test_invalid_citation_removed_from_text(self):
        answer = "The policy says [1] and [99]."
        available = [
            {"id": 1, "chunk_id": "c1"},
        ]
        cleaned, valid, invalid = verify_citations(answer, available)

        assert invalid == [99]
        assert len(valid) == 1
        assert "[99]" not in cleaned
        assert "[1]" in cleaned

    def test_empty_available_citations(self):
        answer = "The policy says [1]."
        cleaned, valid, invalid = verify_citations(answer, [])

        assert invalid == [1]
        assert valid == []
        assert "[1]" not in cleaned

    def test_no_citations_in_answer(self):
        answer = "No information available."
        available = [{"id": 1, "chunk_id": "c1"}]
        cleaned, valid, invalid = verify_citations(answer, available)

        assert invalid == []
        assert valid == []
        assert cleaned == answer

    def test_valid_citations_returned_in_available_order(self):
        answer = "See [2] and [1]."
        available = [
            {"id": 1, "chunk_id": "c1"},
            {"id": 2, "chunk_id": "c2"},
        ]
        cleaned, valid, invalid = verify_citations(answer, available)

        assert {c["id"] for c in valid} == {1, 2}

    def test_multiple_invalid_citations(self):
        answer = "Info from [1] and [50] and [60]."
        available = [{"id": 1, "chunk_id": "c1"}]
        cleaned, valid, invalid = verify_citations(answer, available)

        assert set(invalid) == {50, 60}
        assert len(valid) == 1


class TestFormatCitations:
    """Test citation formatting for API response."""

    def test_formats_all_fields(self):
        citations = [
            {
                "id": 1,
                "chunk_id": "c1",
                "document_id": "d1",
                "document_title": "HR Policy",
                "section_path": "HR > Vacation",
                "page": 1,
                "text_snippet": "Accrue 15 days.",
            }
        ]
        result = format_citations(citations)

        assert len(result) == 1
        assert result[0]["id"] == 1
        assert result[0]["chunk_id"] == "c1"
        assert result[0]["document_title"] == "HR Policy"
        assert result[0]["section_path"] == "HR > Vacation"
        assert result[0]["page"] == 1
        assert result[0]["text_snippet"] == "Accrue 15 days."

    def test_handles_missing_optional_fields(self):
        citations = [{"id": 1, "chunk_id": "c1"}]
        result = format_citations(citations)

        assert result[0]["document_title"] is None
        assert result[0]["section_path"] is None
        assert result[0]["page"] is None
        assert result[0]["text_snippet"] == ""

    def test_empty_list(self):
        assert format_citations([]) == []
