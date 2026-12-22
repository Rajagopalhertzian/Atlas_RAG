"""Ingestion enrichment: metadata, ACL copy, content hash computation.

Attaches tenant-scoped metadata to chunks, copies document ACL principals,
and computes SHA-256 content hash for deduplication.
"""

from __future__ import annotations

import hashlib
from typing import Any
from uuid import UUID

from atlasrag.core.models import Chunk, Document, DocumentStatus


def compute_content_hash(text: str) -> str:
    """Compute SHA-256 content hash of a document's text.

    Args:
        text: Full document text.

    Returns:
        Hex-encoded SHA-256 hash (64 characters).
    """
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def enrich_document(
    doc: Document,
    full_text: str,
    acl_principals: list[str] | None = None,
    parser_used: str | None = None,
    parse_confidence: float | None = None,
) -> Document:
    """Enrich a document with computed metadata.

    Computes content hash, sets ACL principals, parser info, and status.

    Args:
        doc: Document to enrich (mutated and returned).
        full_text: Full text of the document for hash computation.
        acl_principals: ACL principals to attach (copied to chunks at index time).
        parser_used: Name of the parser that produced the content.
        parse_confidence: Confidence score from the parser.

    Returns:
        The enriched Document.
    """
    doc.content_hash = compute_content_hash(full_text)
    if acl_principals is not None:
        doc.acl_principals = acl_principals
    if parser_used is not None:
        doc.parser_used = parser_used
    if parse_confidence is not None:
        doc.parse_confidence = parse_confidence
    doc.status = DocumentStatus.INDEXED
    return doc


def enrich_chunks(
    chunks: list[Chunk],
    document_id: UUID | str,
    doc_version: int,
    tenant_id: str,
    acl_principals: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
) -> list[Chunk]:
    """Enrich chunks with document-level metadata and ACL.

    Copies document ACL principals to chunks that don't have their own,
    sets document_id, version, tenant_id, and optional metadata.

    Args:
        chunks: Chunks to enrich (mutated and returned).
        document_id: Parent document UUID.
        doc_version: Document version number.
        tenant_id: Tenant ID.
        acl_principals: ACL principals to copy to chunks.
        metadata: Additional metadata to merge into chunk metadata.

    Returns:
        The enriched list of Chunks.
    """
    from uuid import UUID

    doc_uuid = UUID(document_id) if isinstance(document_id, str) else document_id

    for chunk in chunks:
        chunk.document_id = doc_uuid
        chunk.doc_version = doc_version
        chunk.tenant_id = tenant_id
        if acl_principals is not None and not chunk.acl_principals:
            chunk.acl_principals = list(acl_principals)
        if metadata:
            chunk.metadata.update(metadata)

    return chunks
