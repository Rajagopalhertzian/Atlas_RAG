# System Design Interview: AtlasRAG

## Question: Design a Multi-Tenant RAG System

Design a permission-aware RAG (Retrieval-Augmented Generation) system where multiple tenants share the same infrastructure but must have zero data leakage between them.

### Requirements

1. **Multi-tenancy**: Tenant A must never see Tenant B's documents
2. **Hybrid retrieval**: Vector search (pgvector) + keyword search (Postgres FTS) + RRF fusion
3. **ACL enforcement**: Document-level access control lists
4. **Guardrails**: Input validation, PII detection, injection detection, output redaction
5. **Agentic router**: Classify queries (doc_qa, SQL, ticket tools) with budget enforcement
6. **Observability**: Tracing, cost ledger, audit logging

### Expected Answer Structure

#### 1. Data Layer
- Tables: `tenants`, `documents`, `chunks`, `ingest_jobs`, `index_meta`, `audit_log`
- All tables have `tenant_id` column
- Row-Level Security (RLS) policies on all tenant-scoped tables
- Index on `(tenant_id, ...)` for query performance

#### 2. Access Context
- JWT contains `tenant_id` and user claims
- Middleware extracts JWT → `AccessContext(tenant_id, user_id, roles, principals)`
- `AccessContext` passed through every function call (not implicit globals)

#### 3. Retrieval Pipeline
```
Query → Rewrite → Embed → [Dense Search + Keyword Search] → RRF Fusion →
  ACL Filter (SQL WHERE tenant_id = ?) → Rerank → ACL Re-check →
  Context Assembly → Grounded Generation → Output Guardrails → Response
```

#### 4. Defense-in-Depth for Tenant Isolation
| Layer | Mechanism |
|-------|-----------|
| SQL | WHERE tenant_id = ctx.tenant_id in every query |
| Post-Rerank | Re-check chunk.tenant_id == ctx.tenant_id |
| Output | Filter response chunks by tenant_id |
| Cache | All keys prefixed with `tenant_id:` |
| Audit | Log all cross-tenant attempts with severity |

#### 5. Guardrails Pipeline
- Input: size limit, PII detection, injection detection, scope check
- Retrieval: relevance check, trust level, instruction-in-chunk detection, assert authorized
- Tool: allow-list, schema validation, write approval
- Output: citation verification, PII redaction, secret pattern removal

#### 6. Budgets
- Step budget: max N steps per request
- Time budget: max T milliseconds per request
- Token budget: max N tokens for LLM calls
- Write actions: human approval + idempotency keys

## Evaluation Rubric

| Area | Junior | Mid | Senior | Staff |
|------|--------|-----|--------|-------|
| Tenant Isolation | tenant_id column | RLS policies | Defense-in-depth at 3+ layers | Cross-tenant side channels |
| ACL | Filter at application layer | SQL WHERE clause | Pre + post rerank re-check | Adversarial test coverage |
| Guardrails | Basic input validation | PII + injection detection | Full pipeline with audit | Custom rail implementation |
| Observability | Basic logging | Tracing + cost ledger | Distributed tracing + dashboards | SLOs + error budgets |
