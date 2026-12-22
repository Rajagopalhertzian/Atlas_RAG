"""Fake adapters for testing and local development.

These provide deterministic, fast implementations of all interfaces
without requiring external services.
"""

import hashlib
import time
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import UUID, uuid4

from atlasrag.core.interfaces import (
    AuditLog,
    AuditLogEntry,
    Cache,
    ChunkStore,
    CostLedger,
    CostLedgerEntry,
    DocumentParser,
    DocumentStore,
    Embedder,
    IndexMetaStore,
    IngestJobStore,
    LLMClient,
    LLMRequest,
    LLMResponse,
    ObjectStore,
    ParsedDocument,
    Queue,
    QueueMessage,
    Rail,
    RailContext,
    RailResult,
    Reranker,
    ServiceContainer,
    SqlExecutor,
    SqlResult,
    TenantStore,
    Tracer,
)
from atlasrag.core.models import (
    AccessContext,
    Chunk,
    ChunkHit,
    ChunkType,
    Document,
    DocumentStatus,
    IndexMeta,
    IngestJob,
    IngestJobStatus,
    ParsedBlock,
    Tenant,
    TenantQuota,
    TenantSettings,
    TenantStatus,
    TenantTier,
)

# =============================================================================
# Fake LLM Client
# =============================================================================


class FakeLLMClient(LLMClient):
    """Deterministic fake LLM for testing.

    Responses are based on hashing the input to ensure determinism.
    """

    def __init__(self, provider_name: str = "fake", model_id: str = "fake", default_latency_ms: int = 10):
        self._provider_name = provider_name
        self._model_id = model_id
        self._default_latency_ms = default_latency_ms
        self._call_count = 0

    @property
    def provider_name(self) -> str:
        return self._provider_name

    @property
    def model_id(self) -> str:
        return self._model_id

    def _deterministic_response(self, prompt: str) -> str:
        """Generate a deterministic response based on prompt hash."""
        hash_val = int(hashlib.sha256(prompt.encode()).hexdigest()[:8], 16)
        responses = [
            "This is a deterministic fake response based on the input.",
            "Based on the context provided, the answer is: fake response.",
            "I cannot answer that question with the given information.",
            "The retrieved documents suggest: fake answer.",
            "According to the knowledge base: fake information.",
        ]
        return responses[hash_val % len(responses)]

    async def generate(self, request: LLMRequest) -> LLMResponse:
        start = time.perf_counter()
        self._call_count += 1

        # Combine all messages into a single prompt for hashing
        prompt = "\n".join(msg.get("content", "") for msg in request.messages)
        text = self._deterministic_response(prompt)

        latency_ms = int((time.perf_counter() - start) * 1000) + self._default_latency_ms

        # Estimate tokens
        input_tokens = sum(len(msg.get("content", "").split()) for msg in request.messages)
        output_tokens = len(text.split())

        return LLMResponse(
            text=text,
            usage={"input_tokens": input_tokens, "output_tokens": output_tokens},
            model=self._model_id,
            latency_ms=latency_ms,
        )

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        response = await self.generate(request)
        # Simulate streaming by yielding chunks
        words = response.text.split()
        for i, word in enumerate(words):
            yield word + (" " if i < len(words) - 1 else "")
            # Small delay to simulate streaming
            import asyncio
            await asyncio.sleep(0.001)


# =============================================================================
# Fake Embedder
# =============================================================================


