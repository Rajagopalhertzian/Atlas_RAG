"""Reciprocal Rank Fusion (RRF) for combining dense + keyword search results.

RRF formula: score(d) = Σ 1/(k + rank_i(d)) where rank_i(d) is the rank of
document d in result list i, and k is a constant (default 60).

Produces stable ordering: when scores tie, documents are ordered by their
first appearance in the input lists.
"""

from __future__ import annotations

from typing import Any

from atlasrag.core.models import ChunkHit


def rrf_fuse(
    result_lists: list[list[ChunkHit]],
    k: int = 60,
    top_n: int | None = None,
) -> list[ChunkHit]:
    """Fuse multiple ranked result lists using Reciprocal Rank Fusion.

    Args:
        result_lists: List of ranked ChunkHit lists (e.g. [dense_hits, keyword_hits]).
        k: RRF constant controlling rank emphasis (default 60).
        top_n: Maximum number of results to return (default: all).

    Returns:
        Fused, re-ranked list of ChunkHits with search_type="fused" and
        updated ranks. Ordered by descending RRF score, ties broken by
        first appearance in input lists.
    """
    # Accumulate RRF scores per chunk ID, tracking first-seen order
    scores: dict[str, dict[str, Any]] = {}
    # chunk_id -> {"score": float, "chunk": Chunk, "first_seen": int}
    first_seen_counter = 0

    for result_list in result_lists:
        for hit in result_list:
            chunk_id = str(hit.chunk.id)
            if chunk_id not in scores:
                scores[chunk_id] = {
                    "score": 0.0,
                    "chunk": hit.chunk,
                    "first_seen": first_seen_counter,
                }
                first_seen_counter += 1
            rank = hit.rank if hit.rank is not None and hit.rank > 0 else 1
            scores[chunk_id]["score"] += 1.0 / (k + rank)

    # Sort by descending score, then by first_seen for stable tie-breaking
    sorted_items = sorted(
        scores.items(),
        key=lambda item: (-item[1]["score"], item[1]["first_seen"]),
    )

    # Build fused results
    fused: list[ChunkHit] = []
    for rank, (_, data) in enumerate(sorted_items, start=1):
        chunk = data["chunk"]
        fused_hit = ChunkHit(
            chunk=chunk,
            score=data["score"],
            rank=rank,
            search_type="fused",
        )
        fused.append(fused_hit)

    if top_n is not None:
        fused = fused[:top_n]

    return fused
