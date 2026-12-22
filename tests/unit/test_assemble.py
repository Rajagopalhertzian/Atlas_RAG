"""Tests for retrieval/assemble.py - context assembly for grounded generation."""

from __future__ import annotations

from uuid import uuid4

import pytest

from atlasrag.core.interfaces import ChunkStore
from atlasrag.core.models import AccessContext, Chunk, ChunkHit, ChunkType
from atlasrag.retrieval.assemble import assemble_context


class FakeChunkStoreForAssemble(ChunkStore):
    """Fake chunk store for assemble tests."""

    def __init__(self, parents: dict = None):
        self._parents: dict = parents or {}

    async def upsert_chunks(self, doc_id, version, chunks):  # type: ignore[override]
        pass

    async def dense_search(self, qvec, k, ctx, filters=None):  # type: ignore[override]
        return []

    async def keyword_search(self, query, k, ctx, filters=None):  # type: ignore[override]
        return []

    async def tombstone_document(self, doc_id):  # type: ignore[override]
        pass

    async def get_parents(self, chunk_ids, ctx):  # type: ignore[override]
        return [self._parents[cid] for cid in chunk_ids if cid in self._parents]

    async def get_chunk_by_id(self, chunk_id, ctx):  # type: ignore[override]
        return None

    async def get_chunks_by_document(self, doc_id, ctx):  # type: ignore[override]
        return []

    async def count_chunks(self, ctx, filters=None):  # type: ignore[override]
        return 0


@pytest.fixture
def ctx():
    return AccessContext(
        user_id="alice",
        tenant_id="acme",
        principals={"user:alice", "tenant:acme", "group:all-staff", "public"},
        roles=set(),
    )


def _chunk(text: str, chunk_type: str = "child", parent_id=None, section_path=None, page=None) -> Chunk:
    return Chunk(
        id=uuid4(),
        document_id=uuid4(),
        doc_version=1,
        tenant_id="acme",
        chunk_type=ChunkType(chunk_type),
        text=text,
        section_path=section_path,
        page=page,
        parent_id=parent_id,
    )