class FakeEmbedder(Embedder):
    """Hash-based deterministic embedder for testing.

    Generates embeddings by hashing the input text.
    Same text always produces same embedding.
    """

    def __init__(self, model_id: str = "fake-embedder", dim: int = 384):
        self._model_id = model_id
        self._dim = dim

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def dim(self) -> int:
        return self._dim

    def _text_to_embedding(self, text: str) -> list[float]:
        """Convert text to deterministic embedding vector."""
        # Use multiple hash seeds for different dimensions
        result = []
        for i in range(self._dim):
            seed = f"{text}:{i}"
            hash_val = int(hashlib.sha256(seed.encode()).hexdigest()[:8], 16)
            # Normalize to [-1, 1]
            val = (hash_val / 0xFFFFFFFF) * 2 - 1
            result.append(val)
        return result

    async def embed(self, texts: list[str], kind: Literal["query", "document"]) -> list[list[float]]:
        return [self._text_to_embedding(text) for text in texts]


# =============================================================================
# Fake Reranker
# =============================================================================


class FakeReranker(Reranker):
    """No-op reranker that returns candidates in original order."""

    def __init__(self, model_id: str = "fake-reranker"):
        self._model_id = model_id

    @property
    def model_id(self) -> str:
        return self._model_id

    async def rerank(self, query: str, candidates: list[ChunkHit], top_n: int) -> list[ChunkHit]:
        # Just return top_n in original order with updated ranks
        for i, hit in enumerate(candidates[:top_n]):
            hit.rank = i + 1
            hit.search_type = "reranked"
        return candidates[:top_n]


# =============================================================================
# Fake Chunk Store
# =============================================================================


class FakeChunkStore(ChunkStore):
    """In-memory chunk store for testing."""

    def __init__(self):
        self._chunks: dict[UUID, Chunk] = {}
        self._doc_chunks: dict[UUID, list[UUID]] = {}

    async def upsert_chunks(self, doc_id: UUID, version: int, chunks: list[Chunk]) -> None:
        for chunk in chunks:
            chunk.doc_version = version
            self._chunks[chunk.id] = chunk
        self._doc_chunks[doc_id] = [c.id for c in chunks]

    async def dense_search(
        self,
        qvec: list[float],
        k: int,
        ctx: AccessContext,
        filters: dict | None = None,
    ) -> list[ChunkHit]:
        # Simple similarity: return first k chunks that pass ACL and tenant isolation
        results = []
        for chunk in self._chunks.values():
            if not chunk.is_current or chunk.deleted_at:
                continue
            if chunk.tenant_id != ctx.tenant_id:
                continue
            if not self._passes_acl(chunk, ctx):
                continue
            if filters and not self._matches_filters(chunk, filters):
                continue
            # Cosine similarity approximation
            score = 0.9 - (len(results) * 0.05)  # Decreasing scores
            results.append(ChunkHit(chunk=chunk, score=max(score, 0.1), rank=len(results) + 1, search_type="dense"))
            if len(results) >= k:
                break
        return results

    async def keyword_search(
        self,
        query: str,
        k: int,
        ctx: AccessContext,
        filters: dict | None = None,
    ) -> list[ChunkHit]:
        # Simple keyword match simulation
        results = []
        query_terms = set(query.lower().split())
        for chunk in self._chunks.values():
            if not chunk.is_current or chunk.deleted_at:
                continue
            if chunk.tenant_id != ctx.tenant_id:
                continue
            if not self._passes_acl(chunk, ctx):
                continue
            if filters and not self._matches_filters(chunk, filters):
                continue
            # Score based on term overlap
            chunk_terms = set(chunk.text.lower().split())
            overlap = len(query_terms & chunk_terms)
            if overlap > 0:
                score = min(0.8 + (overlap * 0.05), 1.0)
                results.append(ChunkHit(chunk=chunk, score=score, rank=len(results) + 1, search_type="keyword"))
            if len(results) >= k:
                break
        # Sort by score descending
        results.sort(key=lambda x: x.score, reverse=True)
        for i, r in enumerate(results):
            r.rank = i + 1
        return results

    async def tombstone_document(self, doc_id: UUID) -> None:
        chunk_ids = self._doc_chunks.get(doc_id, [])
        for chunk_id in chunk_ids:
            chunk = self._chunks.get(chunk_id)
            if chunk:
                chunk.is_current = False
                chunk.deleted_at = datetime.now(timezone.utc)

    async def get_parents(self, chunk_ids: list[UUID], ctx: AccessContext) -> list[Chunk]:
        parents = []
        for chunk_id in chunk_ids:
            chunk = self._chunks.get(chunk_id)
            if chunk and chunk.parent_id:
                parent = self._chunks.get(chunk.parent_id)
                if (
                    parent
                    and parent.tenant_id == ctx.tenant_id
                    and self._passes_acl(parent, ctx)
                ):
                    parents.append(parent)
        return parents

    async def get_chunk_by_id(self, chunk_id: UUID, ctx: AccessContext) -> Chunk | None:
        chunk = self._chunks.get(chunk_id)
        if chunk and chunk.tenant_id == ctx.tenant_id and self._passes_acl(chunk, ctx):
            return chunk
        return None

    async def get_chunks_by_document(self, doc_id: UUID, ctx: AccessContext) -> list[Chunk]:
        chunk_ids = self._doc_chunks.get(doc_id, [])
        results = []
        for chunk_id in chunk_ids:
            chunk = self._chunks.get(chunk_id)
            if chunk and chunk.tenant_id == ctx.tenant_id and chunk.is_current and self._passes_acl(chunk, ctx):
                results.append(chunk)
        return results

    async def count_chunks(self, ctx: AccessContext, filters: dict | None = None) -> int:
        count = 0
        for chunk in self._chunks.values():
            if chunk.tenant_id != ctx.tenant_id:
                continue
            if chunk.is_current and not chunk.deleted_at and self._passes_acl(chunk, ctx):
                if not filters or self._matches_filters(chunk, filters):
                    count += 1
        return count

    def _passes_acl(self, chunk: Chunk, ctx: AccessContext) -> bool:
        if not chunk.acl_principals:
            return True
        return ctx.can_access(chunk.acl_principals)

    def _matches_filters(self, chunk: Chunk, filters: dict) -> bool:
        for key, value in filters.items():
            if key == "tenant_id" and chunk.tenant_id != value:
                return False
            if key == "chunk_type" and chunk.chunk_type != value:
                return False
            if key == "metadata":
                for mk, mv in value.items():
                    if chunk.metadata.get(mk) != mv:
                        return False
        return True


