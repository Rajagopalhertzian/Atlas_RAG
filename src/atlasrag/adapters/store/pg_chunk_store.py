"""PostgreSQL chunk store adapter (pgvector + FTS).

Implements dense_search (cosine similarity with ACL predicate in WHERE)
and keyword_search (websearch_to_tsquery + ts_rank_cd with ACL predicate).
Uses over-fetch factor and iterative scanning to handle pgvector's
approximate index caveat with restrictive filters.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text

from atlasrag.core.interfaces import ChunkStore
from atlasrag.core.models import AccessContext, Chunk, ChunkHit
from atlasrag.retrieval.acl import build_sql_predicate


class PgChunkStore(ChunkStore):
    """PostgreSQL-backed chunk store using pgvector and full-text search."""

    def __init__(self, session_factory: Any) -> None:  # noqa: ANN401
        """Initialize with an async session factory.

        Args:
            session_factory: Callable returning AsyncSession instances.
        """
        self._session_factory = session_factory

    async def upsert_chunks(
        self,
        doc_id: UUID,
        version: int,
        chunks: list[Chunk],
    ) -> None:
        async with self._session_factory() as session:
            for chunk in chunks:
                await session.execute(
                    text("""
                        INSERT INTO chunks (
                            id, document_id, doc_version, parent_id, tenant_id,
                            chunk_type, text, section_path, page, t_start, t_end,
                            token_count, metadata, acl_principals, embedding,
                            is_current, deleted_at
                        ) VALUES (
                            :id, :document_id, :doc_version, :parent_id, :tenant_id,
                            :chunk_type, :text, :section_path, :page, :t_start, :t_end,
                            :token_count, :metadata, :acl_principals, :embedding,
                            :is_current, :deleted_at
                        )
                        ON CONFLICT (id) DO UPDATE SET
                            doc_version = EXCLUDED.doc_version,
                            text = EXCLUDED.text,
                            embedding = EXCLUDED.embedding,
                            is_current = EXCLUDED.is_current,
                            updated_at = now()
                    """),
                    {
                        "id": str(chunk.id),
                        "document_id": str(chunk.document_id),
                        "doc_version": chunk.doc_version,
                        "parent_id": str(chunk.parent_id) if chunk.parent_id else None,
                        "tenant_id": chunk.tenant_id,
                        "chunk_type": chunk.chunk_type.value,
                        "text": chunk.text,
                        "section_path": chunk.section_path,
                        "page": chunk.page,
                        "t_start": chunk.t_start,
                        "t_end": chunk.t_end,
                        "token_count": chunk.token_count,
                        "metadata": str(chunk.metadata),
                        "acl_principals": chunk.acl_principals,
                        "embedding": str(chunk.embedding) if chunk.embedding else None,
                        "is_current": chunk.is_current,
                        "deleted_at": str(chunk.deleted_at) if chunk.deleted_at else None,
                    },
                )
            await session.commit()

    async def dense_search(
        self,
        qvec: list[float],
        k: int,
        ctx: AccessContext,
        filters: dict[str, Any] | None = None,
    ) -> list[ChunkHit]:
        """Vector similarity search with ACL filtering.

        Uses cosine distance with pgvector HNSW index. Applies over-fetch
        factor (k * 4) to mitigate approximate index caveat with restrictive
        ACL filters, then re-ranks and limits to k.
        """
        predicate, params = build_sql_predicate(ctx)
        # Add extra filters
        if filters:
            for key, value in filters.items():
                if key == "chunk_type":
                    predicate += f" AND chunk_type = :{key}"
                    params[key] = value

        over_fetch = max(k * 4, 100)

        sql = f"""
            SELECT id, document_id, doc_version, parent_id, tenant_id, chunk_type,
                   text, section_path, page, token_count, metadata, acl_principals,
                   embedding, 1 - (embedding <=> :qvec::vector) AS score
            FROM chunks
            WHERE {predicate}
            AND embedding IS NOT NULL
            ORDER BY embedding <=> :qvec::vector
            LIMIT :limit
        """

        params["qvec"] = "[" + ",".join(str(v) for v in qvec) + "]"
        params["limit"] = over_fetch

        async with self._session_factory() as session:
            result = await session.execute(text(sql), params)
            rows = result.fetchall()

        hits = []
        for row in rows[:k]:
            hit = ChunkHit(
                chunk=Chunk(
                    id=row.id,
                    document_id=row.document_id,
                    doc_version=row.doc_version,
                    parent_id=row.parent_id,
                    tenant_id=row.tenant_id,
                    chunk_type=row.chunk_type,
                    text=row.text,
                    section_path=row.section_path,
                    page=row.page,
                    token_count=row.token_count,
                ),
                score=float(row.score),
                search_type="dense",
            )
            hits.append(hit)

        for i, hit in enumerate(hits):
            hit.rank = i + 1

        return hits

    async def keyword_search(
        self,
        query: str,
        k: int,
        ctx: AccessContext,
        filters: dict[str, Any] | None = None,
    ) -> list[ChunkHit]:
        """Full-text search with ACL filtering.

        Uses PostgreSQL websearch_to_tsquery and ts_rank_cd ranking.
        """
        predicate, params = build_sql_predicate(ctx)
        if filters:
            for key, value in filters.items():
                if key == "chunk_type":
                    predicate += f" AND chunk_type = :{key}"
                    params[key] = value

        sql = f"""
            SELECT id, document_id, doc_version, parent_id, tenant_id, chunk_type,
                   text, section_path, page, token_count, metadata, acl_principals,
                   ts_rank_cd(to_tsvector('english', text), :tsquery) AS score
            FROM chunks
            WHERE {predicate}
            AND to_tsvector('english', text) @@ :tsquery
            ORDER BY score DESC
            LIMIT :limit
        """

        params["tsquery"] = query
        params["limit"] = k

        async with self._session_factory() as session:
            result = await session.execute(text(sql), params)
            rows = result.fetchall()

        hits = []
        for row in rows:
            hit = ChunkHit(
                chunk=Chunk(
                    id=row.id,
                    document_id=row.document_id,
                    doc_version=row.doc_version,
                    parent_id=row.parent_id,
                    tenant_id=row.tenant_id,
                    chunk_type=row.chunk_type,
                    text=row.text,
                    section_path=row.section_path,
                    page=row.page,
                    token_count=row.token_count,
                ),
                score=float(row.score),
                search_type="keyword",
            )
            hits.append(hit)

        for i, hit in enumerate(hits):
            hit.rank = i + 1

        return hits

    async def tombstone_document(self, doc_id: UUID) -> None:
        async with self._session_factory() as session:
            await session.execute(
                text("""
                    UPDATE chunks
                    SET is_current = false, deleted_at = now()
                    WHERE document_id = :doc_id AND is_current = true
                """),
                {"doc_id": str(doc_id)},
            )
            await session.commit()

    async def get_parents(
        self,
        chunk_ids: list[UUID],
        ctx: AccessContext,
    ) -> list[Chunk]:
        predicate, params = build_sql_predicate(ctx)
        id_list = ",".join(f":id{i}" for i in range(len(chunk_ids)))
        for i, cid in enumerate(chunk_ids):
            params[f"id{i}"] = str(cid)

        sql = f"""
            SELECT id, document_id, doc_version, parent_id, tenant_id, chunk_type,
                   text, section_path, page, token_count
            FROM chunks
            WHERE {predicate}
            AND chunk_type = 'parent'
            AND id IN ({id_list})
        """

        async with self._session_factory() as session:
            result = await session.execute(text(sql), params)
            rows = result.fetchall()

        return [
            Chunk(
                id=row.id,
                document_id=row.document_id,
                doc_version=row.doc_version,
                parent_id=row.parent_id,
                tenant_id=row.tenant_id,
                chunk_type=row.chunk_type,
                text=row.text,
                section_path=row.section_path,
                page=row.page,
                token_count=row.token_count,
            )
            for row in rows
        ]

    async def get_chunk_by_id(
        self,
        chunk_id: UUID,
        ctx: AccessContext,
    ) -> Chunk | None:
        predicate, params = build_sql_predicate(ctx)
        params["chunk_id"] = str(chunk_id)

        sql = f"""
            SELECT id, document_id, doc_version, parent_id, tenant_id, chunk_type,
                   text, section_path, page, token_count
            FROM chunks
            WHERE {predicate}
            AND id = :chunk_id
        """

        async with self._session_factory() as session:
            result = await session.execute(text(sql), params)
            row = result.fetchone()

        if not row:
            return None

        return Chunk(
            id=row.id,
            document_id=row.document_id,
            doc_version=row.doc_version,
            parent_id=row.parent_id,
            tenant_id=row.tenant_id,
            chunk_type=row.chunk_type,
            text=row.text,
            section_path=row.section_path,
            page=row.page,
            token_count=row.token_count,
        )

    async def get_chunks_by_document(
        self,
        doc_id: UUID,
        ctx: AccessContext,
    ) -> list[Chunk]:
        predicate, params = build_sql_predicate(ctx)
        params["doc_id"] = str(doc_id)

        sql = f"""
            SELECT id, document_id, doc_version, parent_id, tenant_id, chunk_type,
                   text, section_path, page, token_count
            FROM chunks
            WHERE {predicate}
            AND document_id = :doc_id
        """

        async with self._session_factory() as session:
            result = await session.execute(text(sql), params)
            rows = result.fetchall()

        return [
            Chunk(
                id=row.id,
                document_id=row.document_id,
                doc_version=row.doc_version,
                parent_id=row.parent_id,
                tenant_id=row.tenant_id,
                chunk_type=row.chunk_type,
                text=row.text,
                section_path=row.section_path,
                page=row.page,
                token_count=row.token_count,
            )
            for row in rows
        ]

    async def count_chunks(
        self,
        ctx: AccessContext,
        filters: dict[str, Any] | None = None,
    ) -> int:
        predicate, params = build_sql_predicate(ctx)
        if filters:
            for key, value in filters.items():
                if key == "chunk_type":
                    predicate += f" AND chunk_type = :{key}"
                    params[key] = value

        sql = f"""
            SELECT COUNT(*) FROM chunks WHERE {predicate}
        """

        async with self._session_factory() as session:
            result = await session.execute(text(sql), params)
            row = result.fetchone()

        return int(row[0]) if row else 0
