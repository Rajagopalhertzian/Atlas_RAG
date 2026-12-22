"""AtlasRAG core interfaces (Ports).

All external dependencies are accessed through these interfaces.
Business logic never imports vendor SDKs directly.
"""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from atlasrag.core.models import (
    AccessContext,
    Chunk,
    ChunkHit,
    Document,
    DocumentStatus,
    IndexMeta,
    IngestJob,
    IngestJobStatus,
    LLMRequest,
    LLMResponse,
    ParsedDocument,
    Rail,
    RailContext,
    RailResult,
    SqlExecutor,
    SqlResult,
    Tenant,
    TenantQuota,
    TenantSettings,
    TenantStatus,
    TenantTier,
    Tracer,
)


# =============================================================================
# LLM Interface
# =============================================================================


class LLMClient(ABC):
    """Interface for LLM providers."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Unique provider identifier (e.g., 'groq', 'openai', 'ollama', 'fake')."""

    @property
    @abstractmethod
    def model_id(self) -> str:
        """Model identifier (e.g., 'llama-3.3-70b-versatile')."""

    @abstractmethod
    async def generate(self, request: LLMRequest) -> LLMResponse:
        """Generate a completion."""

    @abstractmethod
    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        """Stream a completion token by token."""


# =============================================================================
# Embedder Interface
# =============================================================================


class Embedder(ABC):
    """Interface for embedding providers."""

    @property
    @abstractmethod
    def model_id(self) -> str:
        """Model identifier."""

    @property
    @abstractmethod
    def dim(self) -> int:
        """Embedding dimension."""

    @abstractmethod
    async def embed(self, texts: list[str], kind: Literal["query", "document"]) -> list[list[float]]:
        """Generate embeddings for texts.

        Args:
            texts: List of texts to embed
            kind: "query" or "document" - some models use different prompts/pooling

        Returns:
            List of embedding vectors
        """


# =============================================================================
# Reranker Interface
# =============================================================================


class Reranker(ABC):
    """Interface for cross-encoder rerankers."""

    @property
    @abstractmethod
    def model_id(self) -> str:
        """Model identifier."""

    @abstractmethod
    async def rerank(self, query: str, candidates: list[ChunkHit], top_n: int) -> list[ChunkHit]:
        """Rerank candidates by relevance to query.

        Args:
            query: Search query
            candidates: List of chunk hits to rerank
            top_n: Number of top results to return

        Returns:
            Reranked list of chunk hits (max length top_n)
        """


# =============================================================================
# Chunk Store Interface
# =============================================================================


class ChunkStore(ABC):
    """Interface for chunk storage and retrieval (pgvector + FTS)."""

    @abstractmethod
    async def upsert_chunks(self, doc_id: UUID, version: int, chunks: list[Chunk]) -> None:
        """Insert or update chunks for a document version."""

    @abstractmethod
    async def dense_search(
        self,
        qvec: list[float],
        k: int,
        ctx: AccessContext,
        filters: Optional[dict] = None,
    ) -> list[ChunkHit]:
        """Vector similarity search with ACL filtering."""

    @abstractmethod
    async def keyword_search(
        self,
        query: str,
        k: int,
        ctx: AccessContext,
        filters: Optional[dict] = None,
    ) -> list[ChunkHit]:
        """Full-text search with ACL filtering."""

    @abstractmethod
    async def tombstone_document(self, doc_id: UUID) -> None:
        """Mark all chunks of a document as deleted (soft delete)."""

    @abstractmethod
    async def get_parents(self, chunk_ids: list[UUID], ctx: AccessContext) -> list[Chunk]:
        """Fetch parent chunks for child chunk IDs."""

    @abstractmethod
    async def get_chunk_by_id(self, chunk_id: UUID, ctx: AccessContext) -> Optional[Chunk]:
        """Get a single chunk by ID with ACL check."""

    @abstractmethod
    async def get_chunks_by_document(self, doc_id: UUID, ctx: AccessContext) -> list[Chunk]:
        """Get all chunks for a document with ACL check."""

    @abstractmethod
    async def count_chunks(self, ctx: AccessContext, filters: Optional[dict] = None) -> int:
        """Count chunks matching filters with ACL check."""


