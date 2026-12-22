# ADR 001: Ports and Adapters Architecture

## Status
Accepted

## Context
AtlasRAG depends on multiple external services: LLM providers, embedding models, rerankers, vector/keyword search, document parsers, SQL execution, tracing, queues, object storage, caching, and audit logging. Business logic must not import vendor SDKs directly to keep the core testable, swappable, and free of vendor lock-in.

## Decision
Use a Ports and Adapters (hexagonal) architecture. Every external dependency sits behind a Python interface (protocol/ABC) in `src/atlasrag/core/interfaces.py`. Business logic depends only on these interfaces. Concrete implementations live in `src/atlasrag/adapters/` and are wired together via `ServiceContainer` dependency injection.

Interfaces defined:
- `LLMClient` — text generation and streaming
- `Embedder` — text embedding (query/document kinds)
- `Reranker` — cross-encoder reranking
- `ChunkStore` — vector + keyword search with ACL filtering
- `DocumentParser` — document parsing by MIME type
- `Rail` — guardrail checks (input/retrieval/tool/output)
- `SqlExecutor` — validated read-only SQL execution
- `Tracer` — distributed tracing
- `DocumentStore` — document metadata CRUD
- `IngestJobStore` — ingestion job tracking
- `IndexMetaStore` — per-tenant index metadata
- `TenantStore` — tenant management and quota checks
- `CostLedger` — per-request cost tracking
- `AuditLog` — security-relevant event logging
- `Queue` — message queue (SQS-compatible)
- `ObjectStore` — object storage (S3-compatible)
- `Cache` — key-value cache with tenant-namespaced keys

Fake/deterministic adapters in `src/atlasrag/adapters/fake.py` implement every interface for local development and testing without external services.

## Consequences
- **Positive**: Core logic is fully unit-testable with fakes; vendors can be swapped without touching business logic; no SDK imports in core.
- **Negative**: Additional abstraction layer; interface changes require updating both ports and adapters.

## Related
- ADR 002: Postgres as Primary Store
- ADR 003: Bounded Agentic Design
