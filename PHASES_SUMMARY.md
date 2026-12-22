# AtlasRAG - Implementation Phases Summary

## Current Status: M0 - Foundations (Week 1)

---

## Phase Overview

| Phase | Milestone | Focus | Duration | Status |
|-------|-----------|-------|----------|--------|
| **Phase 0** | M0 | Foundations + Multi-Tenancy | Week 1 | 🟡 **ACTIVE** |
| **Phase 1** | M1 | Ingestion & Hybrid Retrieval | Weeks 2-4 | ⏳ Pending |
| **Phase 2** | M2 | Evaluation Platform | Week 5 | ⏳ Pending |
| **Phase 3** | M3 | Guardrails | Weeks 6-7 | ⏳ Pending |
| **Phase 4** | M4 | Agentic Layer, SQL & Tools | Weeks 8-9 | ⏳ Pending |
| **Phase 5** | M5 | Multimodal Ingestion | Weeks 10-11 | ⏳ Pending |
| **Phase 6** | M6 | AWS Deployment & Operations | Weeks 12-13 | ⏳ Pending |
| **Phase 7** | M7 | Experiments & Hardening | Week 14 | ⏳ Pending |

---

## Phase 0: M0 - Foundations + Multi-Tenancy (CURRENT)

### Core M0 Tasks (from spec)
1. **M0.1** Repo layout, pyproject.toml, Makefile, pre-commit, ruff, mypy strict
2. **M0.2** docker-compose.yml: Postgres 16 + pgvector, LocalStack
3. **M0.3** Alembic migrations for all tables
4. **M0.4** Core: interfaces, models, errors, config loader
5. **M0.5** Fake adapters: LLM, embedder, reranker
6. **M0.6** Seed generation script (Acme corpus)
7. **M0.7** JWT mint/verify (dev profile)
8. **M0.8** FastAPI skeleton with health, auth, logging
9. **M0.9** CI workflow
10. **M0.10** ADR template + ADRs 001-003

### Multi-Tenancy Tasks (NEW - Added)
| Task ID | Description | Dependencies |
|---------|-------------|--------------|
| **M0.MT.1** | Extended config system with multi-tenant settings | M0.1, M0.4 |
| **M0.MT.2** | Tenant model, registry, and tenant-aware upload API | M0.4, M0.7 |
| **M0.MT.3** | Tenant context propagation through ingestion pipeline | M0.MT.2, M0.6 |
| **M0.MT.4** | RLS policies on all tenant-scoped tables | M0.3 |
| **M0.MT.5** | Tenant-aware chunk store (dense/keyword search) | M0.MT.4 |
| **M0.MT.6** | Tenant management API (CRUD, quotas, usage) | M0.MT.2, M0.8 |
| **M0.MT.7** | Adversarial cross-tenant leakage tests | M0.MT.5 |

### Phase 0 Gate: `make verify-m0`
- ✅ Lint + types + unit + integration pass
- ✅ `make up` healthy
- ✅ Seed script idempotent
- ✅ **Multi-tenancy: Zero cross-tenant leakage in adversarial tests**
- ✅ `docs/milestones/M0.md` written with measured numbers

---

## Phase 1: M1 - Ingestion & Hybrid Retrieval (Weeks 2-4)

### Ingestion Pipeline
- Mime detection, parsers (MD, HTML, DOCX, PPTX, PDF)
- Structure-aware parent-child chunking
- Metadata enrichment + ACL propagation
- Batch embeddings with retries
- Hash-based incremental ingestion with tombstones
- SQS queue on LocalStack

### Retrieval Pipeline
- Query rewrite (router model)
- **ACL filter (H)** - SQL predicate from AccessContext
- pgvector dense search + Postgres FTS keyword search
- **RRF fusion (H)** with stable ordering
- Cross-encoder rerank
- Context assembly with parent expansion
- Grounded generation with verified citations
- Refusal on weak evidence

### Multi-Tenancy Integration
- All ingestion stages use tenant_id from context
- All retrieval paths enforce tenant isolation via RLS + ACL
- Quota checks at ingestion time

### Phase 1 Gate: `make verify-m1`
- Golden-set baseline recorded (recall@k, MRR)
- Two chunking strategies compared
- **Adversarial ACL suite: Zero leakage**
- Re-ingest unchanged corpus → zero re-embeds
- `docs/milestones/M1.md` with baseline numbers

---

## Phase 2: M2 - Evaluation Platform (Week 5)

### Components
- Golden dataset (120+ draft items, human-reviewed)
- Metrics library (H): recall@k, precision@k, MRR, nDCG, hit rate
- LLM judge with rubric (different provider family)
- Human calibration set (50 items)
- Deterministic checks (citation existence, refusal detection)
- Eval runners with A/B config comparison
- Report generation (Markdown + CSV + charts)
- CI gate with thresholds

### Phase 2 Gate: `make verify-m2`
- Deliberate regression fails CI
- Judge agreement with human labels reported
- `docs/milestones/M2.md` with baseline table

---

## Phase 3: M3 - Guardrails (Weeks 6-7)

### Rails Pipeline
- Ordered rails per stage (input, retrieval, tool, output)
- Allow/modify/block with reason and logging
- Fail-closed for security, fail-open for quality (configurable)

### Input Rails
- Size/format limits
- PII detection (Presidio)
- Injection/jailbreak detection (rules + optional classifier)
- Scope/topic check