# =============================================================================
# Document Parser Interface
# =============================================================================


class DocumentParser(ABC):
    """Interface for document parsers."""

    @property
    @abstractmethod
    def supported_mimes(self) -> list[str]:
        """List of supported MIME types."""

    @abstractmethod
    def supports(self, mime: str, meta: dict) -> bool:
        """Check if this parser can handle the given MIME type and metadata."""

    @abstractmethod
    async def parse(self, blob: bytes, meta: dict) -> ParsedDocument:
        """Parse document blob into structured blocks."""


# =============================================================================
# Rail/Guardrail Interface
# =============================================================================


class Rail(ABC):
    """Interface for guardrails."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique rail identifier."""

    @property
    @abstractmethod
    def stage(self) -> Literal["input", "retrieval", "tool", "output"]:
        """Pipeline stage this rail operates on."""

    @abstractmethod
    async def check(self, ctx: RailContext) -> RailResult:
        """Run the rail check.

        Args:
            ctx: Rail context with access context and request data

        Returns:
            RailResult with action (allow/modify/block) and optional payload
        """


# =============================================================================
# SQL Executor Interface
# =============================================================================


class SqlExecutor(ABC):
    """Interface for validated read-only SQL execution."""

    @abstractmethod
    async def run(self, sql: str, params: dict, ctx: AccessContext) -> SqlResult:
        """Execute a validated read-only SQL query with RLS.

        Args:
            sql: SQL query (must be SELECT only)
            params: Query parameters
            ctx: Access context for RLS

        Returns:
            SqlResult with rows and metadata
        """

    @abstractmethod
    async def validate(self, sql: str) -> None:
        """Validate SQL is read-only and safe.

        Raises:
            SQLValidationError: If SQL is not a safe SELECT query
        """


# =============================================================================
# Tracer Interface
# =============================================================================


class Tracer(ABC):
    """Interface for distributed tracing."""

    @abstractmethod
    def span(self, name: str, **attrs: Any):
        """Create a span context manager.

        Args:
            name: Span name
            **attrs: Span attributes

        Returns:
            Context manager for the span
        """

    @abstractmethod
    def inject_context(self, carrier: dict[str, str]) -> None:
        """Inject trace context into carrier (for propagation)."""

    @abstractmethod
    def extract_context(self, carrier: dict[str, str]) -> None:
        """Extract trace context from carrier."""


# =============================================================================
# Document Store Interface
# =============================================================================


class DocumentStore(ABC):
    """Interface for document metadata storage."""

    @abstractmethod
    async def create_document(self, doc: Document) -> Document:
        """Create a new document record."""

    @abstractmethod
    async def get_document(self, doc_id: UUID, ctx: AccessContext) -> Optional[Document]:
        """Get document by ID with ACL check."""

    @abstractmethod
    async def update_document(self, doc: Document) -> Document:
        """Update document metadata."""

    @abstractmethod
    async def list_documents(
        self,
        ctx: AccessContext,
        limit: int = 100,
        offset: int = 0,
        status: Optional[DocumentStatus] = None,
    ) -> list[Document]:
        """List documents with ACL filtering."""

    @abstractmethod
    async def delete_document(self, doc_id: UUID, ctx: AccessContext) -> bool:
        """Soft delete a document."""

    @abstractmethod
    async def get_document_by_hash(self, tenant_id: str, content_hash: str) -> Optional[Document]:
        """Find existing document by content hash (for deduplication)."""


# =============================================================================
# Ingest Job Store Interface
# =============================================================================


