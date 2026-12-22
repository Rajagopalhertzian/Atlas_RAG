# AtlasRAG: project rules for Claude Code

## What this is
Permission-aware multimodal enterprise RAG: hybrid retrieval (pgvector + Postgres FTS, RRF, cross-encoder rerank), layered guardrails, bounded LangGraph router, validated read-only SQL, MCP tools, evaluation harness with CI gate, serverless AWS deployment.
Full spec: docs/MASTER_BUILD_SPEC.md. Plan: docs/ (build plan, architecture decisions).

## Architecture rules
- Ports and adapters: every external dependency sits behind an interface in src/atlasrag/core/interfaces.py (LLM, Embedder, Reranker, ChunkStore, DocumentParser, Rail, SqlExecutor, Tracer). Business logic never imports a vendor SDK directly.
- Config over code: models, thresholds, chunk sizes, rails, budgets come from config/*.yaml (profiles: dev-local, dev-cloud, aws). No magic numbers in code.
- Authorization is enforced in code, never by the model. ACL filter runs INSIDE the retrieval SQL, then is re-checked after rerank and again at output.
- **Multi-tenancy is enforced at every layer**: tenant_id in all tables, RLS policies in PostgreSQL, explicit tenant context in AccessContext, quota enforcement at ingestion and API layer, zero cross-tenant leakage verified by adversarial tests.
- Deterministic core path for QA; LangGraph router wraps it. Router has step, time and token budgets. Write actions require human approval and idempotency keys.
- All ingestion stages are idempotent and orchestrator-agnostic (same functions run locally and in Step Functions).
- Every request is traced; every LLM call is logged to the cost ledger.

## Modes
- MODE=IMPLEMENT_ALL: implement all modules, including (H) modules, and write docs/learn/<module>.md study notes for each (H) module.
- MODE=SCAFFOLD_H_ONLY: for (H) modules write interface, docstring, failing tests only.
- (H) modules: retrieval/acl.py, retrieval/fusion.py, rails/pipeline.py, sql/validator.py, eval/metrics.py, resilience/retry.py, resilience/breaker.py, orchestrator/budgets.py

## Commands
- make up / make down         docker compose services (Postgres+pgvector, LocalStack)
- make test                   unit tests
- make itest                  integration tests (needs make up)
- make lint                   ruff + mypy
- make eval-smoke             fast retrieval eval (CI gate)
- make eval-full              full eval incl. LLM judge (nightly)
- make redteam                adversarial suite
- make verify-m0 ... verify-m7  milestone gates
- make dev-token user=alice   mint a local dev JWT
- make seed                   ingest the Acme seed corpus
- make seed-tenant tenant=X   ingest seed corpus for specific tenant

## Working rules
- Small tasks, one commit each, tests green before commit.
- Tests first for (H) modules.
- No real AWS. No secrets in git. No terraform apply.
- Verify library APIs in current docs before use; pin versions.
- Never invent metrics; measure and write to docs/milestones/.
- Update PROGRESS.md and docs/decision_log.md after each task.
- Stop at the end of each milestone and wait for the user.
- **Multi-tenancy: Every new feature must consider tenant isolation. Write adversarial test first (TDD), then implement.**

## Code standards
- Python 3.12, type hints everywhere, mypy strict on src/, ruff, pydantic v2.
- Async I/O for all network/DB; no blocking calls in async paths.
- Timeouts on every outbound call; retries with exponential backoff and jitter.
- Structured JSON logs; never log raw PII or secrets.

## Multi-Tenancy Implementation Rules
1. **Tenant Context**: Every request carries `tenant_id` from authenticated JWT → AccessContext
2. **Database RLS**: Row-Level Security policies on ALL tenant-scoped tables (documents, chunks, ingest_jobs, index_meta)
3. **Quota Enforcement**: Check quotas BEFORE ingestion, at API rate limit, and in background jobs
4. **Isolation Verification**: Adversarial tests for EVERY retrieval path (dense, keyword, fused, reranked, SQL, tools)
5. **Cache Namespacing**: If semantic cache enabled, ALL keys prefixed with `tenant_id:`
6. **Index Meta**: Per-tenant index_meta to support different embedding models/dimensions
7. **Soft Delete Default**: Tenant deletion is soft by default; hard delete requires explicit confirmation
8. **Audit Logging**: All cross-tenant access attempts logged to audit_log with severity

## Current Milestone: M0 - Foundations
Status: 🟡 In Progress
Target: Complete repo layout, config, docker-compose, migrations, core interfaces, fake adapters, seed script, JWT auth, FastAPI skeleton, CI, ADRs + Multi-Tenancy foundation

## Next Milestone: M1 - Ingestion & Hybrid Retrieval
Target: Complete ingestion pipeline, hybrid retrieval with ACL filtering, grounded generation with citations