### Retrieval Rails
- Minimum rerank score
- Source trust level
- Instruction-in-chunk detection
- Duplicate removal
- **ACL re-check (critical for multi-tenancy)**

### Output Rails
- Citation verification
- PII redaction on output
- Secret pattern redaction
- Safe refusal templates

### Red-Team Suite (80+ cases)
- Direct/indirect injection
- Data exfiltration
- PII fishing
- **Cross-tenant probing**
- SQL abuse
- Jailbreak role-plays

### Phase 3 Gate: `make verify-m3`
- Published pass rates per attack class
- **Zero cross-tenant leakage**
- Rails latency table
- `docs/milestones/M3.md`

---

## Phase 4: M4 - Agentic Layer, SQL & Tools (Weeks 8-9)

### LangGraph Router
- Typed state with budgets (steps, time, tokens)
- Nodes: guard_in → classify → {doc_qa | sql | ticket_read | ticket_write | clarify | out_of_scope} → generate → guard_out → respond
- Postgres checkpointer for pause/resume

### SQL Path
- Schema index with embeddings
- Text-to-SQL generation
- **SQL validator (H)** - sqlglot parsing, allow-lists, block dangerous functions
- **RLS executor** - read-only role, row-level security per tenant

### MCP Tools
- Read tools: search_knowledge_base, get_ticket, list_my_tickets
- Write tool: create_ticket (with approval + idempotency key)
- Identity propagates from authenticated caller

### Phase 4 Gate: `make verify-m4`
- All malicious SQL blocked
- Approval gate proven by test
- Agent vs deterministic comparison report
- `docs/milestones/M4.md`

---

## Phase 5: M5 - Multimodal Ingestion (Weeks 10-11)

### Capabilities
- Text-layer detection → OCR escalation (Textract async)
- Table chunks with header context
- Image/chart captioning (vision model)
- Audio transcription with timestamps
- Parser router (cheapest parser clearing quality threshold)
- Parser comparison experiment
- Per-modality evaluation slices

### Phase 5 Gate: `make verify-m5`
- Per-modality recall reported
- Scanned-PDF questions with page-level citations
- Cost per 1,000 pages reported
- `docs/milestones/M5.md`

---

## Phase 6: M6 - AWS Deployment & Operations (Weeks 12-13)

### Infrastructure (Terraform)
- S3, SQS+DLQ, Step Functions, Lambda, Aurora Serverless v2
- Cognito, API Gateway with streaming
- Two environments (dev, prod)
- GitHub Actions with OIDC deploy

### Observability
- OTel spans across all stages
- CloudWatch metrics + dashboards + alarms
- AWS Budgets with alerts

### Testing
- Load test (Locust): p50/p95 warm/cold
- Chaos tests: provider outage, DB cold start, poison docs

### Phase 6 Gate: `make verify-m6`
- Terraform validate + plan reviewed
- Smoke test, load test, chaos reports
- `docs/milestones/M6.md`

---

## Phase 7: M7 - Experiments & Hardening (Week 14)

### Experiments
- Contextual chunk prefixes
- Graph-lite (multi-hop questions)
- Long-context vs retrieval
- Provider comparison
- Query rewrite, rerank, k sweeps

### Hardening
- Security audit (deps, secrets, SSRF, path traversal)
- Reliability pass (timeouts, retries, idempotency)
- Documentation, interview pack, demo assets

### Phase 7 Gate: `make verify-m7`
- All earlier gates still pass
- Final reports present
- README results table matches frozen numbers

---

## Key Multi-Tenancy Integration Points

| Milestone | Multi-Tenancy Concern |
|-----------|----------------------|
| **M0** | Foundation: config, models, RLS, upload API, ingestion context, chunk store, adversarial tests |
| **M1** | Ingestion: quota enforcement, tenant-scoped parsing/indexing; Retrieval: tenant isolation in all paths |
| **M2** | Evaluation: per-tenant golden sets, per-tenant metrics, tenant-aware judge |
| **M3** | Guardrails: ACL re-check in retrieval rails, cross-tenant injection detection |
| **M4** | SQL: RLS executor per tenant; Tools: tenant-scoped tool access |
| **M5** | Multimodal: tenant quotas for OCR/vision/audio, tenant parser settings |
| **M6** | Deployment: per-tenant Aurora databases or shared with RLS, Cognito groups per tenant |
| **M7** | Experiments: per-tenant experiment tracking |

---

## Next Steps

1. **Start Phase 0 (M0) Implementation**
   - Begin with M0.1-M0.4 (core foundation)
   - Then implement M0.MT.1-M0.MT.2 (multi-tenancy config + models)
   - Then M0.MT.3-M0.MT.5 (ingestion + storage with RLS)
   - Finally M0.MT.6-M0.MT.7 (tenant API + adversarial tests)

2. **Run `make verify-m0`** to validate everything works

3. **Proceed to Phase 1 (M1)** once M0 gate passes

---

## Files Created/Updated

- `PROGRESS.md` - Detailed task tracker with all milestones
- `docs/MULTI_TENANCY_IMPLEMENTATION_PLAN.md` - Comprehensive multi-tenancy plan
- `PHASES_SUMMARY.md` - This summary document
- `CLAUDE.md` - Updated with multi-tenancy rules (next step)