# =============================================================================
# Fake Document Parser
# =============================================================================


class FakeDocumentParser(DocumentParser):
    """Fake parser that treats input as plain text."""

    def __init__(self, supported_mimes: list[str] | None = None):
        self._supported_mimes = supported_mimes or ["text/plain", "text/markdown", "application/json"]

    @property
    def supported_mimes(self) -> list[str]:
        return self._supported_mimes

    def supports(self, mime: str, meta: dict) -> bool:
        return mime in self._supported_mimes

    async def parse(self, blob: bytes, meta: dict) -> ParsedDocument:
        text = blob.decode("utf-8", errors="replace")
        blocks = [ParsedBlock(type="paragraph", text=text, confidence=1.0)]
        return ParsedDocument(blocks=blocks, metadata=meta, parser_used="fake", parse_confidence=1.0)


# =============================================================================
# Fake Document Store
# =============================================================================


class FakeDocumentStore(DocumentStore):
    """In-memory document store for testing."""

    def __init__(self):
        self._docs: dict[UUID, Document] = {}
        self._hash_index: dict[str, UUID] = {}  # tenant_id:content_hash -> doc_id

    async def create_document(self, doc: Document) -> Document:
        self._docs[doc.id] = doc
        key = f"{doc.tenant_id}:{doc.content_hash}"
        self._hash_index[key] = doc.id
        return doc

    async def get_document(self, doc_id: UUID, ctx: AccessContext) -> Document | None:
        doc = self._docs.get(doc_id)
        if doc and doc.tenant_id == ctx.tenant_id:
            if not doc.acl_principals or ctx.can_access(doc.acl_principals):
                return doc
        return None

    async def update_document(self, doc: Document) -> Document:
        doc.updated_at = datetime.now(timezone.utc)
        self._docs[doc.id] = doc
        return doc

    async def list_documents(
        self,
        ctx: AccessContext,
        limit: int = 100,
        offset: int = 0,
        status: DocumentStatus | None = None,
    ) -> list[Document]:
        results = []
        for doc in self._docs.values():
            if doc.tenant_id != ctx.tenant_id:
                continue
            if status and doc.status != status:
                continue
            if not doc.acl_principals or ctx.can_access(doc.acl_principals):
                results.append(doc)
        return results[offset : offset + limit]

    async def delete_document(self, doc_id: UUID, ctx: AccessContext) -> bool:
        doc = self._docs.get(doc_id)
        if doc and doc.tenant_id == ctx.tenant_id:
            doc.is_current = False
            doc.deleted_at = datetime.now(timezone.utc)
            return True
        return False

    async def get_document_by_hash(self, tenant_id: str, content_hash: str) -> Document | None:
        key = f"{tenant_id}:{content_hash}"
        doc_id = self._hash_index.get(key)
        if doc_id:
            return self._docs.get(doc_id)
        return None