class IngestJobStore(ABC):
    """Interface for ingestion job tracking."""

    @abstractmethod
    async def create_job(self, job: IngestJob) -> IngestJob:
        """Create a new ingestion job."""

    @abstractmethod
    async def get_job(self, job_id: UUID) -> Optional[IngestJob]:
        """Get job by ID."""

    @abstractmethod
    async def update_job(self, job: IngestJob) -> IngestJob:
        """Update job status."""

    @abstractmethod
    async def list_pending_jobs(self, limit: int = 100) -> list[IngestJob]:
        """List pending jobs for processing."""

    @abstractmethod
    async def claim_job(self, job_id: UUID, worker_id: str) -> Optional[IngestJob]:
        """Atomically claim a pending job for processing."""


# =============================================================================
# Index Meta Store Interface
# =============================================================================


class IndexMetaStore(ABC):
    """Interface for per-tenant index metadata."""

    @abstractmethod
    async def upsert_index_meta(self, meta: IndexMeta) -> IndexMeta:
        """Create or update index metadata for a tenant."""

    @abstractmethod
    async def get_index_meta(self, tenant_id: str) -> Optional[IndexMeta]:
        """Get index metadata for a tenant."""

    @abstractmethod
    async def delete_index_meta(self, tenant_id: str) -> bool:
        """Delete index metadata for a tenant."""


# =============================================================================
# Tenant Store Interface
# =============================================================================


class TenantStore(ABC):
    """Interface for tenant management."""

    @abstractmethod
    async def create_tenant(self, tenant: Tenant) -> Tenant:
        """Create a new tenant."""

    @abstractmethod
    async def get_tenant(self, tenant_id: str) -> Optional[Tenant]:
        """Get tenant by ID."""

    @abstractmethod
    async def update_tenant(self, tenant: Tenant) -> Tenant:
        """Update tenant configuration."""

    @abstractmethod
    async def delete_tenant(self, tenant_id: str, hard: bool = False) -> bool:
        """Delete tenant (soft by default)."""

    @abstractmethod
    async def list_tenants(self, limit: int = 100, offset: int = 0) -> list[Tenant]:
        """List all tenants."""

    @abstractmethod
    async def check_quota(self, tenant_id: str, quota_type: str, amount: int = 1) -> TenantQuota:
        """Check and reserve quota for tenant.

        Returns:
            Updated quota status

        Raises:
            QuotaExceededError: If quota would be exceeded
        """

    @abstractmethod
    async def release_quota(self, tenant_id: str, quota_type: str, amount: int = 1) -> None:
        """Release reserved quota (e.g., on failure)."""

    @abstractmethod
    async def get_quota_usage(self, tenant_id: str) -> dict[str, int]:
        """Get current quota usage for tenant."""


# =============================================================================
# Cost Ledger Interface
# =============================================================================


class CostLedgerEntry(BaseModel):
    """Single cost ledger entry."""

    id: UUID = Field(default_factory=lambda: UUID(int=0))
    tenant_id: str
    user_id: str
    trace_id: str
    model_role: Literal["generator", "router", "judge", "guard", "vision", "embedder", "reranker"]
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CostLedger(ABC):
    """Interface for cost tracking."""

    @abstractmethod
    async def record(self, entry: CostLedgerEntry) -> None:
        """Record a cost entry."""

    @abstractmethod
    async def get_tenant_costs(
        self,
        tenant_id: str,
        start: datetime,
        end: datetime,
    ) -> list[CostLedgerEntry]:
        """Get costs for a tenant in date range."""

    @abstractmethod
    async def get_user_costs(
        self,
        tenant_id: str,
        user_id: str,
        start: datetime,
        end: datetime,
    ) -> list[CostLedgerEntry]:
        """Get costs for a user in date range."""


# =============================================================================
# Audit Log Interface
# =============================================================================


