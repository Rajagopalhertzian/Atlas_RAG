"""Tests for ingestion/enrich.py - metadata enrichment."""

from __future__ import annotations

from uuid import uuid4

from atlasrag.core.models import Chunk, Document, DocumentStatus
from atlasrag.ingestion.enrich import compute_content_hash, enrich_chunks, enrich_document


class TestComputeContentHash:
    """Test content hash computation."""

    def test_deterministic(self):
        """Same text produces same hash."""
        h1 = compute_content_hash("hello world")
        h2 = compute_content_hash("hello world")
        assert h1 == h2
        assert len(h1) == 64  # SHA-256 hex

    def test_different_text_different_hash(self):
        """Different text produces different hash."""
        h1 = compute_content_hash("hello world")
        h2 = compute_content_hash("hello world!")
        assert h1 != h2


class TestEnrichDocument:
    """Test document enrichment."""

    def test_sets_content_hash(self):
        doc = Document(
            id=uuid4(),
            tenant_id="tenant-1",
            title="Test",
            content_hash="",
            status=DocumentStatus.PENDING,
        )
        enriched = enrich_document(doc, "hello world")
        assert enriched.content_hash == compute_content_hash("hello world")

    def test_sets_acl_principals(self):
        doc = Document(
            id=uuid4(),
            tenant_id="tenant-1",
            content_hash="abc",
            status=DocumentStatus.PENDING,
        )
        enriched = enrich_document(doc, "text", acl_principals=["group:hr"])
        assert enriched.acl_principals == ["group:hr"]

    def test_sets_status_indexed(self):
        doc = Document(
            id=uuid4(),
            tenant_id="tenant-1",
            content_hash="abc",
            status=DocumentStatus.PENDING,
        )
        enriched = enrich_document(doc, "text")
        assert enriched.status == DocumentStatus.INDEXED


class TestEnrichChunks:
    """Test chunk enrichment."""

    def test_sets_document_id_and_tenant(self):
        chunks = [
            Chunk(
                id=uuid4(),
                document_id=uuid4(),
                doc_version=1,
                tenant_id="old",
                chunk_type=__import__("atlasrag.core.models", fromlist=["ChunkType"]).ChunkType.CHILD,
                text="test",
            )
        ]
        enriched = enrich_chunks(
            chunks, uuid4(), 1, "tenant-1", acl_principals=["group:hr"]
        )
        for chunk in enriched:
            assert chunk.tenant_id == "tenant-1"
            assert chunk.doc_version == 1

    def test_copies_acl_principals(self):
        chunks = [
            Chunk(
                id=uuid4(),
                document_id=uuid4(),
                doc_version=1,
                tenant_id="tenant-1",
                chunk_type=__import__("atlasrag.core.models", fromlist=["ChunkType"]).ChunkType.CHILD,
                text="test",
                acl_principals=[],
            )
        ]
        enriched = enrich_chunks(
            chunks, uuid4(), 1, "tenant-1", acl_principals=["group:hr"]
        )
        assert enriched[0].acl_principals == ["group:hr"]
