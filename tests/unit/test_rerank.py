"""Tests for retrieval/rerank.py - cross-encoder reranking."""

from __future__ import annotations

from uuid import uuid4

import pytest

from atlasrag.core.models import AccessContext, Chunk, ChunkHit, ChunkType
from atlasrag.retrieval.rerank import CrossEncoderReranker


class FakeRerankerForTests:
    """Fake reranker that scores by keyword overlap."""

    def __init__(self, model_id="fake-reranker"):
        self._model_id = model_id
        self.call_count = 0

    @property
    def model_id(self) -> str:
        return self._model_id

    async def rerank(self, query: str, candidates, top_n: int):
        self.call_count += 1
        # Score by how many query words appear in chunk text
        query_terms = set(query.lower().split())
        scored = []
        for hit in candidates:
            chunk_terms = set(hit.chunk.text.lower().split())
            overlap = len(query_terms & chunk_terms)
            score = min(0.5 + overlap * 0.2, 1.0)
            scored.append(
                ChunkHit(
                    chunk=hit.chunk,
                    score=score,
                    rank=len(scored) + 1,
                    search_type="reranked",
                )
            )
        scored.sort(key=lambda x: x.score, reverse=True)
        return scored[:top_n]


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


class TestCrossEncoderReranker:
    """Test the cross-encoder reranker adapter."""

    @pytest.mark.asyncio
    async def test_reranks_candidates(self, ctx):
        reranker_backend = FakeRerankerForTests()
        reranker = CrossEncoderReranker(reranker=reranker_backend, min_rerank_score=0.1)

        chunk_a = _chunk("HR vacation policy details")
        chunk_b = _chunk("Engineering coding standards")
        chunk_c = _chunk("HR sick leave accrual rules")

        hits = [
            ChunkHit(chunk=chunk_a, score=0.8, rank=1, search_type="dense"),
            ChunkHit(chunk=chunk_b, score=0.9, rank=1, search_type="keyword"),
            ChunkHit(chunk=chunk_c, score=0.7, rank=2, search_type="dense"),
        ]

        result = await reranker.rerank("HR vacation policy", hits, top_n=5)

        assert len(result) <= 5
        assert reranker_backend.call_count == 1
        # All results should have search_type="reranked"
        for hit in result:
            assert hit.search_type == "reranked"

    @pytest.mark.asyncio
    async def test_empty_candidates_returns_empty(self, ctx):
        reranker_backend = FakeRerankerForTests()
        reranker = CrossEncoderReranker(reranker=reranker_backend)

        result = await reranker.rerank("query", [], top_n=5)
        assert result == []
        assert reranker_backend.call_count == 0

    @pytest.mark.asyncio
    async def test_min_rerank_score_filters(self, ctx):
        """Chunks below min_rerank_score are filtered out."""
        reranker_backend = FakeRerankerForTests()
        reranker = CrossEncoderReranker(reranker=reranker_backend, min_rerank_score=0.9)

        chunk_a = _chunk("unrelated text about cooking recipes")
        hits = [ChunkHit(chunk=chunk_a, score=0.5, rank=1, search_type="dense")]

        result = await reranker.rerank("HR vacation policy", hits, top_n=5)
        # Fake reranker gives low score for unrelated text, should be filtered
        assert len(result) == 0

    @pytest.mark.asyncio
    async def test_top_n_limit(self, ctx):
        reranker_backend = FakeRerankerForTests()
        reranker = CrossEncoderReranker(reranker=reranker_backend, min_rerank_score=0.0)

        chunks = [_chunk(f"document {i} about HR policy") for i in range(10)]
        hits = [
            ChunkHit(chunk=c, score=0.5, rank=i + 1, search_type="dense")
            for i, c in enumerate(chunks)
        ]

        result = await reranker.rerank("HR policy", hits, top_n=3)
        assert len(result) <= 3

    @pytest.mark.asyncio
    async def test_ranks_updated_after_rerank(self, ctx):
        reranker_backend = FakeRerankerForTests()
        reranker = CrossEncoderReranker(reranker=reranker_backend, min_rerank_score=0.0)

        chunk_a = _chunk("doc A")
        chunk_b = _chunk("doc B")
        hits = [
            ChunkHit(chunk=chunk_a, score=0.3, rank=1, search_type="dense"),
            ChunkHit(chunk=chunk_b, score=0.4, rank=2, search_type="dense"),
        ]

        result = await reranker.rerank("query", hits, top_n=5)
        assert len(result) == 2
        # Ranks should be sequential 1, 2
        assert result[0].rank == 1
        assert result[1].rank == 2

    @pytest.mark.asyncio
    async def test_default_min_rerank_score(self, ctx):
        """Default min_rerank_score is 0.15."""
        reranker_backend = FakeRerankerForTests()
        reranker = CrossEncoderReranker(reranker=reranker_backend)
        assert reranker.min_rerank_score == 0.15

    @pytest.mark.asyncio
    async def test_tenant_isolation_preserved(self, ctx):
        """Reranking does not change tenant_id of chunks."""
        reranker_backend = FakeRerankerForTests()
        reranker = CrossEncoderReranker(reranker=reranker_backend, min_rerank_score=0.0)

        chunk_a = _chunk("HR vacation policy")
        chunk_a.tenant_id = "acme"
        hits = [ChunkHit(chunk=chunk_a, score=0.5, rank=1, search_type="dense")]

        result = await reranker.rerank("HR vacation", hits, top_n=5)
        assert result[0].chunk.tenant_id == "acme"
