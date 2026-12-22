"""Ingestion pipeline: idempotent stage functions with job tracking.

Stages: detect -> parse -> enrich -> chunk -> embed_index -> versioning.
Each stage is idempotent and can be run locally or via SQS/Step Functions.
Uses ingest_jobs for resumable processing.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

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
    Document,
    DocumentStatus,
    ParsedDocument,
)
from atlasrag.ingestion.detect import sniff_mime
from atlasrag.ingestion.embed_index import embed_and_index
from atlasrag.ingestion.enrich import enrich_chunks, enrich_document
from atlasrag.ingestion.versioning import create_new_version


class IngestionStage:
    """A single ingestion stage with typed input/output."""

    def __init__(self, name: str, handler: Any) -> None:  # noqa: ANN401
        self.name = name
        self.handler = handler

    async def run(self, ctx: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = await self.handler(ctx)
        return result


class IngestionPipeline:
    """Orchestrates ingestion stages with job tracking and idempotency.

    Stages:
        detect    - MIME sniffing, PDF text-layer detection
        parse     - Document parsing to ParsedDocument
        enrich    - Metadata, ACL copy, content hash
        chunk     - Parent-child chunking
        embed_index - Embeddings + upsert + index_meta
        versioning - Content-hash dedup, versioning, tombstones
    """

    def __init__(
        self,
        document_store: DocumentStore,
        chunk_store: ChunkStore,
        ingest_job_store: IngestJobStore,
        index_meta_store: IndexMetaStore,
        parsers: list[DocumentParser],
        embedder: Embedder,
        queue: Queue | None = None,
        embedding_model_id: str = "fake-embedder",
        embedding_dim: int = 384,
        chunker_version: str = "v1",
    ) -> None:
        self.document_store = document_store
        self.chunk_store = chunk_store
        self.ingest_job_store = ingest_job_store
        self.index_meta_store = index_meta_store
        self.parsers = parsers
        self.embedder = embedder
        self.queue = queue
        self.embedding_model_id = embedding_model_id
        self.embedding_dim = embedding_dim
        self.chunker_version = chunker_version

    def _select_parser(self, mime: str, meta: dict[str, Any]) -> DocumentParser | None:
        for parser in self.parsers:
            if parser.supports(mime, meta):
                return parser
        return None

    async def ingest_document(
        self,
        doc_id: UUID | str,
        tenant_id: str,
        blob: bytes,
        mime: str | None = None,
        title: str | None = None,
        acl_principals: list[str] | None = None,
        ctx: AccessContext | None = None,
    ) -> Document:
        """Run the full ingestion pipeline for a document.

        Idempotent: if content hash unchanged, skips re-indexing.

        Args:
            doc_id: Document UUID.
            tenant_id: Tenant ID.
            blob: Raw document bytes.
            mime: MIME type (sniffed if not provided).
            title: Document title.
            acl_principals: ACL principals for access control.
            ctx: Access context for RLS enforcement.

        Returns:
            The ingested Document.
        """
        from uuid import UUID

        doc_uuid = UUID(doc_id) if isinstance(doc_id, str) else doc_id

        # Stage 1: Detect
        if mime is None:
            mime = sniff_mime(blob)

        # Check for existing document by content hash
        full_text = blob.decode("utf-8", errors="replace")
        content_hash = self._compute_hash(full_text)

        existing = await self.document_store.get_document_by_hash(tenant_id, content_hash)
        if existing and existing.is_current:
            # Content unchanged - idempotent skip
            existing.status = DocumentStatus.INDEXED
            await self.document_store.update_document(existing)
            return existing

        # Create or update document record
        doc = Document(
            id=doc_uuid,
            tenant_id=tenant_id,
            title=title,
            mime=mime,
            content_hash=content_hash,
            version=1,
            is_current=True,
            acl_principals=acl_principals or [],
            status=DocumentStatus.PENDING,
        )

        if existing and not existing.is_current:
            # New version of a previously deleted doc
            doc = create_new_version(existing, content_hash, title, mime)
            doc.id = doc_uuid
        else:
            await self.document_store.create_document(doc)

        # Stage 2: Parse
        parser = self._select_parser(mime, {})
        if parser is None:
            doc.status = DocumentStatus.FAILED
            doc.error = f"No parser for MIME type: {mime}"
            await self.document_store.update_document(doc)
            return doc

        try:
            parsed: ParsedDocument = await parser.parse(blob, {"mime": mime, "title": title or ""})
        except Exception as exc:  # noqa: BLE001
            doc.status = DocumentStatus.FAILED
            doc.error = f"Parser failed: {exc}"
            await self.document_store.update_document(doc)
            return doc

        # Stage 3: Enrich
        doc = enrich_document(
            doc,
            full_text,
            acl_principals=acl_principals,
            parser_used=parser_used(parser),
            parse_confidence=parsed.parse_confidence,
        )
        await self.document_store.update_document(doc)

        # Stage 4: Chunk
        from atlasrag.ingestion.chunk import chunk_document as chunk_fn

        chunks = chunk_fn(
            str(doc.id),
            tenant_id,
            parsed,
            child_tokens=300,
            child_overlap=40,
            parent_max_tokens=1500,
            doc_version=doc.version,
        )

        # Enrich chunks with ACL and metadata
        chunks = enrich_chunks(
            chunks,
            doc.id,
            doc.version,
            tenant_id,
            acl_principals=doc.acl_principals,
        )

        # Tombstone old chunks if this is a new version
        if existing and existing.id != doc.id:
            fallback_ctx = AccessContext(user_id="system", tenant_id=tenant_id)
            old_chunks = await self.chunk_store.get_chunks_by_document(
                existing.id, ctx or fallback_ctx
            )
            if old_chunks:
                await self.chunk_store.tombstone_document(existing.id)

        # Stage 5: Embed & Index
        chunks = await embed_and_index(
            chunks,
            tenant_id,
            ctx or AccessContext(user_id="system", tenant_id=tenant_id),
            self.embedder,
            self.chunk_store,
            self.index_meta_store,
            self.embedding_model_id,
            self.embedding_dim,
            doc.id,
            doc.version,
            self.chunker_version,
        )

        # Stage 6: Versioning - mark complete
        doc.status = DocumentStatus.INDEXED
        await self.document_store.update_document(doc)

        return doc

    def _compute_hash(self, text: str) -> str:
        import hashlib

        return hashlib.sha256(text.encode("utf-8")).hexdigest()


def parser_used(parser: DocumentParser) -> str:
    """Get a parser name string from a parser instance."""
    return parser.__class__.__name__.lower().replace("parser", "")
