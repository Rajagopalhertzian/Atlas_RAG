"""Tests for ingestion/versioning.py - content-hash dedup, versioning, tombstones."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from atlasrag.core.models import Chunk, Document, DocumentStatus
from atlasrag.ingestion.versioning import (
    chunk_hashes_match,
    compute_content_hash,
    create_new_version,
    should_reingest,
    tombstone_chunks,
)


class TestShouldReingest:
    """Test re-ingestion decision logic."""

    def test_new_document_should_ingest(self):
        assert should_reingest(None, "hash123") == (True, "new_document")

    def test_unchanged_content_skip(self):
        doc = Document(
            id=uuid4(),
            tenant_id="t",
            content_hash="same_hash",
            status=DocumentStatus.INDEXED,
            is_current=True,
        )
        assert should_reingest(doc, "same_hash") == (False, "content_unchanged")

    def test_changed_content_ingest(self):
        doc = Document(
            id=uuid4(),
            tenant_id="t",
            content_hash="old_hash",
            status=DocumentStatus.INDEXED,
            is_current=True,
        )
        assert should_reingest(doc, "new_hash") == (True, "content_changed")


class TestCreateNewVersion:
    """Test document version creation."""

    def test_increments_version(self):
        existing = Document(
            id=uuid4(),
            tenant_id="t",
            title="Original",
            content_hash="old",
            version=1,
            is_current=True,
            acl_principals=["group:hr"],
        )
        new = create_new_version(existing, "new_hash")
        assert new.version == 2
        assert new.is_current is True
        assert new.content_hash == "new_hash"
        assert existing.is_current is False

    def test_preserves_acl(self):
        existing = Document(
            id=uuid4(),
            tenant_id="t",
            title="Original",
            content_hash="old",
            version=1,
            is_current=True,
            acl_principals=["group:hr", "group:eng"],
        )
        new = create_new_version(existing, "new_hash")
        assert new.acl_principals == ["group:hr", "group:eng"]


class TestTombstoneChunks:
    """Test chunk tombstoning (soft delete)."""

    def test_marks_chunks_deleted(self):
        now = datetime.now(UTC)
        chunks = [
            Chunk(
                id=uuid4(),
                document_id=uuid4(),
                doc_version=1,
                tenant_id="t",
                chunk_type=__import__("atlasrag.core.models", fromlist=["ChunkType"]).ChunkType.CHILD,
                text="test",
                is_current=True,
                deleted_at=None,
            )
        ]
        result = tombstone_chunks(chunks)
        assert result[0].is_current is False
        assert result[0].deleted_at is not None
        assert result[0].deleted_at <= now


class TestContentHash:
    """Test content hash in versioning module (duplicated from enrich)."""

    def test_deterministic(self):
        assert compute_content_hash("hello") == compute_content_hash("hello")


class TestChunkHashesMatch:
    """Test chunk comparison."""

    def test_identical_chunks_match(self):
        chunks_a = [
            Chunk(
                id=uuid4(),
                document_id=uuid4(),
                doc_version=1,
                tenant_id="t",
                chunk_type=__import__("atlasrag.core.models", fromlist=["ChunkType"]).ChunkType.CHILD,
                text="hello",
            )
        ]
        chunks_b = [
            Chunk(
                id=uuid4(),
                document_id=uuid4(),
                doc_version=1,
                tenant_id="t",
                chunk_type=__import__("atlasrag.core.models", fromlist=["ChunkType"]).ChunkType.CHILD,
                text="hello",
            )
        ]
        assert chunk_hashes_match(chunks_a, chunks_b) is True

    def test_different_length_no_match(self):
        chunks_a = [
            Chunk(
                id=uuid4(),
                document_id=uuid4(),
                doc_version=1,
                tenant_id="t",
                chunk_type=__import__("atlasrag.core.models", fromlist=["ChunkType"]).ChunkType.CHILD,
                text="hello",
            )
        ]
        chunks_b = []
        assert chunk_hashes_match(chunks_a, chunks_b) is False
