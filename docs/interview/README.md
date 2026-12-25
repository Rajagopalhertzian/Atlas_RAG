# AtlasRAG Interview Pack

This directory contains materials for engineering interviews about the AtlasRAG project:
- System design questions and rubrics
- Code review exercises
- Architecture discussion topics
- Sample answers and evaluation criteria

## Contents

| File | Description |
|------|-------------|
| `system_design.md` | System design interview questions with rubrics |
| `code_review.md` | Code review exercise with seeded bugs |
| `architecture.md` | Architecture discussion guide |
| `multi_tenancy.md` | Multi-tenancy deep-dive questions |
| `security.md` | Security-focused interview questions |

## System Design Questions

### 1. Design a Multi-Tenant RAG System

**Prompt**: Design a permission-aware RAG system where multiple tenants share the same infrastructure but must have zero data leakage between them.

**Key areas to cover**:
- Tenant isolation at the database level (RLS, row-level security)
- Tenant context propagation (JWT → AccessContext → every layer)
- ACL filtering inside retrieval SQL, not just at application layer
- Quota enforcement per tenant
- Cache namespacing by tenant_id

**Rubric**:
| Level | Criteria |
|-------|----------|
| Junior | Mentions tenant_id column, basic filtering |
| Mid | Discusses RLS, defense-in-depth at multiple layers |
| Senior | Covers quota enforcement, audit logging, adversarial testing, cache namespacing |
| Staff | Considers cross-tenant side channels, timing attacks, shared index contamination |

## Code Review Exercise

**File**: `src/atlasrag/retrieval/acl.py` (H module)

**Seeded issues to find**:
1. Missing tenant_id validation in SQL predicate builder
2. ACL filter applied after rerank instead of before (defense-in-depth gap)
3. No audit logging for cross-tenant access attempts
4. Missing index on tenant_id column for query performance

## Multi-Tenancy Deep-Dive

### Questions

1. **Where is tenant_id enforced?** At every layer: JWT → AccessContext → SQL WHERE clause → post-rerank re-check → output filter → cache key namespacing.

2. **What happens if a tenant tries to access another tenant's document?** The ACL filter in SQL excludes it. If it somehow passes (bug), the post-rerank re-check catches it. If it passes both, the output filter blocks it. All attempts are logged to audit_log with severity.

3. **How are quotas enforced?** Checked before ingestion, at API rate limit, and in background jobs. Per-tenant limits on documents, chunks, and storage.

4. **What is soft delete?** Tenant deletion marks records as deleted (tombstone) rather than hard-deleting. Hard delete requires explicit confirmation.

## Security Questions

1. **How are secrets managed?** No secrets in git. Environment variables for local dev, AWS Secrets Manager for production.

2. **What SSRF protections exist?** URL allowlist validation, blocking private IP ranges, urllib.parse.quote() for user-controlled components.

3. **What rate limiting is applied?** Per-tenant rate limits: 100 req/min read, 30 req/min write, 10 req/min auth.

4. **How are idempotency keys used?** Required on all write endpoints (POST/PUT/PATCH/DELETE), stored with request/response for replay detection.