# =============================================================================
# Fake Ingest Job Store
# =============================================================================


class FakeIngestJobStore(IngestJobStore):
    """In-memory ingest job store for testing."""

    def __init__(self):
        self._jobs: dict[UUID, IngestJob] = {}

    async def create_job(self, job: IngestJob) -> IngestJob:
        self._jobs[job.id] = job
        return job

    async def get_job(self, job_id: UUID) -> IngestJob | None:
        return self._jobs.get(job_id)

    async def update_job(self, job: IngestJob) -> IngestJob:
        self._jobs[job.id] = job
        return job

    async def list_pending_jobs(self, limit: int = 100) -> list[IngestJob]:
        pending = [j for j in self._jobs.values() if j.status == IngestJobStatus.PENDING]
        return pending[:limit]

    async def claim_job(self, job_id: UUID, worker_id: str) -> IngestJob | None:
        job = self._jobs.get(job_id)
        if job and job.status == IngestJobStatus.PENDING:
            job.status = IngestJobStatus.RUNNING
            job.started_at = datetime.now(timezone.utc)
            job.metadata = {"worker_id": worker_id}
            return job
        return None


# =============================================================================
# Fake Index Meta Store
# =============================================================================


class FakeIndexMetaStore(IndexMetaStore):
    """In-memory index meta store for testing."""

    def __init__(self):
        self._meta: dict[str, IndexMeta] = {}

    async def upsert_index_meta(self, meta: IndexMeta) -> IndexMeta:
        self._meta[meta.tenant_id] = meta
        return meta

    async def get_index_meta(self, tenant_id: str) -> IndexMeta | None:
        return self._meta.get(tenant_id)

    async def delete_index_meta(self, tenant_id: str) -> bool:
        if tenant_id in self._meta:
            del self._meta[tenant_id]
            return True
        return False


# =============================================================================
# Fake Tenant Store
# =============================================================================


