"""Tests for ingestion/chunk.py - parent-child chunking."""

from __future__ import annotations

from uuid import uuid4

from atlasrag.core.models import ChunkType, ParsedBlock, ParsedDocument
from atlasrag.ingestion.chunk import chunk_document

DOC_ID = str(uuid4())


def _block(text: str, block_type: str = "paragraph", page: int | None = None) -> ParsedBlock:
    return ParsedBlock(
        type=block_type,  # type: ignore[arg-type]
        text=text,
        page=page,
        confidence=1.0,
        metadata={},
    )


def _parsed_doc(blocks: list[ParsedBlock]) -> ParsedDocument:
    return ParsedDocument(
        blocks=blocks,
        metadata={},
        parser_used="test",
        parse_confidence=1.0,
    )


class TestChunkDocument:
    """Test parent-child chunking."""

    def test_single_section_no_heading(self):
        """All blocks become one section with 'Untitled' path."""
        blocks = [_block("Hello world"), _block("More text")]
        parsed = _parsed_doc(blocks)
        chunks = chunk_document(DOC_ID, "tenant-1", parsed)
        assert len(chunks) >= 1
        parent = [c for c in chunks if c.chunk_type == ChunkType.PARENT]
        assert len(parent) == 1
        assert parent[0].tenant_id == "tenant-1"

    def test_with_heading(self):
        """Heading starts a new section."""
        blocks = [
            _block("Introduction", block_type="heading"),
            _block("Some content here."),
            _block("Conclusion", block_type="heading"),
            _block("Final thoughts."),
        ]
        parsed = _parsed_doc(blocks)
        chunks = chunk_document(DOC_ID, "tenant-1", parsed)
        parents = [c for c in chunks if c.chunk_type == ChunkType.PARENT]
        assert len(parents) == 2
        assert parents[0].text == "Some content here."
        assert parents[1].text == "Final thoughts."

    def test_child_chunks_created(self):
        """Parent sections with enough text get child chunks."""
        long_text = " ".join([f"word{i}" for i in range(400)])
        blocks = [_block(long_text)]
        parsed = _parsed_doc(blocks)
        chunks = chunk_document(DOC_ID, "tenant-1", parsed, child_tokens=50, child_overlap=10)
        children = [c for c in chunks if c.chunk_type == ChunkType.CHILD]
        assert len(children) > 1
        # Children should reference their parent
        for child in children:
            assert child.parent_id is not None

    def test_tenant_isolation(self):
        """Chunks are tagged with the correct tenant_id."""
        blocks = [_block("Test content")]
        parsed = _parsed_doc(blocks)
        chunks = chunk_document(DOC_ID, "tenant-a", parsed)
        for chunk in chunks:
            assert chunk.tenant_id == "tenant-a"

    def test_doc_version_propagated(self):
        """Document version is set on all chunks."""
        blocks = [_block("Test content")]
        parsed = _parsed_doc(blocks)
        chunks = chunk_document(DOC_ID, "tenant-1", parsed, doc_version=3)
        for chunk in chunks:
            assert chunk.doc_version == 3

    def test_section_path_tracked(self):
        """Section path is recorded on chunks."""
        blocks = [_block("Heading", block_type="heading"), _block("Content")]
        parsed = _parsed_doc(blocks)
        chunks = chunk_document(DOC_ID, "tenant-1", parsed)
        parents = [c for c in chunks if c.chunk_type == ChunkType.PARENT]
        assert parents[0].section_path == "Heading"
