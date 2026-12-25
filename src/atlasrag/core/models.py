from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator


class AccessContext(BaseModel):
    user_id: str
    tenant_id: str
    principals: frozenset[str] = Field(default_factory=frozenset)
    roles: frozenset[str] = Field(default_factory=frozenset)

    @classmethod
    def from_user_tenant(cls, user_id: str, tenant_id: str, groups: list[str] | None = None, roles: list[str] | None = None) -> "AccessContext":
        principals = {"user:" + user_id, "tenant:" + tenant_id}
        if groups:
            principals.update("group:" + g for g in groups)
        if roles:
            principals.update("role:" + r for r in roles)
        # Always add public
        principals.add("public")
        return cls(
            user_id=user_id,
            tenant_id=tenant_id,
            principals=frozenset(principals),
            roles=frozenset(roles or []),
        )

    def can_access(self, acl_principals: list[str]) -> bool:
        """Check if this context can access a resource with given ACL."""
        if not acl_principals:
            return True  # No ACL = public access
        required = set(acl_principals)
        return bool(required & self.principals)


class ChunkType(str, Enum):
    CHILD = "child"
    PARENT = "parent"
    TABLE = "table"
    IMAGE_CAPTION = "image_caption"
    TRANSCRIPT = "transcript"


class Chunk(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    document_id: UUID
    doc_version: int
    parent_id: Optional[UUID] = None
    tenant_id: str
    chunk_type: ChunkType
    text: str
    section_path: Optional[str] = None
    page: Optional[int] = None
    t_start: Optional[float] = None
    t_end: Optional[float] = None
    token_count: Optional[int] = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    acl_principals: list[str] = Field(default_factory=list)
    embedding: Optional[list[float]] = None
    is_current: bool = True
    deleted_at: Optional[datetime] = None


class ChunkHit(BaseModel):
    chunk: Chunk
    score: float
    rank: Optional[int] = None
    search_type: Literal["dense", "keyword", "fused", "reranked"] = "dense"


class ParsedBlock(BaseModel):
    type: Literal["heading", "paragraph", "table", "image", "code", "transcript"]
    text: str
    page: Optional[int] = None
    bbox: Optional[list[float]] = None
    t_start: Optional[float] = None
    t_end: Optional[float] = None
    confidence: float = 1.0
    metadata: dict[str, Any] = Field(default_factory=dict)


class ParsedDocument(BaseModel):
    blocks: list[ParsedBlock]
    metadata: dict[str, Any] = Field(default_factory=dict)
    parser_used: str
    parse_confidence: float


class DocumentStatus(str, Enum):
    PENDING = "pending"
    PARSED = "parsed"
    INDEXED = "indexed"
    FAILED = "failed"
    QUARANTINED = "quarantined"


class Document(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    tenant_id: str
    source: Optional[str] = None
    uri: Optional[str] = None
    title: Optional[str] = None
    mime: Optional[str] = None
    content_hash: str
    version: int = 1
    is_current: bool = True
    acl_principals: list[str] = Field(default_factory=list)
    parser_used: Optional[str] = None
    parse_confidence: Optional[float] = None
    status: DocumentStatus = DocumentStatus.PENDING
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    deleted_at: Optional[datetime] = None


class IngestJobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class IngestJob(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    document_id: UUID
    stage: str
    status: IngestJobStatus = IngestJobStatus.PENDING
    attempts: int = 0
    error: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class IndexMeta(BaseModel):
    id: int = 1
    tenant_id: str
    embedding_model_id: str
    dim: int
    chunker_version: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class LLMRequest(BaseModel):
    role: Literal["generator", "router", "judge", "guard", "vision"]
    messages: list[dict[str, Any]]
    response_schema: Optional[dict[str, Any]] = None
    tools: Optional[list[dict[str, Any]]] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None


class LLMResponse(BaseModel):
    text: str
    parsed: Optional[dict[str, Any]] = None
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    usage: dict[str, int] = Field(default_factory=dict)  # input_tokens, output_tokens
    model: str
    latency_ms: int


class LLMClient:
    async def generate(self, req: LLMRequest) -> LLMResponse: ...
    async def stream(self, req: LLMRequest): ...


class Embedder:
    model_id: str
    dim: int
    async def embed(self, texts: list[str], kind: Literal["query", "document"]) -> list[list[float]]: ...


class Reranker:
    async def rerank(self, query: str, candidates: list[ChunkHit], top_n: int) -> list[ChunkHit]: ...


class ChunkStore:
    async def upsert_chunks(self, doc_id: UUID, version: int, chunks: list[Chunk]) -> None: ...
    async def dense_search(self, qvec: list[float], k: int, ctx: AccessContext, filters: Optional[dict[str, Any]] = None) -> list[ChunkHit]: ...
    async def keyword_search(self, query: str, k: int, ctx: AccessContext, filters: Optional[dict[str, Any]] = None) -> list[ChunkHit]: ...
    async def tombstone_document(self, doc_id: UUID) -> None: ...
    async def get_parents(self, chunk_ids: list[UUID], ctx: AccessContext) -> list[Chunk]: ...


class DocumentParser:
    def supports(self, mime: str, meta: dict[str, Any]) -> bool: ...
    async def parse(self, blob: bytes, meta: dict[str, Any]) -> ParsedDocument: ...


class RailResult(BaseModel):
    action: Literal["allow", "modify", "block"]
    reason: str = ""
    payload: Optional[dict[str, Any]] = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class RailContext(BaseModel):
    access_context: AccessContext
    request_data: dict[str, Any]
    metadata: dict[str, Any] = Field(default_factory=dict)


class Rail:
    name: str
    stage: Literal["input", "retrieval", "tool", "output"]
    async def check(self, ctx: RailContext) -> RailResult: ...


class SqlResult(BaseModel):
    rows: list[dict[str, Any]]
    row_count: int
    columns: list[str]
    execution_time_ms: int


class SqlExecutor:
    async def run(self, sql: str, params: dict[str, Any], ctx: AccessContext) -> SqlResult: ...


class Tracer:
    def span(self, name: str, **attrs): ...


# Multi-tenancy models
class TenantTier(str, Enum):
    FREE = "free"
    PRO = "pro"
    ENTERPRISE = "enterprise"


class TenantStatus(str, Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DELETED = "deleted"


class TenantQuota(BaseModel):
    max_documents: int = 10000
    max_storage_gb: int = 10
    max_chunks: int = 100000
    max_api_calls_per_minute: int = 60
    max_api_calls_per_day: int = 100000


class TenantSettings(BaseModel):
    allowed_parsers: list[str] = ["markdown", "html", "docx", "pptx", "pdf"]
    allowed_llm_providers: list[str] = ["groq", "openai", "anthropic"]
    pii_detection_enabled: bool = True
    injection_detection_enabled: bool = True
    rerank_enabled: bool = True
    sql_enabled: bool = False
    custom_prompts: dict[str, str] = {}


class Tenant(BaseModel):
    id: str
    name: str
    display_name: str
    tier: TenantTier = TenantTier.FREE
    status: TenantStatus = TenantStatus.ACTIVE
    settings: TenantSettings = Field(default_factory=TenantSettings)
    quotas: TenantQuota = Field(default_factory=TenantQuota)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    deleted_at: Optional[datetime] = None


class QuotaCheckResult(BaseModel):
    allowed: bool
    reason: Optional[str] = None
    current_usage: dict[str, Any] = Field(default_factory=dict)
    limits: dict[str, Any] = Field(default_factory=dict)


# API Models
class DocumentUploadRequest(BaseModel):
    acl_principals: list[str] = Field(default_factory=list)
    metadata: Optional[dict] = None


class DocumentResponse(BaseModel):
    id: UUID
    tenant_id: str
    title: Optional[str]
    mime: Optional[str]
    status: DocumentStatus
    version: int
    created_at: datetime


class ChatRequest(BaseModel):
    message: str
    session_id: Optional[UUID] = None
    stream: bool = True


class ChatResponse(BaseModel):
    answer: str
    citations: list[dict] = Field(default_factory=list)
    trace_id: str
    session_id: UUID


class Citation(BaseModel):
    id: int
    chunk_id: UUID
    document_id: UUID
    document_title: Optional[str]
    section_path: Optional[str]
    page: Optional[int]
    text_snippet: str


class HealthResponse(BaseModel):
    status: str = "healthy"
    version: str = "0.1.0"
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))