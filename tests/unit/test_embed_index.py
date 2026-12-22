"""Tests for ingestion/embed_index.py - batch embeddings, upsert, index_meta."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from atlasrag.core.interfaces import ChunkStore, Embedder, IndexMetaStore
from atlasrag.core.models import AccessContext, Chunk, ChunkType, IndexMeta
from atlasrag.ingestion.embed_index import embed_and_index, embed_query


class FakeEmbedStore(Embedder):
    """Fake embedder that records calls."""

    def __init__(self, model_id: str = "fake-embedder", dim: int = 384, fail: bool = False):
        self._model_id = model_id
        self._dim = dim
        self.fail = fail
        self.call_count = 0
        self.embed_kind: str | None = None

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def dim(self) -> int:
        return self._dim

    async def embed(self, texts: list[str], kind: str) -> list[list[float]]:
        self.call_count += 1
        self.embed_kind = kind
        if self.fail:
            raise RuntimeError("embedder failure")
        return [[0.1, 0.2, 0.3] * (self._dim // 3) for _ in texts]


class FakeChunkStoreForEmbed(ChunkStore):
    """Fake chunk store that records upsert calls."""

    def __init__(self):
        self.upserted: list[tuple[UUID, int, list[Chunk]]] = []

    async def upsert_chunks(self, doc_id: UUID, version: int, chunks: list[Chunk]) -> None:
        self.upserted.append((doc_id, version, chunks))

    async def dense_search(
        self,
        qvec: list[float],
        k: int,
        ctx: AccessContext,
        filters: dict | None = None,
    ) -> list:  # type: ignore[override]
        return []

    async def keyword_search(
        self,
        query: str,
        k: int,
        ctx: AccessContext,
        filters: dict | None = None,
    ) -> list:  # type: ignore[override]
        return []

    async def tombstone_document(self, doc_id: UUID) -> None:  # type: ignore[override]
        pass

    async def get_parents(self, chunk_ids: list[UUID], ctx: AccessContext) -> list:  # type: ignore[override]
        return []

    async def get_chunk_by_id(self, chunk_id: UUID, ctx: AccessContext):  # type: ignore[override]
        return None

    async def get_chunks_by_document(self, doc_id: UUID, ctx: AccessContext) -> list:  # type: ignore[override]
        return []

    async def count_chunks(self, ctx: AccessContext, filters: dict | None = None) -> int:  # type: ignore[override]
        return 0


class FakeIndexMetaStoreForEmbed(IndexMetaStore):
    """Fake index meta store that records upserts."""

    def __init__(self, existing: IndexMeta | None = None):
        self._existing = existing
        self.upserted: list[IndexMeta] = []

    async def upsert_index_meta(self, meta: IndexMeta) -> IndexMeta:
        self.upserted.append(meta)
        self._existing = meta
        return meta

    async def get_index_meta(self, tenant_id: str) -> IndexMeta | None:
        return self._existing

    async def delete_index_meta(self, tenant_id: str) -> bool:  # type: ignore[override]
        self._existing = None
        return True


@pytest.fixture
def ctx():
    return AccessContext(user_id="alice", tenant_id="acme")


@pytest.fixture
def chunks():
    return [
        Chunk(
            id=uuid4(),
            document_id=uuid4(),
            doc_version=1,
            tenant_id="acme",
            chunk_type=ChunkType.CHILD,
            text="chunk one",
        ),
        Chunk(
            id=uuid4(),
            document_id=uuid4(),
            doc_version=1,
            tenant_id="acme",
            chunk_type=ChunkType.CHILD,
            text="chunk two",
        ),
    ]


class TestEmbedAndIndex:
    """Test embed_and_index function."""

    @pytest.mark.asyncio
    async def test_embeds_and_upserts_chunks(self, ctx, chunks):
        embedder = FakeEmbedStore(dim=384)
        chunk_store = FakeChunkStoreForEmbed()
        meta_store = FakeIndexMetaStoreForEmbed()

        result = await embed_and_index(
            chunks=chunks,
            tenant_id="acme",
            ctx=ctx,
            embedder=embedder,
            chunk_store=chunk_store,
            index_meta_store=meta_store,
            embedding_model_id="fake-embedder",
            embedding_dim=384,
            doc_id=chunks[0].document_id,
            doc_version=1,
        )

        # Embeddings attached
        assert result[0].embedding is not None
        assert result[1].embedding is not None
        assert len(result[0].embedding) == 384

        # Upsert called
        assert len(chunk_store.upserted) == 1
        assert chunk_store.upserted[0][1] == 1  # doc_version

        # Index meta written
        assert len(meta_store.upserted) == 1
        assert meta_store.upserted[0].tenant_id == "acme"
        assert meta_store.upserted[0].embedding_model_id == "fake-embedder"
        assert meta_store.upserted[0].dim == 384

    @pytest.mark.asyncio
    async def test_embeds_with_document_kind(self, ctx, chunks):
        embedder = FakeEmbedStore()
        chunk_store = FakeChunkStoreForEmbed()
        meta_store = FakeIndexMetaStoreForEmbed()

        await embed_and_index(
            chunks=chunks,
            tenant_id="acme",
            ctx=ctx,
            embedder=embedder,
            chunk_store=chunk_store,
            index_meta_store=meta_store,
            embedding_model_id="m",
            embedding_dim=384,
            doc_id=chunks[0].document_id,
            doc_version=1,
        )

        assert embedder.embed_kind == "document"

    @pytest.mark.asyncio
    async def test_refuses_model_mismatch(self, ctx, chunks):
        """Existing index_meta with different model should raise ValueError."""
        existing = IndexMeta(
            id=1,
            tenant_id="acme",
            embedding_model_id="other-model",
            dim=384,
            chunker_version="v1",
        )
        embedder = FakeEmbedStore()
        chunk_store = FakeChunkStoreForEmbed()
        meta_store = FakeIndexMetaStoreForEmbed(existing=existing)

        with pytest.raises(ValueError, match="Embedding model mismatch"):
            await embed_and_index(
                chunks=chunks,
                tenant_id="acme",
                ctx=ctx,
                embedder=embedder,
                chunk_store=chunk_store,
                index_meta_store=meta_store,
                embedding_model_id="fake-embedder",
                embedding_dim=384,
                doc_id=chunks[0].document_id,
                doc_version=1,
            )

    @pytest.mark.asyncio
    async def test_refuses_dim_mismatch(self, ctx, chunks):
        """Existing index_meta with different dim should raise ValueError."""
        existing = IndexMeta(
            id=1,
            tenant_id="acme",
            embedding_model_id="fake-embedder",
            dim=768,
            chunker_version="v1",
        )
        embedder = FakeEmbedStore()
        chunk_store = FakeChunkStoreForEmbed()
        meta_store = FakeIndexMetaStoreForEmbed(existing=existing)

        with pytest.raises(ValueError, match="Embedding dimension mismatch"):
            await embed_and_index(
                chunks=chunks,
                tenant_id="acme",
                ctx=ctx,
                embedder=embedder,
                chunk_store=chunk_store,
                index_meta_store=meta_store,
                embedding_model_id="fake-embedder",
                embedding_dim=384,
                doc_id=chunks[0].document_id,
                doc_version=1,
            )

    @pytest.mark.asyncio
    async def test_no_existing_meta_writes_meta(self, ctx, chunks):
        """First indexing writes index_meta."""
        embedder = FakeEmbedStore()
        chunk_store = FakeChunkStoreForEmbed()
        meta_store = FakeIndexMetaStoreForEmbed(existing=None)

        await embed_and_index(
            chunks=chunks,
            tenant_id="acme",
            ctx=ctx,
            embedder=embedder,
            chunk_store=chunk_store,
            index_meta_store=meta_store,
            embedding_model_id="fake-embedder",
            embedding_dim=384,
            doc_id=chunks[0].document_id,
            doc_version=1,
        )

        assert len(meta_store.upserted) == 1

    @pytest.mark.asyncio
    async def test_doc_id_string_converted(self, ctx, chunks):
        """String doc_id is converted to UUID."""
        embedder = FakeEmbedStore()
        chunk_store = FakeChunkStoreForEmbed()
        meta_store = FakeIndexMetaStoreForEmbed()

        await embed_and_index(
            chunks=chunks,
            tenant_id="acme",
            ctx=ctx,
            embedder=embedder,
            chunk_store=chunk_store,
            index_meta_store=meta_store,
            embedding_model_id="m",
            embedding_dim=384,
            doc_id=str(chunks[0].document_id),
            doc_version=1,
        )

        assert isinstance(chunk_store.upserted[0][0], UUID)

    @pytest.mark.asyncio
    async def test_chunker_version_propagated(self, ctx, chunks):
        embedder = FakeEmbedStore()
        chunk_store = FakeChunkStoreForEmbed()
        meta_store = FakeIndexMetaStoreForEmbed()

        await embed_and_index(
            chunks=chunks,
            tenant_id="acme",
            ctx=ctx,
            embedder=embedder,
            chunk_store=chunk_store,
            index_meta_store=meta_store,
            embedding_model_id="m",
            embedding_dim=384,
            doc_id=chunks[0].document_id,
            doc_version=1,
            chunker_version="v2",
        )

        assert meta_store.upserted[0].chunker_version == "v2"

    @pytest.mark.asyncio
    async def test_embedder_failure_propagates(self, ctx, chunks):
        embedder = FakeEmbedStore(fail=True)
        chunk_store = FakeChunkStoreForEmbed()
        meta_store = FakeIndexMetaStoreForEmbed()

        with pytest.raises(RuntimeError, match="embedder failure"):
            await embed_and_index(
                chunks=chunks,
                tenant_id="acme",
                ctx=ctx,
                embedder=embedder,
                chunk_store=chunk_store,
                index_meta_store=meta_store,
                embedding_model_id="m",
                embedding_dim=384,
                doc_id=chunks[0].document_id,
                doc_version=1,
            )


class TestEmbedQuery:
    """Test embed_query function."""

    @pytest.mark.asyncio
    async def test_embeds_single_query(self):
        embedder = FakeEmbedStore(dim=384)
        result = await embed_query("what is the HR policy?", embedder)
        assert len(result) == 384
        assert embedder.embed_kind == "query"

    @pytest.mark.asyncio
    async def test_empty_query_returns_vector(self):
        embedder = FakeEmbedStore(dim=384)
        result = await embed_query("", embedder)
        assert len(result) == 384
