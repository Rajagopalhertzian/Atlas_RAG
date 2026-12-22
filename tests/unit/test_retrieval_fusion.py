"""Tests for retrieval/fusion.py - Reciprocal Rank Fusion.

TDD: tests written first, then implementation.
Hand-computed examples for verification.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from atlasrag.core.models import AccessContext, Chunk, ChunkHit, ChunkType
from atlasrag.retrieval.fusion import rrf_fuse


@pytest.fixture
def ctx():
    return AccessContext(
        user_id="alice",
        tenant_id="acme",
        principals={"user:alice", "tenant:acme", "group:all-staff", "public"},
        roles=set(),
    )


def _chunk(text: str) -> Chunk:
    return Chunk(
        id=uuid4(),
        document_id=uuid4(),
        doc_version=1,
        tenant_id="acme",
        chunk_type=ChunkType.CHILD,
        text=text,
    )


class TestRrfFuse:
    """Test Reciprocal Rank Fusion with hand-computed results."""

    def test_single_list(self, ctx):
        chunk = _chunk("doc A")
        hits_a = [ChunkHit(chunk=chunk, score=0.9, rank=1, search_type="dense")]
        result = rrf_fuse([hits_a], k=60)
        assert len(result) == 1
        # score = 1/(60+1) = 1/61
        expected = 1.0 / 61.0
        assert abs(result[0].score - expected) < 1e-9
        assert result[0].search_type == "fused"

    def test_two_lists_no_overlap(self, ctx):
        chunk_a = _chunk("doc A")
        chunk_b = _chunk("doc B")
        hits_a = [ChunkHit(chunk=chunk_a, score=0.9, rank=1, search_type="dense")]
        hits_b = [ChunkHit(chunk=chunk_b, score=0.95, rank=1, search_type="keyword")]
        result = rrf_fuse([hits_a, hits_b], k=60)
        assert len(result) == 2
        # Both have score = 1/(60+1) = 1/61
        assert abs(result[0].score - 1.0 / 61.0) < 1e-9
        assert abs(result[1].score - 1.0 / 61.0) < 1e-9

    def test_two_lists_with_overlap(self, ctx):
        chunk_a = _chunk("doc A")
        # doc A appears at rank 1 in both lists
        hits_a = [ChunkHit(chunk=chunk_a, score=0.9, rank=1, search_type="dense")]
        hits_b = [ChunkHit(chunk=chunk_a, score=0.95, rank=1, search_type="keyword")]
        result = rrf_fuse([hits_a, hits_b], k=60)
        assert len(result) == 1
        # score = 1/(60+1) + 1/(60+1) = 2/61
        expected = 2.0 / 61.0
        assert abs(result[0].score - expected) < 1e-9

    def test_different_ranks(self, ctx):
        chunk_a = _chunk("doc A")
        chunk_b = _chunk("doc B")
        # doc A rank 1 in list A, rank 2 in list B
        # doc B rank 1 in list B
        hits_a = [ChunkHit(chunk=chunk_a, score=0.9, rank=1, search_type="dense")]
        hits_b = [
            ChunkHit(chunk=chunk_b, score=0.95, rank=1, search_type="keyword"),
            ChunkHit(chunk=chunk_a, score=0.85, rank=2, search_type="keyword"),
        ]
        result = rrf_fuse([hits_a, hits_b], k=60)
        assert len(result) == 2
        # doc A: 1/(60+1) + 1/(60+2) = 1/61 + 1/62
        score_a = 1.0 / 61.0 + 1.0 / 62.0
        # doc B: 1/(60+1) = 1/61
        score_b = 1.0 / 61.0
        # doc A should outrank doc B
        assert result[0].chunk.id == chunk_a.id
        assert abs(result[0].score - score_a) < 1e-9
        assert abs(result[1].score - score_b) < 1e-9

    def test_k_parameter(self, ctx):
        chunk_a = _chunk("doc A")
        hits_a = [ChunkHit(chunk=chunk_a, score=0.9, rank=1, search_type="dense")]
        result = rrf_fuse([hits_a], k=10)
        expected = 1.0 / 11.0
        assert abs(result[0].score - expected) < 1e-9

    def test_stable_ordering_ties(self, ctx):
        chunk_a = _chunk("doc A")
        chunk_b = _chunk("doc B")
        hits_a = [
            ChunkHit(chunk=chunk_a, score=0.9, rank=1, search_type="dense"),
            ChunkHit(chunk=chunk_b, score=0.8, rank=2, search_type="dense"),
        ]
        hits_b = [
            ChunkHit(chunk=chunk_b, score=0.95, rank=1, search_type="keyword"),
            ChunkHit(chunk=chunk_a, score=0.7, rank=2, search_type="keyword"),
        ]
        # Both docs have same RRF score: 1/61 + 1/62
        # Stable ordering: doc_a appears first in first list, should come first
        result = rrf_fuse([hits_a, hits_b], k=60)
        assert result[0].chunk.id == chunk_a.id
        assert result[1].chunk.id == chunk_b.id

    def test_empty_lists(self, ctx):
        result = rrf_fuse([], k=60)
        assert result == []

    def test_top_n_limit(self, ctx):
        chunks = [_chunk(f"doc {i}") for i in range(5)]
        hits = [ChunkHit(chunk=c, score=0.9, rank=i + 1, search_type="dense") for i, c in enumerate(chunks)]
        result = rrf_fuse([hits], k=60, top_n=3)
        assert len(result) == 3

    def test_search_type_set_to_fused(self, ctx):
        chunk = _chunk("doc A")
        hits = [ChunkHit(chunk=chunk, score=0.9, rank=1, search_type="dense")]
        result = rrf_fuse([hits], k=60)
        assert result[0].search_type == "fused"

    def test_ranks_are_updated(self, ctx):
        chunk_a = _chunk("doc A")
        chunk_b = _chunk("doc B")
        hits_a = [ChunkHit(chunk=chunk_a, score=0.9, rank=1, search_type="dense")]
        hits_b = [ChunkHit(chunk=chunk_b, score=0.95, rank=1, search_type="keyword")]
        result = rrf_fuse([hits_a, hits_b], k=60)
        # Ranks should be 1, 2 in fused order
        assert result[0].rank == 1
        assert result[1].rank == 2