class TestAssembleContext:
    """Test context assembly."""

    @pytest.mark.asyncio
    async def test_assembles_hits_with_citations(self, ctx):
        chunk_a = _chunk("Alpha section content about HR policy.", chunk_type="parent", section_path="HR > Policy")
        chunk_b = _chunk("Beta section content about engineering.", chunk_type="parent", section_path="Engineering > Standards")

        hits = [
            ChunkHit(chunk=chunk_a, score=0.9, rank=1, search_type="dense"),
            ChunkHit(chunk=chunk_b, score=0.8, rank=2, search_type="dense"),
        ]

        chunk_store = FakeChunkStoreForAssemble()
        context, citations = await assemble_context(
            hits=hits,
            ctx=ctx,
            chunk_store=chunk_store,
            parent_context=False,
            token_budget=4000,
        )

        assert "[1]" in context
        assert "[2]" in context
        assert "Alpha section content" in context
        assert "Beta section content" in context
        assert len(citations) == 2
        assert citations[0]["id"] == 1
        assert citations[1]["id"] == 2

    @pytest.mark.asyncio
    async def test_citations_have_required_keys(self, ctx):
        chunk = _chunk("Test content for citation keys.", chunk_type="parent", section_path="Test")
        hits = [ChunkHit(chunk=chunk, score=0.9, rank=1, search_type="dense")]
        chunk_store = FakeChunkStoreForAssemble()

        context, citations = await assemble_context(
            hits=hits, ctx=ctx, chunk_store=chunk_store, parent_context=False
        )

        assert len(citations) == 1
        c = citations[0]
        assert "id" in c
        assert "chunk_id" in c
        assert "document_id" in c
        assert "document_title" in c
        assert "section_path" in c
        assert "page" in c
        assert "text_snippet" in c

    @pytest.mark.asyncio
    async def test_deduplicates_by_chunk_id(self, ctx):
        chunk = _chunk("Duplicate content.", chunk_type="parent", section_path="Test")
        hits = [
            ChunkHit(chunk=chunk, score=0.9, rank=1, search_type="dense"),
            ChunkHit(chunk=chunk, score=0.85, rank=2, search_type="keyword"),  # Same chunk
        ]
        chunk_store = FakeChunkStoreForAssemble()

        context, citations = await assemble_context(
            hits=hits, ctx=ctx, chunk_store=chunk_store, parent_context=False
        )

        # Should only appear once
        assert len(citations) == 1
        assert context.count("[1]") == 1

    @pytest.mark.asyncio
    async def test_token_budget_truncates(self, ctx):
        long_text = " ".join([f"word{i}" for i in range(2000)])
        chunk = _chunk(long_text, chunk_type="parent", section_path="Test")
        hits = [ChunkHit(chunk=chunk, score=0.9, rank=1, search_type="dense")]
        chunk_store = FakeChunkStoreForAssemble()

        context, citations = await assemble_context(
            hits=hits, ctx=ctx, chunk_store=chunk_store, parent_context=False, token_budget=100
        )

        # Should be truncated by token budget
        assert len(context.split()) <= 100 + 10  # small tolerance for citation markers

    @pytest.mark.asyncio
    async def test_empty_hits_returns_empty(self, ctx):
        chunk_store = FakeChunkStoreForAssemble()
        context, citations = await assemble_context(
            hits=[], ctx=ctx, chunk_store=chunk_store, parent_context=False
        )
        assert context == ""
        assert citations == []

    @pytest.mark.asyncio
    async def test_expands_children_to_parents(self, ctx):
        parent_chunk = _chunk("Parent section content about HR.", chunk_type="parent", section_path="HR")
        child_chunk = _chunk("Child snippet.", chunk_type="child", parent_id=parent_chunk.id, section_path="HR")

        chunk_store = FakeChunkStoreForAssemble(parents={child_chunk.id: parent_chunk})
        hits = [ChunkHit(chunk=child_chunk, score=0.9, rank=1, search_type="dense")]

        context, citations = await assemble_context(
            hits=hits, ctx=ctx, chunk_store=chunk_store, parent_context=True
        )

        # Should have expanded child to parent
        assert "Parent section content" in context
        assert len(citations) == 1
        assert citations[0]["chunk_id"] == str(parent_chunk.id)

    @pytest.mark.asyncio
    async def test_parent_context_false_keeps_children(self, ctx):
        parent_chunk = _chunk("Parent section content.", chunk_type="parent", section_path="HR")
        child_chunk = _chunk("Child snippet.", chunk_type="child", parent_id=parent_chunk.id, section_path="HR")

        chunk_store = FakeChunkStoreForAssemble(parents={child_chunk.id: parent_chunk})
        hits = [ChunkHit(chunk=child_chunk, score=0.9, rank=1, search_type="dense")]

        context, citations = await assemble_context(
            hits=hits, ctx=ctx, chunk_store=chunk_store, parent_context=False
        )

        # Child should remain as-is
        assert "Child snippet" in context

    @pytest.mark.asyncio
    async def test_redocuments_after_expansion(self, ctx):
        """After expanding children to parents, duplicates are removed."""
        parent_chunk = _chunk("Shared parent content.", chunk_type="parent", section_path="HR")
        child_a = _chunk("Child A snippet.", chunk_type="child", parent_id=parent_chunk.id, section_path="HR")
        child_b = _chunk("Child B snippet.", chunk_type="child", parent_id=parent_chunk.id, section_path="HR")

        chunk_store = FakeChunkStoreForAssemble(parents={child_a.id: parent_chunk, child_b.id: parent_chunk})
        hits = [
            ChunkHit(chunk=child_a, score=0.9, rank=1, search_type="dense"),
            ChunkHit(chunk=child_b, score=0.85, rank=2, search_type="dense"),
        ]

        context, citations = await assemble_context(
            hits=hits, ctx=ctx, chunk_store=chunk_store, parent_context=True
        )

        # Both children expand to the same parent, should be deduplicated
        parent_ids = {c["chunk_id"] for c in citations}
        assert len(parent_ids) == 1
        assert str(parent_chunk.id) in parent_ids

    @pytest.mark.asyncio
    async def test_tenant_isolation_preserved(self, ctx):
        chunk = _chunk("Tenant content.", chunk_type="parent", section_path="Test")
        chunk.tenant_id = "acme"
        hits = [ChunkHit(chunk=chunk, score=0.9, rank=1, search_type="dense")]
        chunk_store = FakeChunkStoreForAssemble()

        context, citations = await assemble_context(
            hits=hits, ctx=ctx, chunk_store=chunk_store, parent_context=False
        )

        assert citations[0]["document_id"] == str(chunk.document_id)

    @pytest.mark.asyncio
    async def test_citation_order_matches_hit_order(self, ctx):
        chunk_a = _chunk("First chunk.", chunk_type="parent", section_path="A")
        chunk_b = _chunk("Second chunk.", chunk_type="parent", section_path="B")
        hits = [
            ChunkHit(chunk=chunk_a, score=0.95, rank=1, search_type="dense"),
            ChunkHit(chunk=chunk_b, score=0.90, rank=2, search_type="dense"),
        ]
        chunk_store = FakeChunkStoreForAssemble()

        context, citations = await assemble_context(
            hits=hits, ctx=ctx, chunk_store=chunk_store, parent_context=False
        )

        assert citations[0]["id"] == 1
        assert citations[1]["id"] == 2
        assert context.index("[1]") < context.index("[2]")
