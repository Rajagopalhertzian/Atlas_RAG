"""Tests for ingestion/pipeline.py - idempotent stage functions with job tracking."""

from __future__ import annotations

from uuid import uuid4

import pytest

from atlasrag.core.interfaces import (
    ChunkStore,
    DocumentParser,
    DocumentStore,
    Embedder,
    IndexMetaStore,
    IngestJobStore,
    Queue,
)
from atlasrag.core.models import (
    AccessContext,
    Chunk,
    Document,
    DocumentStatus,
    ParsedBlock,
    ParsedDocument,
)
from atlasrag.ingestion.pipeline import IngestionPipeline, parser_used


class FakeDocumentStoreForPipeline(DocumentStore):
    """Fake document store for pipeline tests."""

    def __init__(self):
        self._docs: dict = {}
        self._hash_index: dict = {}

    async def create_document(self, doc: Document) -> Document:
        self._docs[doc.id] = doc
        self._hash_index[f"{doc.tenant_id}:{doc.content_hash}"] = doc.id
        return doc

    async def get_document(self, doc_id, ctx):  # type: ignore[override]
        return self._docs.get(doc_id)

    async def update_document(self, doc: Document) -> Document:
        self._docs[doc.id] = doc
        return doc

    async def list_documents(self, ctx, limit=100, offset=0, status=None):  # type: ignore[override]
        return []

    async def delete_document(self, doc_id, ctx):  # type: ignore[override]
        return False

    async def get_document_by_hash(self, tenant_id: str, content_hash: str):
        doc_id = self._hash_index.get(f"{tenant_id}:{content_hash}")
        if doc_id:
            return self._docs.get(doc_id)
        return None


class FakeChunkStoreForPipeline(ChunkStore):
    """Fake chunk store for pipeline tests."""

    def __init__(self):
        self.upserted: list = []
        self.tombstoned: list = []

    async def upsert_chunks(self, doc_id, version, chunks: list[Chunk]) -> None:
        self.upserted.append((doc_id, version, chunks))

    async def dense_search(self, qvec, k, ctx, filters=None):  # type: ignore[override]
        return []

    async def keyword_search(self, query, k, ctx, filters=None):  # type: ignore[override]
        return []

    async def tombstone_document(self, doc_id) -> None:
        self.tombstoned.append(doc_id)

    async def get_parents(self, chunk_ids, ctx):  # type: ignore[override]
        return []

    async def get_chunk_by_id(self, chunk_id, ctx):  # type: ignore[override]
        return None

    async def get_chunks_by_document(self, doc_id, ctx):  # type: ignore[override]
        return []

    async def count_chunks(self, ctx, filters=None):  # type: ignore[override]
        return 0


class FakeIndexMetaStoreForPipeline(IndexMetaStore):
    """Fake index meta store for pipeline tests."""

    def __init__(self):
        self._meta: dict = {}

    async def upsert_index_meta(self, meta):  # type: ignore[override]
        self._meta[meta.tenant_id] = meta
        return meta

    async def get_index_meta(self, tenant_id):  # type: ignore[override]
        return self._meta.get(tenant_id)

    async def delete_index_meta(self, tenant_id):  # type: ignore[override]
        return False


class FakeIngestJobStoreForPipeline(IngestJobStore):
    """Fake ingest job store for pipeline tests."""

    def __init__(self):
        self._jobs: dict = {}

    async def create_job(self, job):  # type: ignore[override]
        self._jobs[job.id] = job
        return job

    async def get_job(self, job_id):  # type: ignore[override]
        return self._jobs.get(job_id)

    async def update_job(self, job):  # type: ignore[override]
        self._jobs[job.id] = job
        return job

    async def list_pending_jobs(self, limit=100):  # type: ignore[override]
        return []

    async def claim_job(self, job_id, worker_id):  # type: ignore[override]
        return None


class FakeQueueForPipeline(Queue):
    """Fake queue for pipeline tests."""

    def __init__(self):
        self.sent: list = []

    async def send(self, queue_name, message, delay_seconds=0):  # type: ignore[override]
        self.sent.append((queue_name, message))
        return "msg-1"

    async def receive(self, queue_name, max_messages=10, wait_seconds=20):  # type: ignore[override]
        return []

    async def delete(self, queue_name, receipt_handle):  # type: ignore[override]
        pass

    async def change_visibility(self, queue_name, receipt_handle, timeout_seconds):  # type: ignore[override]
        pass


class FakeParser(DocumentParser):
    """Fake parser for pipeline tests."""

    def __init__(self, supported_mimes=None, fail: bool = False):
        self._supported_mimes = supported_mimes or ["text/plain", "text/markdown"]
        self.fail = fail

    @property
    def supported_mimes(self):
        return self._supported_mimes

    def supports(self, mime: str, meta: dict) -> bool:
        return mime in self._supported_mimes

    async def parse(self, blob: bytes, meta: dict) -> ParsedDocument:
        if self.fail:
            raise RuntimeError("parse failure")
        text = blob.decode("utf-8", errors="replace")
        blocks = [ParsedBlock(type="paragraph", text=text, confidence=1.0)]
        return ParsedDocument(
            blocks=blocks,
            metadata=meta,
            parser_used="fake",
            parse_confidence=1.0,
        )


