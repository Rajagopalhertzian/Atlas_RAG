# Multi-Tenancy Implementation Plan for AtlasRAG

## Overview

This plan details the implementation of comprehensive multi-tenancy handling across the AtlasRAG platform, covering:
1. **Upload/Ingestion Phase** - Tenant validation, isolation, and quota enforcement during document upload
2. **Storage Phase** - Tenant-scoped data storage with Row-Level Security (RLS)
3. **Retrieval Phase** - Tenant-aware search with zero cross-tenant leakage
4. **API/Access Control** - Tenant context propagation and authorization

---

## Architecture Principles

1. **Tenant Isolation at Every Layer** - No shared data between tenants at rest or in transit
2. **Explicit Tenant Context** - Every request carries `tenant_id` from authenticated JWT
3. **Database-Enforced Isolation** - Row-Level Security (RLS) policies in PostgreSQL
4. **Quota Management** - Per-tenant limits on documents, storage, API calls
5. **Audit Trail** - All cross-tenant access attempts logged

---

## Phase 1: Foundation & Configuration (M0.MT.1 - M0.MT.2)

### 1.1 Extended Configuration System

**Files to Create/Modify:**
- `config/base.yaml` - Add multi-tenant section
- `config/tenants.yaml` - Tenant-specific overrides (optional)
- `src/atlasrag/core/config.py` - Extend Config model
- `src/atlasrag/core/models.py` - Add Tenant model

**Configuration Structure:**
```yaml
# config/base.yaml additions
multi_tenancy:
  enabled: true
  default_tenant: "default"
  isolation_mode: "strict"  # strict | shared_schema | shared_db
  quotas:
    default:
      max_documents: 10000
      max_storage_gb: 10
      max_chunks: 100000
      max_api_calls_per_minute: 60
      max_api_calls_per_day: 100000
    tiers:
      free:
        max_documents: 100
        max_storage_gb: 1
        max_chunks: 5000
        max_api_calls_per_minute: 10
        max_api_calls_per_day: 1000
      pro:
        max_documents: 100000
        max_storage_gb: 100
        max_chunks: 1000000
        max_api_calls_per_minute: 300
        max_api_calls_per_day: 500000
      enterprise:
        max_documents: -1  # unlimited
        max_storage_gb: -1
        max_chunks: -1
        max_api_calls_per_minute: 1000
        max_api_calls_per_day: -1
```

### 1.2 Tenant Model & Registry

**Files:**
- `src/atlasrag/core/models.py` - Add `Tenant`, `TenantQuota`, `TenantSettings` models
- `src/atlasrag/core/tenant_registry.py` - Tenant lookup and validation service

**Tenant Model:**
```python
class Tenant(BaseModel):
    id: str
    name: str
    display_name: str
    tier: Literal["free", "pro", "enterprise"] = "free"
    status: Literal["active", "suspended", "deleted"] = "active"
    settings: TenantSettings = Field(default_factory=TenantSettings)
    quotas: TenantQuota = Field(default_factory=TenantQuota)
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None

class TenantSettings(BaseModel):
    allowed_parsers: list[str] = ["markdown", "html", "docx", "pptx", "pdf"]
    allowed_llm_providers: list[str] = ["groq", "openai", "anthropic"]
    pii_detection_enabled: bool = True
    injection_detection_enabled: bool = True
    rerank_enabled: bool = True
    sql_enabled: bool = False
    custom_prompts: dict[str, str] = {}
```

### 1.3 Tenant-Aware Upload API

**Files:**
- `src/atlasrag/api/routes_docs.py` - Extend document upload endpoint
- `src/atlasrag/api/deps.py` - Add tenant dependency
- `src/atlasrag/api/auth.py` - Extract tenant from JWT claims

**API Changes:**
```python
# POST /v1/documents - now requires tenant context
@router.post("/documents", response_model=DocumentResponse)
async def upload_document(
    file: UploadFile = File(...),
    acl_principals: list[str] = Form([]),
    metadata: Optional[str] = Form(None),
    tenant: Tenant = Depends(get_current_tenant),  # NEW
    current_user: User = Depends(get_current_user),
):
    # Validate tenant quota before processing
    await validate_tenant_quota(tenant, file.size)
    # Validate ACL principals belong to tenant
    await validate_acl_principals(acl_principals, tenant.id)
    # Process with tenant context
    ...
```