class AuditLogEntry(BaseModel):
    """Audit log entry."""

    id: UUID = Field(default_factory=lambda: UUID(int=0))
    tenant_id: str
    actor_user_id: str
    action: str
    resource_type: str
    resource_id: str | None = None
    severity: Literal["info", "warning", "critical"] = "info"
    details: dict[str, Any] = Field(default_factory=dict)
    ip_address: str | None = None
    user_agent: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AuditLog(ABC):
    """Interface for audit logging."""

    @abstractmethod
    async def log(self, entry: AuditLogEntry) -> None:
        """Write an audit log entry."""

    @abstractmethod
    async def query(
        self,
        tenant_id: str | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
        severity: str | None = None,
        limit: int = 100,
    ) -> list[AuditLogEntry]:
        """Query audit logs."""


# =============================================================================
# Queue Interface (for SQS/Step Functions)
# =============================================================================


class QueueMessage(BaseModel):
    """Queue message."""

    id: str
    body: dict[str, Any]
    receipt_handle: str | None = None
    attributes: dict[str, str] = Field(default_factory=dict)


class Queue(ABC):
    """Interface for message queues."""

    @abstractmethod
    async def send(self, queue_name: str, message: dict[str, Any], delay_seconds: int = 0) -> str:
        """Send a message to queue. Returns message ID."""

    @abstractmethod
    async def receive(self, queue_name: str, max_messages: int = 10, wait_seconds: int = 20) -> list[QueueMessage]:
        """Receive messages from queue."""

    @abstractmethod
    async def delete(self, queue_name: str, receipt_handle: str) -> None:
        """Delete a message from queue."""

    @abstractmethod
    async def change_visibility(self, queue_name: str, receipt_handle: str, timeout_seconds: int) -> None:
        """Change message visibility timeout."""


# =============================================================================
# Object Storage Interface
# =============================================================================


class ObjectStore(ABC):
    """Interface for object storage (S3-compatible)."""

    @abstractmethod
    async def put(self, bucket: str, key: str, data: bytes, content_type: str | None = None) -> str:
        """Upload object. Returns ETag or version ID."""

    @abstractmethod
    async def get(self, bucket: str, key: str) -> bytes:
        """Download object."""

    @abstractmethod
    async def delete(self, bucket: str, key: str) -> None:
        """Delete object."""

    @abstractmethod
    async def exists(self, bucket: str, key: str) -> bool:
        """Check if object exists."""

    @abstractmethod
    async def presign_get(self, bucket: str, key: str, expires_in: int = 3600) -> str:
        """Generate presigned GET URL."""

    @abstractmethod
    async def presign_put(self, bucket: str, key: str, expires_in: int = 3600) -> str:
        """Generate presigned PUT URL."""


# =============================================================================
# Cache Interface
# =============================================================================


class Cache(ABC):
    """Interface for key-value cache."""

    @abstractmethod
    async def get(self, key: str) -> Optional[bytes]:
        """Get value by key."""

    @abstractmethod
    async def set(self, key: str, value: bytes, ttl_seconds: int | None = None) -> None:
        """Set key-value with optional TTL."""

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Delete key."""

    @abstractmethod
    async def exists(self, key: str) -> bool:
        """Check if key exists."""

    @abstractmethod
    async def clear_namespace(self, namespace: str) -> None:
        """Clear all keys in namespace (e.g., tenant_id:)."""


# =============================================================================
# Composite Interface for Dependency Injection
# =============================================================================


class ServiceContainer:
    """Container for all service interfaces.

    Used for dependency injection in the application.
    """

    # Core services
    llm_generator: LLMClient
    llm_router: LLMClient
    llm_judge: LLMClient
    llm_guard: LLMClient
    llm_vision: LLMClient

    embedder: Embedder
    reranker: Reranker

    chunk_store: ChunkStore
    document_store: DocumentStore
    ingest_job_store: IngestJobStore
    index_meta_store: IndexMetaStore

    document_parsers: list[DocumentParser]

    rails: list[Rail]

    sql_executor: SqlExecutor
    tracer: Tracer

    tenant_store: TenantStore
    cost_ledger: CostLedger
    audit_log: AuditLog

    queue: Queue
    object_store: ObjectStore
    cache: Cache