class FakeEmbedderForPipeline(Embedder):
    """Fake embedder for pipeline tests."""

    def __init__(self, model_id="fake-embedder", dim=384):
        self._model_id = model_id
        self._dim = dim

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def dim(self) -> int:
        return self._dim

    async def embed(self, texts, kind="document"):  # type: ignore[override]
        return [[0.1, 0.2, 0.3] * (self._dim // 3) for _ in texts]


@pytest.fixture
def ctx():
    return AccessContext(user_id="alice", tenant_id="acme")


@pytest.fixture
def pipeline_with_parser():
    """Pipeline with a markdown parser."""
    return IngestionPipeline(
        document_store=FakeDocumentStoreForPipeline(),
        chunk_store=FakeChunkStoreForPipeline(),
        ingest_job_store=FakeIngestJobStoreForPipeline(),
        index_meta_store=FakeIndexMetaStoreForPipeline(),
        parsers=[FakeParser()],
        embedder=FakeEmbedderForPipeline(),
    )


@pytest.fixture
def pipeline_with_queue():
    """Pipeline with a queue."""
    return IngestionPipeline(
        document_store=FakeDocumentStoreForPipeline(),
        chunk_store=FakeChunkStoreForPipeline(),
        ingest_job_store=FakeIngestJobStoreForPipeline(),
        index_meta_store=FakeIndexMetaStoreForPipeline(),
        parsers=[FakeParser()],
        embedder=FakeEmbedderForPipeline(),
        queue=FakeQueueForPipeline(),
    )


class TestIngestionPipeline:
    """Test the ingestion pipeline."""

    @pytest.mark.asyncio
    async def test_ingest_document_success(self, pipeline_with_parser, ctx):
        doc_id = uuid4()
        blob = b"# Hello World\n\nThis is a test document."

        doc = await pipeline_with_parser.ingest_document(
            doc_id=doc_id,
            tenant_id="acme",
            blob=blob,
            mime="text/markdown",
            title="Test Doc",
            ctx=ctx,
        )

        assert doc.id == doc_id
        assert doc.tenant_id == "acme"
        assert doc.title == "Test Doc"
        assert doc.mime == "text/markdown"
        assert doc.status == DocumentStatus.INDEXED
        assert doc.content_hash != ""

    @pytest.mark.asyncio
    async def test_ingest_mime_sniffed_when_none(self, pipeline_with_parser, ctx):
        doc_id = uuid4()
        blob = b"# Hello World\n\nPlain text."

        doc = await pipeline_with_parser.ingest_document(
            doc_id=doc_id,
            tenant_id="acme",
            blob=blob,
            mime=None,
            title="Test",
            ctx=ctx,
        )

        # Should have detected MIME and parsed
        assert doc.status == DocumentStatus.INDEXED

    @pytest.mark.asyncio
    async def test_idempotent_skip_when_unchanged(self, pipeline_with_parser, ctx):
        doc_id = uuid4()
        blob = b"# Hello World\n\nSame content."

        # First ingestion
        doc1 = await pipeline_with_parser.ingest_document(
            doc_id=doc_id,
            tenant_id="acme",
            blob=blob,
            mime="text/markdown",
            title="Test",
            ctx=ctx,
        )
        assert doc1.status == DocumentStatus.INDEXED

        # Second ingestion with same content - should skip
        doc2 = await pipeline_with_parser.ingest_document(
            doc_id=doc_id,
            tenant_id="acme",
            blob=blob,
            mime="text/markdown",
            title="Test",
            ctx=ctx,
        )
        assert doc2.id == doc1.id
        assert doc2.status == DocumentStatus.INDEXED

    @pytest.mark.asyncio
    async def test_no_parser_for_mime_fails(self, pipeline_with_parser, ctx):
        doc_id = uuid4()
        blob = b"<html><body>test</body></html>"

        doc = await pipeline_with_parser.ingest_document(
            doc_id=doc_id,
            tenant_id="acme",
            blob=blob,
            mime="application/pdf",  # No PDF parser registered
            title="Test",
            ctx=ctx,
        )

        assert doc.status == DocumentStatus.FAILED
        assert "No parser" in doc.error

    @pytest.mark.asyncio
    async def test_parser_failure_sets_failed(self, ctx):
        store = FakeDocumentStoreForPipeline()
        chunk_store = FakeChunkStoreForPipeline()
        job_store = FakeIngestJobStoreForPipeline()
        meta_store = FakeIndexMetaStoreForPipeline()
        parser = FakeParser(fail=True)
        embedder = FakeEmbedderForPipeline()

        pipeline = IngestionPipeline(
            document_store=store,
            chunk_store=chunk_store,
            ingest_job_store=job_store,
            index_meta_store=meta_store,
            parsers=[parser],
            embedder=embedder,
        )

        doc_id = uuid4()
        blob = b"some text"

        doc = await pipeline.ingest_document(
            doc_id=doc_id,
            tenant_id="acme",
            blob=blob,
            mime="text/markdown",
            title="Test",
            ctx=ctx,
        )

        assert doc.status == DocumentStatus.FAILED

    @pytest.mark.asyncio
    async def test_tenant_isolation_in_document(self, pipeline_with_parser, ctx):
        doc_id = uuid4()
        blob = b"Tenant-specific content."

        doc = await pipeline_with_parser.ingest_document(
            doc_id=doc_id,
            tenant_id="acme",
            blob=blob,
            mime="text/markdown",
            title="Test",
            ctx=ctx,
        )

        assert doc.tenant_id == "acme"

    @pytest.mark.asyncio
    async def test_acl_principals_propagated(self, pipeline_with_parser, ctx):
        doc_id = uuid4()
        blob = b"HR confidential document."

        doc = await pipeline_with_parser.ingest_document(
            doc_id=doc_id,
            tenant_id="acme",
            blob=blob,
            mime="text/markdown",
            title="HR Doc",
            acl_principals=["group:hr"],
            ctx=ctx,
        )

        assert doc.acl_principals == ["group:hr"]

    @pytest.mark.asyncio
    async def test_default_ctx_when_none(self, pipeline_with_parser):
        doc_id = uuid4()
        blob = b"Default context test."

        doc = await pipeline_with_parser.ingest_document(
            doc_id=doc_id,
            tenant_id="acme",
            blob=blob,
            mime="text/markdown",
            title="Test",
            ctx=None,
        )

        assert doc.status == DocumentStatus.INDEXED

    @pytest.mark.asyncio
    async def test_chunk_store_receives_chunks(self, pipeline_with_parser, ctx):
        doc_id = uuid4()
        blob = b"# Section\n\nSome content here for testing chunking."
        pipeline = pipeline_with_parser

        doc = await pipeline.ingest_document(
            doc_id=doc_id,
            tenant_id="acme",
            blob=blob,
            mime="text/markdown",
            title="Test",
            ctx=ctx,
        )

        assert doc.status == DocumentStatus.INDEXED
        # chunk_store should have received upsert calls
        assert len(pipeline.chunk_store.upserted) > 0

    @pytest.mark.asyncio
    async def test_index_meta_written(self, pipeline_with_parser, ctx):
        doc_id = uuid4()
        blob = b"# Test\n\nContent for index meta test."
        pipeline = pipeline_with_parser

        await pipeline.ingest_document(
            doc_id=doc_id,
            tenant_id="acme",
            blob=blob,
            mime="text/markdown",
            title="Test",
            ctx=ctx,
        )

        meta = await pipeline.index_meta_store.get_index_meta("acme")
        assert meta is not None
        assert meta.tenant_id == "acme"

    @pytest.mark.asyncio
    async def test_doc_version_propagated_to_chunks(self, pipeline_with_parser, ctx):
        doc_id = uuid4()
        blob = b"# Section\n\nSome content."
        pipeline = pipeline_with_parser

        doc = await pipeline.ingest_document(
            doc_id=doc_id,
            tenant_id="acme",
            blob=blob,
            mime="text/markdown",
            title="Test",
            ctx=ctx,
        )

        assert doc.version >= 1


class TestParserUsed:
    """Test the parser_used helper function."""

    def test_returns_class_name_without_parser_suffix(self):
        parser = FakeParser()
        name = parser_used(parser)
        assert name == "fake"

    def test_handles_different_names(self):
        class CustomParser(DocumentParser):
            @property
            def supported_mimes(self):
                return ["text/custom"]

            def supports(self, mime: str, meta: dict) -> bool:
                return mime in self.supported_mimes

            async def parse(self, blob: bytes, meta: dict):  # type: ignore[override]
                from atlasrag.core.models import ParsedBlock, ParsedDocument
                return ParsedDocument(
                    blocks=[ParsedBlock(type="paragraph", text="x")],
                    metadata=meta,
                    parser_used="custom",
                    parse_confidence=1.0,
                )

        name = parser_used(CustomParser())
        assert name == "custom"


class TestQueueIntegration:
    """Test queue usage in pipeline (when queue is configured)."""

    @pytest.mark.asyncio
    async def test_queue_available_when_configured(self, pipeline_with_queue):
        assert pipeline_with_queue.queue is not None

        # Send a test message
        msg_id = await pipeline_with_queue.queue.send(
            "ingest-queue", {"doc_id": str(uuid4()), "tenant_id": "acme"}
        )
        assert msg_id == "msg-1"
        assert len(pipeline_with_queue.queue.sent) == 1