---

## Phase 2: Ingestion Pipeline Multi-Tenancy (M0.MT.3)

### 2.1 Tenant Context Propagation

**Files to Modify:**
- `src/atlasrag/ingestion/pipeline.py` - Add tenant_id to all stages
- `src/atlasrag/ingestion/detect.py` - Pass tenant context
- `src/atlasrag/ingestion/chunk.py` - Tag chunks with tenant_id
- `src/atlasrag/ingestion/enrich.py` - Enrich with tenant metadata
- `src/atlasrag/ingestion/embed_index.py` - Tenant-scoped embedding/indexing
- `src/atlasrag/ingestion/versioning.py` - Tenant-scoped versioning

**Ingestion Context:**
```python
class IngestionContext(BaseModel):
    tenant_id: str
    document_id: uuid.UUID
    version: int
    user_id: str
    trace_id: str
    acl_principals: list[str]
    metadata: dict
```

### 2.2 Parser Selection per Tenant

**Files:**
- `src/atlasrag/ingestion/router.py` - Filter parsers by tenant settings
- `src/atlasrag/adapters/parse/*` - All parsers accept tenant context

### 2.3 Quota Enforcement During Ingestion

**Files:**
- `src/atlasrag/ingestion/quota.py` - NEW: Quota checking service
- `src/atlasrag/ingestion/pipeline.py` - Integrate quota checks

**Quota Checks:**
```python
async def check_ingestion_quota(ctx: IngestionContext, estimated_chunks: int, estimated_storage_mb: float) -> QuotaCheckResult:
    tenant = await tenant_registry.get(ctx.tenant_id)
    
    # Check document count
    current_docs = await chunk_store.count_documents(ctx.tenant_id)
    if current_docs >= tenant.quotas.max_documents:
        return QuotaCheckResult(allowed=False, reason="Document limit reached")
    
    # Check storage
    current_storage = await chunk_store.get_storage_usage(ctx.tenant_id)
    if current_storage + estimated_storage_mb > tenant.quotas.max_storage_gb * 1024:
        return QuotaCheckResult(allowed=False, reason="Storage limit reached")
    
    # Check chunks
    current_chunks = await chunk_store.count_chunks(ctx.tenant_id)
    if current_chunks + estimated_chunks > tenant.quotas.max_chunks:
        return QuotaCheckResult(allowed=False, reason="Chunk limit reached")
    
    return QuotaCheckResult(allowed=True)
```

---

## Phase 3: Storage Layer Multi-Tenancy (M0.MT.4 - M0.MT.5)

### 3.1 Database Schema with RLS

**Files:**
- `migrations/versions/xxx_add_rls_policies.py` - NEW migration
- `src/atlasrag/sql/schema_index.py` - Update for tenant-aware schema

**RLS Policies:**
```sql
-- Enable RLS on all tenant-scoped tables
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE ingest_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE index_meta ENABLE ROW LEVEL SECURITY;

-- Create policy function
CREATE OR REPLACE FUNCTION current_tenant_id() RETURNS text AS $$
    SELECT current_setting('app.current_tenant_id', true);
$$ LANGUAGE sql STABLE;

-- Documents policy
CREATE POLICY tenant_isolation_documents ON documents
    USING (tenant_id = current_tenant_id())
    WITH CHECK (tenant_id = current_tenant_id());

-- Chunks policy  
CREATE POLICY tenant_isolation_chunks ON chunks
    USING (tenant_id = current_tenant_id())
    WITH CHECK (tenant_id = current_tenant_id());

-- Ingest jobs policy
CREATE POLICY tenant_isolation_ingest_jobs ON ingest_jobs
    USING (tenant_id = current_tenant_id())
    WITH CHECK (tenant_id = current_tenant_id());

-- Index meta policy (shared across tenants but tenant-scoped reads)
CREATE POLICY tenant_isolation_index_meta ON index_meta
    USING (tenant_id = current_tenant_id() OR tenant_id IS NULL)
    WITH CHECK (tenant_id = current_tenant_id());
```

### 3.2 Tenant-Aware Chunk Store Adapter