class FakeTenantStore(TenantStore):
    """In-memory tenant store for testing."""

    def __init__(self):
        self._tenants: dict[str, Tenant] = {}
        self._quota_usage: dict[str, dict[str, int]] = {}

    async def create_tenant(self, tenant: Tenant) -> Tenant:
        self._tenants[tenant.id] = tenant
        self._quota_usage[tenant.id] = {
            "documents": 0,
            "storage_gb": 0,
            "chunks": 0,
            "api_calls_per_minute": 0,
            "api_calls_per_day": 0,
        }
        return tenant

    async def get_tenant(self, tenant_id: str) -> Tenant | None:
        return self._tenants.get(tenant_id)

    async def update_tenant(self, tenant: Tenant) -> Tenant:
        tenant.updated_at = datetime.now(timezone.utc)
        self._tenants[tenant.id] = tenant
        return tenant

    async def delete_tenant(self, tenant_id: str, hard: bool = False) -> bool:
        tenant = self._tenants.get(tenant_id)
        if not tenant:
            return False
        if hard:
            del self._tenants[tenant_id]
            del self._quota_usage[tenant_id]
        else:
            tenant.status = TenantStatus.DELETED
            tenant.deleted_at = datetime.now(timezone.utc)
        return True

    async def list_tenants(self, limit: int = 100, offset: int = 0) -> list[Tenant]:
        return list(self._tenants.values())[offset : offset + limit]

    async def check_quota(self, tenant_id: str, quota_type: str, amount: int = 1) -> TenantQuota:
        tenant = self._tenants.get(tenant_id)
        if not tenant:
            raise ValueError(f"Tenant not found: {tenant_id}")

        usage = self._quota_usage.get(tenant_id, {})
        quota_limits = {
            "documents": tenant.quotas.max_documents,
            "storage_gb": tenant.quotas.max_storage_gb,
            "chunks": tenant.quotas.max_chunks,
            "api_calls_per_minute": tenant.quotas.max_api_calls_per_minute,
            "api_calls_per_day": tenant.quotas.max_api_calls_per_day,
        }

        limit = quota_limits.get(quota_type, -1)
        current = usage.get(quota_type, 0)

        if limit >= 0 and current + amount > limit:
            from atlasrag.core.errors import QuotaExceededError

            raise QuotaExceededError(
                f"Quota exceeded for {quota_type}",
                quota_type=quota_type,
                limit=limit,
                current=current + amount,
            )

        usage[quota_type] = current + amount
        return TenantQuota(
            max_documents=tenant.quotas.max_documents,
            max_storage_gb=tenant.quotas.max_storage_gb,
            max_chunks=tenant.quotas.max_chunks,
            max_api_calls_per_minute=tenant.quotas.max_api_calls_per_minute,
            max_api_calls_per_day=tenant.quotas.max_api_calls_per_day,
        )

    async def release_quota(self, tenant_id: str, quota_type: str, amount: int = 1) -> None:
        usage = self._quota_usage.get(tenant_id, {})
        current = usage.get(quota_type, 0)
        usage[quota_type] = max(0, current - amount)

    async def get_quota_usage(self, tenant_id: str) -> dict[str, int]:
        return self._quota_usage.get(tenant_id, {})


# =============================================================================
# Fake Cost Ledger
# =============================================================================


class FakeCostLedger(CostLedger):
    """In-memory cost ledger for testing."""

    def __init__(self):
        self._entries: list[CostLedgerEntry] = []

    async def record(self, entry: CostLedgerEntry) -> None:
        self._entries.append(entry)

    async def get_tenant_costs(
        self,
        tenant_id: str,
        start: datetime,
        end: datetime,
    ) -> list[CostLedgerEntry]:
        return [
            e
            for e in self._entries
            if e.tenant_id == tenant_id and start <= e.timestamp <= end
        ]

    async def get_user_costs(
        self,
        tenant_id: str,
        user_id: str,
        start: datetime,
        end: datetime,
    ) -> list[CostLedgerEntry]:
        return [
            e
            for e in self._entries
            if e.tenant_id == tenant_id and e.user_id == user_id and start <= e.timestamp <= end
        ]


# =============================================================================
# Fake Audit Log
# =============================================================================


class FakeAuditLog(AuditLog):
    """In-memory audit log for testing."""

    def __init__(self):
        self._entries: list[AuditLogEntry] = []

    async def log(self, entry: AuditLogEntry) -> None:
        self._entries.append(entry)

    async def query(
        self,
        tenant_id: str | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
        severity: str | None = None,
        limit: int = 100,
    ) -> list[AuditLogEntry]:
        results = self._entries
        if tenant_id:
            results = [e for e in results if e.tenant_id == tenant_id]
        if start:
            results = [e for e in results if e.timestamp >= start]
        if end:
            results = [e for e in results if e.timestamp <= end]
        if severity:
            results = [e for e in results if e.severity == severity]
        return results[:limit]


