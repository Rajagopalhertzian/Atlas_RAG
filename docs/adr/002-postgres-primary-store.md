# ADR 002: PostgreSQL as Primary Store with pgvector

## Status
Accepted

## Context
AtlasRAG needs a single store that supports: document metadata, document chunks with vector embeddings, full-text search, tenant isolation (RLS), ingestion job state, index metadata, and audit/cost logs. Using separate systems for each concern increases operational complexity and makes cross-tenant consistency harder to guarantee.

## Decision
Use PostgreSQL 16 with pgvector as the primary data store. Key design choices:

- **Extension**: `pgvector` for vector similarity search, `pg_trgm` + `btree_gin` for full-text search.
- **Schema**: All tenant-scoped tables (`documents`, `chunks`, `ingest_jobs`, `index_meta`, `tenants`) include `tenant_id` column.
- **Row-Level Security**: RLS policies on every tenant-scoped table; `set_tenant_context(tenant_id)` function sets `current_tenant_id` via `set_config`; policies filter rows by `tenant_id = current_tenant_id()`.
- **Hybrid retrieval**: Dense (pgvector `<=>` cosine distance) + keyword (PostgreSQL FTS `to_tsvector`/`plainto_tsquery`) combined with Reciprocal Rank Fusion (RRF) in application code.
- **Soft delete**: `deleted_at` column on tenant-scoped tables; tenant deletion is soft by default.
- **Migrations**: Alembic manages schema; migration `001_initial_schema` creates all tables, extensions, RLS policies, and helper functions (`set_tenant_context`, `check_quota`).

## Alternatives Considered
- **pgvector + Elasticsearch**: Rejected — adds operational overhead; pgvector FTS is sufficient for initial scope.
- **Dedicated vector DB (Pinecone/Milvus)**: Rejected — would require a second store for metadata and complicates cross-tenant transactions.
- **SQLite**: Rejected — no native RLS or pgvector support, not production-suitable for multi-tenant SaaS.

## Consequences
- **Positive**: Single operational system; ACID transactions across metadata and vectors; RLS enforces tenant isolation at the database level; hybrid retrieval in one query plan.
- **Negative**: pgvector operational expertise needed; vector indexing performance tuning required at scale.

## Related
- ADR 001: Ports and Adapters
- migrations/versions/001_initial_schema.py
