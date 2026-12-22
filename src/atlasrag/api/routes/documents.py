"""Document management routes - M1 implementation.

Wires up the ingestion pipeline (detect, parse, enrich, chunk, embed, index)
and document store for upload, list, get, and delete operations.
"""

from __future__ import annotations

import hashlib
import json
from uuid import UUID, uuid4

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status

from atlasrag.core.errors import (
    AuthenticationError,
    NotFoundError,
    QuotaExceededError,
    ValidationError,
)
from atlasrag.core.interfaces import ServiceContainer
from atlasrag.core.models import (
    AccessContext,
    Document,
    DocumentResponse,
    DocumentStatus,
)
from atlasrag.core.security import TokenPayload, token_to_access_context, verify_token
from atlasrag.ingestion.detect import sniff_mime
from atlasrag.ingestion.pipeline import IngestionPipeline

router = APIRouter()


def _get_container(request: Request) -> ServiceContainer:
    """Get the service container from request app state."""
    container: ServiceContainer | None = getattr(request.app.state, "container", None)
    if container is None:
        from atlasrag.adapters.fake import create_fake_container

        container = create_fake_container()
    return container


async def get_access_context(
    authorization: str | None = None,
) -> AccessContext:
    """Extract and verify JWT to produce an AccessContext."""
    if not authorization or not authorization.startswith("Bearer "):
        return AccessContext(
            user_id="dev-user",
            tenant_id="default",
            principals=frozenset({"user:dev-user", "tenant:default", "public"}),
            roles=frozenset(),
        )

    token = authorization[7:]  # Remove "Bearer "
    payload = verify_token(token)
    if not isinstance(payload, TokenPayload):
        raise AuthenticationError("Invalid token type")
    return token_to_access_context(payload)


@router.post(
    "",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a document",
)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    acl_principals: str = Form(default="[]"),
    authorization: str | None = None,
) -> DocumentResponse:
    """Upload a document for ingestion and indexing."""
    ctx = await get_access_context(authorization)
    container = _get_container(request)

    try:
        acl = json.loads(acl_principals)
        if not isinstance(acl, list):
            raise ValidationError("acl_principals must be a JSON array")
    except json.JSONDecodeError as e:
        raise ValidationError(f"Invalid JSON in acl_principals: {e}")

    # Validate file
    if not file.filename:
        raise ValidationError("Filename is required")

    # Read file content
    content = await file.read()
    if not content:
        raise ValidationError("Empty file")

    # MIME detection
    mime = sniff_mime(content)

    # Compute content hash for deduplication
    content_hash = hashlib.sha256(content).hexdigest()

    # Check for existing document by content hash (idempotency)
    doc_store = container.document_store
    existing = await doc_store.get_document_by_hash(ctx.tenant_id, content_hash)
    if existing and existing.is_current:
        return DocumentResponse(
            id=existing.id,
            tenant_id=existing.tenant_id,
            title=existing.title,
            mime=existing.mime,
            status=existing.status,
            version=existing.version,
            created_at=existing.created_at,
        )

    # Quota check
    tenant_store = container.tenant_store
    try:
        await tenant_store.check_quota(ctx.tenant_id, "documents", 1)
    except QuotaExceededError as e:
        raise QuotaExceededError(
            str(e), quota_type="documents", limit=e.details.get("limit", 0),
            current=e.details.get("current", 0),
        )

    # Create document record
    doc_id = uuid4()
    doc = Document(
        id=doc_id,
        tenant_id=ctx.tenant_id,
        source=file.filename,
        uri=f"/v1/documents/{doc_id}",
        title=file.filename,
        mime=mime,
        content_hash=content_hash,
        version=1,
        is_current=True,
        acl_principals=acl,
        status=DocumentStatus.PENDING,
    )
    await doc_store.create_document(doc)

    # Run ingestion pipeline
    pipeline = IngestionPipeline(
        document_store=doc_store,
        chunk_store=container.chunk_store,
        ingest_job_store=container.ingest_job_store,
        index_meta_store=container.index_meta_store,
        parsers=container.document_parsers,
        embedder=container.embedder,
        embedding_model_id="fake-embedder",
        embedding_dim=384,
    )

    try:
        await pipeline.ingest_document(
            doc_id=str(doc.id),
            tenant_id=ctx.tenant_id,
            blob=content,
            mime=mime,
            title=file.filename,
            acl_principals=acl,
            ctx=ctx,
        )
    except Exception as e:
        doc.status = DocumentStatus.FAILED
        doc.error = str(e)
        await doc_store.update_document(doc)
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {e}")

    return DocumentResponse(
        id=doc.id,
        tenant_id=doc.tenant_id,
        title=doc.title,
        mime=doc.mime,
        status=doc.status,
        version=doc.version,
        created_at=doc.created_at,
    )


@router.get("", response_model=list[DocumentResponse])
async def list_documents(
    request: Request,
    limit: int = 100,
    offset: int = 0,
    status_filter: DocumentStatus | None = None,
    authorization: str | None = None,
) -> list[DocumentResponse]:
    """List documents for the current tenant with ACL filtering."""
    ctx = await get_access_context(authorization)
    container = _get_container(request)

    doc_store = container.document_store
    documents = await doc_store.list_documents(
        ctx=ctx,
        limit=limit,
        offset=offset,
        status=status_filter,
    )

    return [
        DocumentResponse(
            id=d.id,
            tenant_id=d.tenant_id,
            title=d.title,
            mime=d.mime,
            status=d.status,
            version=d.version,
            created_at=d.created_at,
        )
        for d in documents
    ]


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    request: Request,
    document_id: UUID,
    authorization: str | None = None,
) -> DocumentResponse:
    """Get a specific document by ID with ACL check."""
    ctx = await get_access_context(authorization)
    container = _get_container(request)

    doc_store = container.document_store
    doc = await doc_store.get_document(document_id, ctx)
    if doc is None:
        raise NotFoundError("Document", str(document_id))

    return DocumentResponse(
        id=doc.id,
        tenant_id=doc.tenant_id,
        title=doc.title,
        mime=doc.mime,
        status=doc.status,
        version=doc.version,
        created_at=doc.created_at,
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    request: Request,
    document_id: UUID,
    authorization: str | None = None,
) -> None:
    """Soft delete a document and tombstone its chunks."""
    ctx = await get_access_context(authorization)
    container = _get_container(request)

    doc_store = container.document_store
    chunk_store = container.chunk_store

    doc = await doc_store.get_document(document_id, ctx)
    if doc is None:
        raise NotFoundError("Document", str(document_id))

    # Tombstone chunks
    await chunk_store.tombstone_document(document_id)

    # Soft delete document
    success = await doc_store.delete_document(document_id, ctx)
    if not success:
        raise NotFoundError("Document", str(document_id))