# =============================================================================
# Fake Queue
# =============================================================================


class FakeQueue(Queue):
    """In-memory queue for testing."""

    def __init__(self):
        self._queues: dict[str, list[QueueMessage]] = {}

    async def send(self, queue_name: str, message: dict[str, Any], delay_seconds: int = 0) -> str:
        if queue_name not in self._queues:
            self._queues[queue_name] = []
        msg = QueueMessage(
            id=str(uuid4()),
            body=message,
            receipt_handle=str(uuid4()),
        )
        self._queues[queue_name].append(msg)
        return msg.id

    async def receive(self, queue_name: str, max_messages: int = 10, wait_seconds: int = 20) -> list[QueueMessage]:
        queue = self._queues.get(queue_name, [])
        msgs = queue[:max_messages]
        # Remove received messages
        self._queues[queue_name] = queue[max_messages:]
        return msgs

    async def delete(self, queue_name: str, receipt_handle: str) -> None:
        queue = self._queues.get(queue_name, [])
        self._queues[queue_name] = [m for m in queue if m.receipt_handle != receipt_handle]

    async def change_visibility(self, queue_name: str, receipt_handle: str, timeout_seconds: int) -> None:
        # No-op for fake
        pass


# =============================================================================
# Fake Object Store
# =============================================================================


class FakeObjectStore(ObjectStore):
    """In-memory object store for testing."""

    def __init__(self):
        self._objects: dict[str, bytes] = {}

    async def put(self, bucket: str, key: str, data: bytes, content_type: str | None = None) -> str:
        full_key = f"{bucket}/{key}"
        self._objects[full_key] = data
        return hashlib.md5(data).hexdigest()

    async def get(self, bucket: str, key: str) -> bytes:
        full_key = f"{bucket}/{key}"
        if full_key not in self._objects:
            raise KeyError(f"Object not found: {full_key}")
        return self._objects[full_key]

    async def delete(self, bucket: str, key: str) -> None:
        full_key = f"{bucket}/{key}"
        if full_key in self._objects:
            del self._objects[full_key]

    async def exists(self, bucket: str, key: str) -> bool:
        full_key = f"{bucket}/{key}"
        return full_key in self._objects

    async def presign_get(self, bucket: str, key: str, expires_in: int = 3600) -> str:
        return f"https://fake-storage.local/{bucket}/{key}?presign=get&expires={expires_in}"

    async def presign_put(self, bucket: str, key: str, expires_in: int = 3600) -> str:
        return f"https://fake-storage.local/{bucket}/{key}?presign=put&expires={expires_in}"


# =============================================================================
# Fake Cache
# =============================================================================


class FakeCache(Cache):
    """In-memory cache for testing."""

    def __init__(self):
        self._cache: dict[str, tuple[bytes, float | None]] = {}  # key -> (value, expiry)

    async def get(self, key: str) -> bytes | None:
        entry = self._cache.get(key)
        if not entry:
            return None
        value, expiry = entry
        if expiry and time.time() > expiry:
            del self._cache[key]
            return None
        return value

    async def set(self, key: str, value: bytes, ttl_seconds: int | None = None) -> None:
        expiry = time.time() + ttl_seconds if ttl_seconds else None
        self._cache[key] = (value, expiry)

    async def delete(self, key: str) -> None:
        self._cache.pop(key, None)

    async def exists(self, key: str) -> bool:
        value = await self.get(key)
        return value is not None

    async def clear_namespace(self, namespace: str) -> None:
        keys_to_delete = [k for k in self._cache if k.startswith(namespace)]
        for k in keys_to_delete:
            del self._cache[k]