**Files:**
- `src/atlasrag/adapters/store/pg_chunk_store.py` - Extend with tenant context

**Key Changes:**
```python
class PgChunkStore(ChunkStore):
    async def dense_search(
        self, 
        qvec: list[float], 
        k: int, 
        ctx: AccessContext, 
        filters: dict | None = None
    ) -> list[ChunkHit]:
        # RLS automatically filters by tenant_id from AccessContext
        # Additional ACL filtering on top of RLS
        acl_predicate = build_acl_predicate(ctx.principals)
        sql = f"""
            SELECT *, 1 - (embedding <=> $1) as similarity
            FROM chunks
            WHERE {acl_predicate}
            AND tenant_id = $2  -- Explicit for clarity, RLS also enforces
            ORDER BY embedding <=> $1
            LIMIT $3
        """
        ...
    
    async def keyword_search(
        self, 
        query: str, 
        k: int, 
        ctx: AccessContext, 
        filters: dict | None = None
    ) -> list[ChunkHit]:
        # RLS + ACL + full-text search
        acl_predicate = build_acl_predicate(ctx.principals)
        sql = f"""
            SELECT *, ts_rank_cd(tsv, websearch_to_tsquery('english', $1)) as rank
            FROM chunks
            WHERE {acl_predicate}
            AND tenant_id = $2
            AND tsv @@ websearch_to_tsquery('english', $1)
            ORDER BY rank DESC
            LIMIT $3
        """
        ...
    
    async def upsert_chunks(
        self, 
        doc_id: str, 
        version: int, 
        chunks: Sequence[Chunk],
        tenant_id: str  # NEW: explicit tenant_id
    ) -> None:
        # Set tenant_id on all chunks before insert
        for chunk in chunks:
            chunk.tenant_id = tenant_id
            chunk.acl_principals = chunk.acl_principals or []  # From document
        ...
```

### 3.3 Tenant-Scoped Index Metadata

**Files:**
- `migrations/versions/xxx_tenant_index_meta.py` - Add tenant_id to index_meta
- `src/atlasrag/ingestion/embed_index.py` - Write per-tenant index_meta

**Schema Change:**
```sql
ALTER TABLE index_meta ADD COLUMN tenant_id text NOT NULL DEFAULT 'default';
CREATE UNIQUE INDEX ON index_meta (tenant_id, id);
-- Each tenant can have different embedding models/dimensions
```

---

## Phase 4: Retrieval & Query Multi-Tenancy (M0.MT.5)

### 4.1 AccessContext with Tenant

**Files:**
- `src/atlasrag/core/models.py` - AccessContext already has tenant_id
- `src/atlasrag/api/auth.py` - Build AccessContext from JWT

**AccessContext (already in spec):**
```python
class AccessContext(BaseModel):
    user_id: str
    tenant_id: str  # Already present!
    principals: frozenset[str]  # e.g. {"user:alice", "group:all-staff", "public"}
    roles: frozenset[str]
```

### 4.2 Tenant-Aware Query Pipeline

**Files:**
- `src/atlasrag/retrieval/hybrid.py` - Pass tenant_id to search
- `src/atlasrag/retrieval/rewrite.py` - Tenant-scoped query rewrite
- `src/atlasrag/retrieval/acl.py` - ACL filter includes tenant check
- `src/atlasrag/retrieval/fusion.py` - No changes needed (works on ChunkHit)
- `src/atlasrag/retrieval/rerank.py` - No changes needed
- `src/atlasrag/retrieval/assemble.py` - No changes needed

### 4.3 Cross-Tenant Leakage Prevention

**Files:**
- `tests/adversarial/test_cross_tenant_leakage.py` - NEW adversarial tests

**Test Cases:**
```python
async def test_dense_search_no_cross_tenant_leakage():
    # Tenant A uploads secret document
    # Tenant B searches for secret content
    # Assert: Tenant B gets ZERO results from Tenant A's document

async def test_keyword_search_no_cross_tenant_leakage():
    # Same test for keyword path

async def test_fused_search_no_cross_tenant_leakage():
    # Same test for RRF fused results

async def test_rerank_no_cross_tenant_leakage():
    # Even after rerank, no cross-tenant chunks

async def test_acl_recheck_blocks_cross_tenant():
    # Post-rerank ACL re-check catches any leakage
```

