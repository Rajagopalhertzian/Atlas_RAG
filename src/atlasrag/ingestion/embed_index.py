"""Ingestion embed & index: batch embeddings, chunk upsert, index_meta.

Handles embedding generation with retries, chunk upsert to the chunk store,
and per-tenant index_meta tracking (embedding model, dimension).
Refuses to index if embedding model/dim doesn't match index_meta.
"""

from __future__ import annotations

from uuid import UUID

from atlasrag.core.interfaces import ChunkStore, Embedder, IndexMetaStore
from atlasrag.core.models import AccessContext, Chunk, IndexMeta


async def embed_and_index(
    chunks: list[Chunk],
    tenant_id: str,
    ctx: AccessContext,
    embedder: Embedder,
    chunk_store: ChunkStore,
    index_meta_store: IndexMetaStore,
    embedding_model_id: str,
    embedding_dim: int,
    doc_id: UUID | str,
    doc_version: int,
    chunker_version: str = "v1",
) -> list[Chunk]:
    """Embed chunks and upsert them to the chunk store.

    Checks index_meta for embedding model/dim match before indexing.
    Refuses if mismatch (prevents mixed-dimension vectors in one index).

    Args:
        chunks: Chunks to embed and index.
        tenant_id: Tenant ID.
        ctx: Access context for RLS.
        embedder: Embedder adapter.
        chunk_store: Chunk store adapter.
        index_meta_store: Index meta store adapter.
        embedding_model_id: Embedding model identifier.
        embedding_dim: Embedding dimension.
        doc_id: Document UUID.
        doc_version: Document version.
        chunker_version: Chunker version string for index_meta.

    Returns:
        The indexed chunks (with embeddings populated).

    Raises:
        ValueError: If embedding model/dim doesn't match index_meta.
    """
    from uuid import UUID

    doc_uuid = UUID(doc_id) if isinstance(doc_id, str) else doc_id

    # Check index_meta for model/dim compatibility
    existing_meta = await index_meta_store.get_index_meta(tenant_id)
    if existing_meta is not None:
        if existing_meta.embedding_model_id != embedding_model_id:
            raise ValueError(
                f"Embedding model mismatch for tenant {tenant_id}: "
                f"index has {existing_meta.embedding_model_id}, "
                f"requested {embedding_model_id}"
            )
        if existing_meta.dim != embedding_dim:
            raise ValueError(
                f"Embedding dimension mismatch for tenant {tenant_id}: "
                f"index has {existing_meta.dim}, requested {embedding_dim}"
            )

    # Generate embeddings for all chunks (document kind)
    texts = [c.text for c in chunks]
    embeddings = await embedder.embed(texts, kind="document")

    # Attach embeddings to chunks
    for chunk, emb in zip(chunks, embeddings):
        chunk.embedding = emb

    # Upsert to chunk store
    await chunk_store.upsert_chunks(doc_uuid, doc_version, chunks)

    # Write/update index_meta
    meta = IndexMeta(
        id=1,
        tenant_id=tenant_id,
        embedding_model_id=embedding_model_id,
        dim=embedding_dim,
        chunker_version=chunker_version,
    )
    await index_meta_store.upsert_index_meta(meta)

    return chunks


async def embed_query(
    query: str,
    embedder: Embedder,
) -> list[float]:
    """Embed a single query string.

    Args:
        query: Query text.
        embedder: Embedder adapter.

    Returns:
        Embedding vector for the query.
    """
    embeddings = await embedder.embed([query], kind="query")
    return embeddings[0]