# =============================================================================
# Fake SQL Executor
# =============================================================================


class FakeSqlExecutor(SqlExecutor):
    """Fake SQL executor that only allows SELECT queries."""

    def __init__(self):
        self._tables: dict[str, list[dict]] = {}

    async def validate(self, sql: str) -> None:
        sql_upper = sql.strip().upper()
        if not sql_upper.startswith("SELECT"):
            from atlasrag.core.errors import SQLValidationError
            raise SQLValidationError("Only SELECT queries are allowed", sql=sql)
        # Check for dangerous keywords
        forbidden = ["INSERT", "UPDATE", "DELETE", "DROP", "CREATE", "ALTER", "TRUNCATE", "EXEC", "EXECUTE"]
        for word in forbidden:
            if word in sql_upper:
                from atlasrag.core.errors import SQLValidationError
                raise SQLValidationError(f"Forbidden keyword: {word}", sql=sql)

    async def run(self, sql: str, params: dict, ctx: AccessContext) -> SqlResult:
        await self.validate(sql)
        # Return empty result for fake
        return SqlResult(rows=[], row_count=0, columns=[], execution_time_ms=1)


# =============================================================================
# Fake Tracer
# =============================================================================


class FakeTracer(Tracer):
    """Fake tracer for testing."""

    def span(self, name: str, **attrs: Any):
        class FakeSpan:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def set_attribute(self, key: str, value: Any):
                pass

        return FakeSpan()

    def inject_context(self, carrier: dict[str, str]) -> None:
        carrier["trace-id"] = "fake-trace-id"
        carrier["span-id"] = "fake-span-id"

    def extract_context(self, carrier: dict[str, str]) -> None:
        pass


# =============================================================================
# Fake Rails
# =============================================================================


class FakeRail(Rail):
    """Fake rail that always allows."""

    def __init__(self, name: str = "fake", stage: str = "input"):
        self._name = name
        self._stage = stage

    @property
    def name(self) -> str:
        return self._name

    @property
    def stage(self) -> Literal["input", "retrieval", "tool", "output"]:
        return self._stage

    async def check(self, ctx: RailContext) -> RailResult:
        return RailResult(action="allow", reason="fake rail allows all")


# =============================================================================
# Factory Function
# =============================================================================


def create_fake_container() -> ServiceContainer:
    """Create a ServiceContainer with all fake adapters."""
    container = ServiceContainer()

    # LLM clients
    container.llm_generator = FakeLLMClient("fake", "fake-generator")
    container.llm_router = FakeLLMClient("fake", "fake-router")
    container.llm_judge = FakeLLMClient("fake", "fake-judge")
    container.llm_guard = FakeLLMClient("fake", "fake-guard")
    container.llm_vision = FakeLLMClient("fake", "fake-vision")

    # Embedder and reranker
    container.embedder = FakeEmbedder()
    container.reranker = FakeReranker()

    # Stores
    container.chunk_store = FakeChunkStore()
    container.document_store = FakeDocumentStore()
    container.ingest_job_store = FakeIngestJobStore()
    container.index_meta_store = FakeIndexMetaStore()
    container.tenant_store = FakeTenantStore()

    # Parsers
    container.document_parsers = [FakeDocumentParser()]

    # Rails
    container.rails = [
        FakeRail("input_size", "input"),
        FakeRail("pii_detection", "input"),
        FakeRail("relevance", "retrieval"),
        FakeRail("tool_approval", "tool"),
        FakeRail("citation_verification", "output"),
    ]

    # SQL
    container.sql_executor = FakeSqlExecutor()

    # Tracer
    container.tracer = FakeTracer()

    # Observability
    container.cost_ledger = FakeCostLedger()
    container.audit_log = FakeAuditLog()

    # Infrastructure
    container.queue = FakeQueue()
    container.object_store = FakeObjectStore()
    container.cache = FakeCache()

    return container