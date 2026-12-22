"""Context assembly for grounded generation.

Expands children to parents, deduplicates, applies token budget,
and assigns citation IDs [1]..[n] mapped to chunk IDs.
"""

from __future__ import annotations

from typing import Any, cast
from uuid import UUID

from atlasrag.core.interfaces import ChunkStore
from atlasrag.core.models import AccessContext, Chunk, ChunkHit


def _count_tokens(text: str) -> int:
    return len(text.split())


def _deduplicate(hits: list[ChunkHit]) -> list[ChunkHit]:
    seen: set[UUID] = set()
    unique: list[ChunkHit] = []
    for hit in hits:
        if hit.chunk.id not in seen:
            seen.add(hit.chunk.id)
            unique.append(hit)
    return unique


async def _expand_children_to_parents(
    hits: list[ChunkHit], chunk_store: ChunkStore, ctx: AccessContext
) -> list[ChunkHit]:
    child_hits = [h for h in hits if h.chunk.chunk_type.value == "child"]
    if not child_hits:
        return hits
    # Look up parents by child chunk ID
    child_ids = [h.chunk.id for h in child_hits]
    parents = await chunk_store.get_parents(list(child_ids), ctx)
    # Map child_id -> parent chunk (get_parents returns in same order as child_ids)
    parent_map: dict[UUID, Any] = {}
    for child_hit, parent in zip(child_hits, parents):
        parent_map[child_hit.chunk.id] = parent
    expanded: list[ChunkHit] = []
    for hit in hits:
        if hit.chunk.chunk_type.value == "child" and hit.chunk.parent_id:
            parent = cast(Chunk, parent_map.get(hit.chunk.id))
            if parent is not None:
                expanded.append(
                    ChunkHit(
                        chunk=parent,
                        score=hit.score,
                        rank=hit.rank,
                        search_type=hit.search_type,
                    )
                )
            else:
                expanded.append(hit)
        else:
            expanded.append(hit)
    return expanded


async def assemble_context(
    hits: list[ChunkHit],
    ctx: AccessContext,
    chunk_store: ChunkStore,
    parent_context: bool = True,
    token_budget: int = 4000,
) -> tuple[str, list[dict[str, Any]]]:
    """Assemble retrieved chunks into a context string with citations.

    Args:
        hits: Reranked ChunkHits.
        ctx: Access context (for parent fetching).
        chunk_store: Chunk store for parent expansion.
        parent_context: Whether to expand children to parents.
        token_budget: Maximum tokens for the context.

    Returns:
        (context_string, citations) where context_string contains
        [citation_id] markers and citations is a list of dicts with
        id, chunk_id, document_id, document_title, section_path, page,
        text_snippet.
    """
    # Deduplicate by chunk ID
    unique_hits = _deduplicate(hits)

    # Expand children to parents
    if parent_context:
        expanded = await _expand_children_to_parents(unique_hits, chunk_store, ctx)
        # Re-deduplicate after expansion
        unique_hits = _deduplicate(expanded)

    # Apply token budget
    context_parts: list[str] = []
    total_tokens = 0
    citations: list[dict[str, Any]] = []

    for idx, hit in enumerate(unique_hits, start=1):
        chunk = hit.chunk
        citation_text = f"[{idx}] {chunk.text}"
        part_tokens = _count_tokens(citation_text)

        if total_tokens + part_tokens > token_budget:
            if context_parts:
                break
            # First item alone exceeds budget - truncate chunk text to fit
            marker_tokens = _count_tokens(f"[{idx}] ")
            available = token_budget - marker_tokens
            if available <= 0:
                break
            truncated_words = chunk.text.split()[:available]
            citation_text = f"[{idx}] " + " ".join(truncated_words)
            part_tokens = _count_tokens(citation_text)

        context_parts.append(citation_text)
        total_tokens += part_tokens

        citations.append({
            "id": idx,
            "chunk_id": str(chunk.id),
            "document_id": str(chunk.document_id),
            "document_title": None,  # Would be populated from document store
            "section_path": chunk.section_path,
            "page": chunk.page,
            "text_snippet": chunk.text[:200],
        })

    context_string = "\n\n".join(context_parts)
    return context_string, citations
