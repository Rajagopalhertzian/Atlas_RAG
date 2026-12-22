"""Ingestion versioning: content-hash dedup, versioning, tombstones.

Handles idempotent re-ingestion: if content hash unchanged, skip;
if changed, create a new version and mark old chunks is_current=false;
deletion sets tombstones and deleted_at.
"""

from __future__ import annotations

from atlasrag.core.models import Chunk, Document, DocumentStatus


def should_reingest(
    existing: Document | None,
    new_content_hash: str,
) -> tuple[bool, str]:
    """Determine whether a document should be re-ingested.

    Args:
        existing: Existing document record, or None if new.
        new_content_hash: SHA-256 hash of the new content.

    Returns:
        (should_ingest, reason) tuple.
    """
    if existing is None:
        return True, "new_document"

    if existing.content_hash == new_content_hash:
        return False, "content_unchanged"

    if existing.content_hash != new_content_hash and existing.is_current:
        return True, "content_changed"

    return True, "document_exists"


def create_new_version(
    existing: Document,
    new_hash: str,
    new_title: str | None = None,
    new_mime: str | None = None,
) -> Document:
    """Create a new version of an existing document.

    Marks the existing document as not current and returns a new Document
    with incremented version number.

    Args:
        existing: The current document record.
        new_hash: Content hash of the new version.
        new_title: Optional new title.
        new_mime: Optional new MIME type.

    Returns:
        New Document with version incremented and is_current=True.
    """
    # Mark existing as not current
    existing.is_current = False
    existing.updated_at = existing.updated_at  # preserve, caller sets

    return Document(
        tenant_id=existing.tenant_id,
        source=existing.source,
        uri=existing.uri,
        title=new_title or existing.title,
        mime=new_mime or existing.mime,
        content_hash=new_hash,
        version=existing.version + 1,
        is_current=True,
        acl_principals=list(existing.acl_principals),
        parser_used=existing.parser_used,
        parse_confidence=existing.parse_confidence,
        status=DocumentStatus.PENDING,
    )


def tombstone_chunks(chunks: list[Chunk]) -> list[Chunk]:
    """Mark all chunks as tombstoned (soft delete).

    Sets is_current=False and deleted_at on each chunk.

    Args:
        chunks: Chunks to tombstone (mutated and returned).

    Returns:
        The tombstoned chunks.
    """
    from datetime import UTC, datetime

    now = datetime.now(UTC)
    for chunk in chunks:
        chunk.is_current = False
        chunk.deleted_at = now
    return chunks


def compute_content_hash(text: str) -> str:
    """Compute SHA-256 content hash of a document's text.

    Args:
        text: Full document text.

    Returns:
        Hex-encoded SHA-256 hash (64 characters).
    """
    import hashlib

    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def chunk_hashes_match(chunks_a: list[Chunk], chunks_b: list[Chunk]) -> bool:
    """Check if two chunk lists have identical content (by text hash).

    Used to determine if re-indexing is needed.

    Args:
        chunks_a: First chunk list.
        chunks_b: Second chunk list.

    Returns:
        True if the chunk texts are identical in order and content.
    """
    if len(chunks_a) != len(chunks_b):
        return False
    return all(a.text == b.text for a, b in zip(chunks_a, chunks_b))