---

## Phase 5: Tenant Management API (M0.MT.6)

### 5.1 Tenant CRUD Endpoints

**Files:**
- `src/atlasrag/api/routes_admin.py` - NEW: Admin routes for tenant management
- `src/atlasrag/api/routes_tenants.py` - NEW: Tenant-specific routes

**Endpoints:**
```python
# Admin only
POST   /v1/admin/tenants           # Create tenant
GET    /v1/admin/tenants           # List all tenants
GET    /v1/admin/tenants/{id}      # Get tenant details
PATCH  /v1/admin/tenants/{id}      # Update tenant (tier, status, quotas)
DELETE /v1/admin/tenants/{id}      # Soft delete tenant

# Tenant self-service (authenticated user in tenant)
GET    /v1/tenant                  # Get current tenant info
GET    /v1/tenant/usage            # Get current quota usage
GET    /v1/tenant/settings         # Get tenant settings
PATCH  /v1/tenant/settings         # Update settings (limited)
```

### 5.2 Tenant Deletion & Data Cleanup

**Files:**
- `src/atlasrag/ingestion/versioning.py` - Add tenant deletion handling
- `src/atlasrag/core/tenant_lifecycle.py` - NEW: Tenant lifecycle service

**Cleanup Process:**
```python
async def delete_tenant(tenant_id: str, hard_delete: bool = False):
    if hard_delete:
        # Delete all data (GDPR compliance)
        await chunk_store.delete_tenant_data(tenant_id)
        await document_store.delete_tenant_documents(tenant_id)
        await ingest_job_store.delete_tenant_jobs(tenant_id)
        await tenant_registry.delete(tenant_id)
    else:
        # Soft delete - mark deleted, stop new ingestion
        await tenant_registry.update_status(tenant_id, "deleted")
        # Schedule hard delete after retention period
        await schedule_hard_delete(tenant_id, days=30)
```

---

## Phase 6: Testing & Validation (M0.MT.7)

### 6.1 Unit Tests

**Files:**
- `tests/unit/test_tenant_registry.py`
- `tests/unit/test_tenant_quota.py`
- `tests/unit/test_tenant_config.py`
- `tests/unit/test_rls_policies.py`

### 6.2 Integration Tests

**Files:**
- `tests/integration/test_multi_tenant_ingestion.py`
- `tests/integration/test_multi_tenant_retrieval.py`
- `tests/integration/test_tenant_quotas.py`

### 6.3 Adversarial Tests (Critical)

**Files:**
- `tests/adversarial/test_cross_tenant_leakage.py` - Comprehensive leakage tests
- `tests/adversarial/test_tenant_escalation.py` - Attempt to access other tenant data

**Test Matrix:**
| Test | Description | Expected |
|------|-------------|----------|
| Dense search isolation | Tenant A docs not in Tenant B dense results | 0 leakage |
| Keyword search isolation | Tenant A docs not in Tenant B keyword results | 0 leakage |
| RRF fusion isolation | Tenant A docs not in Tenant B fused results | 0 leakage |
| Post-rerank isolation | Tenant A docs not in Tenant B reranked results | 0 leakage |
| ACL re-check | Double verification catches any leakage | 0 leakage |
| SQL path isolation | Tenant A biz tables not accessible to Tenant B | 0 leakage |
| Tool path isolation | Tenant A tools not callable by Tenant B | 0 leakage |
| Cache isolation | Semantic cache doesn't leak across tenants | 0 leakage |

---

## Phase 7: Observability & Monitoring

### 7.1 Tenant-Aware Metrics

**Files:**
- `src/atlasrag/observability/metrics.py` - Add tenant labels

**Metrics:**
```python
# Per-tenant metrics
tenant_documents_total{tenant_id="acme"}
tenant_chunks_total{tenant_id="acme"}
tenant_storage_bytes{tenant_id="acme"}
tenant_api_calls_total{tenant_id="acme", endpoint="/v1/chat"}
tenant_quota_usage_ratio{tenant_id="acme", quota="documents"}
tenant_retrieval_latency_seconds{tenant_id="acme"}
tenant_ingestion_latency_seconds{tenant_id="acme"}
tenant_errors_total{tenant_id="acme", error_type="quota_exceeded"}
```

