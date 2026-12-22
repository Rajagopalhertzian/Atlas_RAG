"""Cross-encoder reranker for retrieval results.

Reranks candidate chunks by relevance to the query using a cross-encoder
model. Applies min_rerank_score threshold.
"""

from __future__ import annotations

from atlasrag.core.interfaces import Reranker
from atlasrag.core.models import ChunkHit


class CrossEncoderReranker:
    """Cross-encoder reranker adapter.

    Wraps a Reranker interface implementation and applies
    min_rerank_score filtering.
    """

    def __init__(
        self,
        reranker: Reranker,
        min_rerank_score: float = 0.15,
    ) -> None:
        self.reranker = reranker
        self.min_rerank_score = min_rerank_score

    async def rerank(
        self,
        query: str,
        candidates: list[ChunkHit],
        top_n: int = 6,
    ) -> list[ChunkHit]:
        """Rerank candidates by relevance to query.

        Args:
            query: Search query.
            candidates: ChunkHits to rerank.
            top_n: Maximum number to return.

        Returns:
            Reranked ChunkHits with search_type="reranked", filtered by
            min_rerank_score.
        """
        if not candidates:
            return []

        reranked = await self.reranker.rerank(query, candidates, top_n)

        # Apply min score threshold
        return [
            h for h in reranked
            if h.score >= self.min_rerank_score
        ]