### 7.2 Tenant-Aware Tracing

**Files:**
- `src/atlasrag/observability/tracing.py` - Add tenant_id to all spans

**Span Attributes:**
```python
span.set_attribute("tenant.id", tenant_id)
span.set_attribute("user.id", user_id)
span.set_attribute("request.trace_id", trace_id)
```

---

## Implementation Order & Dependencies

```
Phase 1 (Foundation)
├── 1.1 Config System ← Start here
├── 1.2 Tenant Model & Registry
└── 1.3 Tenant-Aware Upload API

Phase 2 (Ingestion)
├── 2.1 Tenant Context Propagation ← Depends on 1.2
├── 2.2 Parser Selection per Tenant ← Depends on 1.1, 1.2
└── 2.3 Quota Enforcement ← Depends on 1.2, 3.2

Phase 3 (Storage) ← CAN PARALLELIZE with Phase 2
├── 3.1 RLS Policies ← Depends on 1.2 (tenant_id column exists)
├── 3.2 Tenant-Aware Chunk Store ← Depends on 3.1
└── 3.3 Tenant-Scoped Index Meta ← Depends on 3.1

Phase 4 (Retrieval)
├── 4.1 AccessContext ← Already exists
├── 4.2 Tenant-Aware Query Pipeline ← Depends on 3.2
└── 4.3 Cross-Tenant Leakage Tests ← Depends on 4.2

Phase 5 (Tenant Management)
├── 5.1 Tenant CRUD API ← Depends on 1.2, 1.3
└── 5.2 Tenant Deletion ← Depends on 3.2

Phase 6 (Testing)
├── 6.1 Unit Tests ← Can start after each component
├── 6.2 Integration Tests ← After Phases 1-4
└── 6.3 Adversarial Tests ← After Phase 4 (CRITICAL)

Phase 7 (Observability)
├── 7.1 Tenant Metrics ← After Phase 1
└── 7.2 Tenant Tracing ← After Phase 1
```

---

## Risk Mitigation

| Risk | Mitigation |
|------|------------|
| RLS performance overhead | Benchmark with `EXPLAIN ANALYZE`; tune `ef_search` for HNSW; add composite indexes |
| Quota race conditions | Use advisory locks or optimistic locking with version columns |
| Tenant deletion data residue | Implement thorough cleanup verification; audit logs for compliance |
| Cross-tenant leakage in cache | Namespace all cache keys with `tenant_id:` prefix; disable cache for sensitive tenants |
| Migration complexity | Use Alembic with explicit transaction handling; test rollback thoroughly |

---

## Definition of Done for Multi-Tenancy

- [ ] All configuration supports multi-tenancy with sensible defaults
- [ ] Tenant model, registry, and CRUD API implemented
- [ ] Upload API validates tenant, quotas, and ACL principals
- [ ] Ingestion pipeline propagates tenant_id through all stages
- [ ] RLS policies enforced on all tenant-scoped tables
- [ ] Chunk store operations are tenant-scoped (RLS + explicit)
- [ ] Retrieval paths (dense, keyword, fused, reranked) show ZERO cross-tenant leakage
- [ ] Adversarial test suite passes with 0 leakage across all paths
- [ ] Tenant quota enforcement works at ingestion and API level
- [ ] Tenant management API allows admin operations
- [ ] Observability includes tenant_id in all metrics and traces
- [ ] Documentation updated with multi-tenancy architecture
- [ ] `docs/milestones/M0.md` includes multi-tenancy validation results

---

## Notes for Implementation

1. **Start with Phase 1.1** - Configuration is the foundation everything else builds on
2. **RLS is critical** - Database-level enforcement is the strongest isolation guarantee
3. **Test adversarially** - Write the leakage tests FIRST (TDD), then implement to make them pass
4. **Quota enforcement at ingestion** - Prevent overages before they happen
5. **Soft delete by default** - Hard delete requires explicit confirmation for compliance
6. **Cache namespacing** - If semantic cache is enabled, always prefix with tenant_id
7. **Index meta per tenant** - Allows different embedding models per tenant in future