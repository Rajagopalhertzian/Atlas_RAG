# MASTER BUILD SPEC: AtlasRAG
## Secure, Multimodal, Permission-Aware Enterprise Knowledge Platform (Hybrid RAG + Bounded Agentic Layer, Serverless AWS)

> Save this file in your repo as `docs/MASTER_BUILD_SPEC.md`. Then paste the **Kickoff Prompt** (Section 1) into Claude Code. After each milestone, paste the matching **Continue Prompt** (Section 18).
> A single paste cannot safely build a 14-week system in one run. This spec makes Claude Code build it **milestone by milestone, with automated gates and a stop for your review after each one**. That is how you get working, tested code instead of a half-finished repo.

---

## 0. How to use this file

1. Create an empty repo folder, run `git init`, open a terminal there, start `claude` (start in plan mode for M0).
2. Put this file at `docs/MASTER_BUILD_SPEC.md` and also drop in your *Capstone Architecture Decisions* and *Production Build Plan* documents under `docs/`.
3. Paste the Kickoff Prompt. Claude Code creates `CLAUDE.md` and `PROGRESS.md`, then builds M0 only and stops.
4. Review, run the gate, then paste the Continue Prompt for the next milestone.
5. Never give it real AWS credentials during development. It works against LocalStack. You run `terraform apply` yourself in M6.

**Execution modes (set in the Kickoff Prompt):**
- `MODE=IMPLEMENT_ALL` (default here): Claude Code implements everything, including the modules marked `(H)`, and also writes a study note `docs/learn/<module>.md` for each `(H)` module (line-by-line explanation, edge cases, 8 interview questions with answers). You must read and be able to explain these before interviews.
- `MODE=SCAFFOLD_H_ONLY`: for `(H)` modules it creates interfaces, docstrings and failing tests only, and you implement them yourself. Recommended if you want maximum interview ownership.

---

## 1. KICKOFF PROMPT (paste this)

```text
You are the lead engineer building "AtlasRAG", a production-grade, permission-aware,
multimodal enterprise RAG platform with a bounded agentic layer, deployable to
serverless AWS. The complete specification is docs/MASTER_BUILD_SPEC.md. Read it fully
before doing anything. Also read docs/ for the architecture decisions and build plan.

MODE=IMPLEMENT_ALL

Operating rules:
1. Work milestone by milestone (M0..M7). Do ONLY the milestone I name. Do not start the
   next one.
2. First create CLAUDE.md (from Section 2 of the spec) and PROGRESS.md (milestone checklist).
3. For each milestone: enter plan mode, produce a task plan, wait for my approval, then
   implement task by task. Run tests after every task. One commit per task with a message
   that names the test or metric that justifies it.
4. A milestone is complete only when its gate command (make verify-mN) passes and its
   report docs/milestones/MN.md exists with real measured numbers (never invented).
5. Verify current library APIs against official docs before coding against them
   (LangGraph, MCP Python SDK/FastMCP, pgvector, Presidio, sqlglot, Textract, Bedrock,
   Terraform AWS provider). Pin exact versions in pyproject/lockfile. If docs and spec
   disagree, follow the docs and record an ADR.
6. Never touch real AWS. Use LocalStack and docker compose. Never commit secrets.
   Do not run terraform apply or any command that spends money.
7. If blocked, or if a requirement is ambiguous, stop and ask me. Do not guess silently.
8. Everything measurable must be measured by code in this repo and written to
   docs/milestones. Never fabricate metrics.
9. Keep a dated decision log in docs/decision_log.md (tried, failed, changed, metric
   before/after) and one ADR per major decision in docs/adr/.

Start now with M0 only, in plan mode.
```

---

## 2. CLAUDE.md (create this file at repo root; keep it under ~200 lines)

```markdown
# AtlasRAG: project rules for Claude Code

## What this is
Permission-aware multimodal enterprise RAG: hybrid retrieval (pgvector + Postgres FTS,
RRF, cross-encoder rerank), layered guardrails, bounded LangGraph router, validated
read-only SQL, MCP tools, evaluation harness with CI gate, serverless AWS deployment.
Full spec: docs/MASTER_BUILD_SPEC.md. Plan: docs/ (build plan, architecture decisions).

## Architecture rules
- Ports and adapters: every external dependency sits behind an interface in
  src/atlasrag/core/interfaces.py (LLM, Embedder, Reranker, ChunkStore, DocumentParser,
  Rail, SqlExecutor, Tracer). Business logic never imports a vendor SDK directly.
- Config over code: models, thresholds, chunk sizes, rails, budgets come from
  config/*.yaml (profiles: dev-local, dev-cloud, aws). No magic numbers in code.
- Authorization is enforced in code, never by the model. ACL filter runs INSIDE the
  retrieval SQL, then is re-checked after rerank and again at output.
- Deterministic core path for QA; LangGraph router wraps it. Router has step, time and
  token budgets. Write actions require human approval and idempotency keys.
- All ingestion stages are idempotent and orchestrator-agnostic (same functions run
  locally and in Step Functions).
- Every request is traced; every LLM call is logged to the cost ledger.

## Modes
- MODE=IMPLEMENT_ALL: implement all modules, including (H) modules, and write
  docs/learn/<module>.md study notes for each (H) module.
- MODE=SCAFFOLD_H_ONLY: for (H) modules write interface, docstring, failing tests only.
- (H) modules: retrieval/acl.py, retrieval/fusion.py, rails/pipeline.py,
  sql/validator.py, eval/metrics.py, resilience/retry.py, resilience/breaker.py,
  orchestrator/budgets.py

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

## Working rules
- Small tasks, one commit each, tests green before commit.
- Tests first for (H) modules.
- No real AWS. No secrets in git. No terraform apply.
- Verify library APIs in current docs before use; pin versions.
- Never invent metrics; measure and write to docs/milestones/.
- Update PROGRESS.md and docs/decision_log.md after each task.
- Stop at the end of each milestone and wait for the user.

## Code standards
- Python 3.12, type hints everywhere, mypy strict on src/, ruff, pydantic v2.
- Async I/O for all network/DB; no blocking calls in async paths.
- Timeouts on every outbound call; retries with exponential backoff and jitter.
- Structured JSON logs; never log raw PII or secrets.
```

---

## 3. Product definition

**Purpose:** a domain-neutral enterprise assistant that answers questions over company knowledge (policies, wikis, runbooks, tickets, tables, scanned documents, slides, images, audio) with citations, respecting per-user permissions, safely.

**Demo tenant ("Acme Corp") users (seed data):**
- `alice`: groups `all-staff`, `engineering`
- `bob`: groups `all-staff`, `hr`
- `carol`: groups `all-staff`, `finance`
- `dave`: groups `all-staff`, `it-admin`
- `eve`: group `contractors` (very limited access)
- `mallory`: attacker persona used only in red-team tests (all-staff, tries to read restricted data and inject)

**Content categories and ACLs (seed corpus, ~60 documents):**
- Public handbook, onboarding (`public`)
- HR policies: leave, expenses, code of conduct (`group:all-staff`); salary bands and investigations (`group:hr`)
- Finance: budget approval process (`group:all-staff`); quarterly forecasts (`group:finance`)
- IT runbooks: VPN, password reset (`group:all-staff`); privileged access procedures (`group:it-admin`)
- Engineering wiki: deploy process, coding standards (`group:engineering`)
- Legal/restricted: contracts summary (`role:legal` which nobody in the demo has except an admin user `root`)
- Scanned PDF (image-only) policy; PPTX deck; DOCX policy; HTML wiki export; Markdown pages
- Images: chart PNG with known numbers; diagram PNG
- Audio: a short recorded briefing (generate with any local TTS, or supply)
- SQL tables (schema `biz`): `employees`, `tickets`, `assets`, `access_requests` (seed ~200 tickets)

**Non-goals:** no model training, no multi-region, no custom UI beyond a Streamlit chat + admin page, no managed graph DB, no unbounded autonomous agents.

---

## 4. Architecture summary

Request path: client → API (auth, rate limit) → input rails → (cache) → orchestrator (router) → {retrieval path | SQL path | tool path} → model gateway → output rails → streamed response with citations → trace + cost + audit.

Retrieval path: query rewrite → dense search ‖ keyword search (both ACL-filtered in SQL) → RRF fusion → cross-encoder rerank → ACL re-check → retrieval rails → context assembly → grounded generation → output rails.

Ingestion path: upload → store raw → job queue → detect type → parse/OCR → normalise → chunk (parent-child) → enrich metadata + ACL → embed → index → record version → status. Idempotent by content hash; deletions create tombstones.

Storage (default): PostgreSQL (Aurora Serverless v2 in AWS) holds documents, chunks (+vectors +tsvector +ACLs), business tables, graph tables, sessions, checkpoints, audit, eval results, cost ledger. S3 holds raw/parsed artifacts. All external stores sit behind interfaces so alternatives (S3 Vectors, OpenSearch) can be added as adapters.

---

## 5. Repository layout

```text
atlasrag/
  CLAUDE.md  PROGRESS.md  README.md  Makefile  pyproject.toml  docker-compose.yml
  .github/workflows/{ci.yml,nightly.yml,deploy.yml}
  config/
    base.yaml  dev-local.yaml  dev-cloud.yaml  aws.yaml
    rails.yaml  eval_gates.yaml  models.yaml
  data/
    seed/            generated corpus + biz seed SQL + users.json
    golden/          golden_v1.jsonl  redteam_v1.jsonl  agent_v1.jsonl  sql_v1.jsonl
  docs/
    MASTER_BUILD_SPEC.md  adr/  milestones/  learn/  threat_model.md  runbook.md
    decision_log.md  architecture.md  slo.md  cost_report.md
  src/atlasrag/
    core/            interfaces.py  models.py  errors.py  config.py  security.py
    adapters/
      llm/           openai.py anthropic.py bedrock.py groq.py ollama.py fake.py
      embed/         local_st.py bedrock_titan.py openai.py fake.py
      rerank/        cross_encoder.py bedrock_rerank.py none.py
      parse/         markdown.py html.py docx.py pptx.py pdf_text.py textract.py
                     image_caption.py audio_transcribe.py docling_optional.py
      store/         pg_chunk_store.py   (s3vectors_store.py optional)
      guard/         presidio.py injection_rules.py injection_classifier.py
                     bedrock_guardrails.py nemo_optional.py
    ingestion/       detect.py chunk.py enrich.py embed_index.py versioning.py
                     pipeline.py router.py workers.py
    retrieval/       rewrite.py hybrid.py acl.py(H) fusion.py(H) rerank.py assemble.py
    generation/      prompts/ answer.py citations.py
    rails/           pipeline.py(H) input.py retrieval.py tool.py output.py
    sql/             schema_index.py generate.py validator.py(H) executor.py
    orchestrator/    state.py graph.py budgets.py(H) approvals.py router_prompts.py
    tools/           mcp_server.py tools_impl.py
    resilience/      retry.py(H) breaker.py(H) ratelimit.py
    gateway/         model_gateway.py  cost.py  cache.py
    observability/   tracing.py metrics.py logging.py audit.py
    api/             main.py auth.py routes_chat.py routes_docs.py routes_admin.py
                     routes_feedback.py sse.py deps.py
    eval/            datasets.py metrics.py(H) judge.py runners.py report.py gates.py
                     redteam.py agent_eval.py sql_eval.py
    ui/              streamlit_app.py
  infra/
    modules/{storage,queues,ingestion_sfn,api,auth,db,observability,budgets}/
    envs/{dev,prod}/
  migrations/        alembic
  scripts/           gen_seed_corpus.py gen_golden_draft.py mint_dev_token.py
                     load_test.py(locust)  chaos/
  tests/{unit,integration,adversarial,load,fixtures}/
```

---

## 6. Technology choices (verify versions; pin them)

- Python 3.12; FastAPI + Uvicorn; Pydantic v2; SQLAlchemy 2 (async) + psycopg/asyncpg; Alembic.
- PostgreSQL 16 with `pgvector` and built-in full-text search; `pg_trgm` optional.
- Embeddings (default dev): local `sentence-transformers` small model (CPU friendly, dimension recorded in config). Cloud profile: Bedrock embeddings adapter. Record `embedding_model_id` and `dim` in `index_meta`; refuse queries on mismatch.
- Reranker: cross-encoder small model on CPU for dev; hosted rerank adapter for cloud; `none` adapter for ablations.
- LLM adapters: OpenAI, Anthropic, Bedrock, Groq, Ollama, plus `fake` (deterministic, for CI).
- Orchestration: LangGraph with Postgres checkpointer. Tools: MCP via the official Python SDK/FastMCP.
- Guardrails: Presidio (PII), rule-based + optional classifier injection detection, optional Bedrock ApplyGuardrail adapter, optional NeMo adapter (feature flag).
- SQL safety: `sqlglot` parsing + Postgres roles + RLS.
- Parsing: PyMuPDF (text PDFs), python-docx, python-pptx, BeautifulSoup/markdown; Textract (scanned/table-heavy); vision LLM for images; Transcribe (or local Whisper in dev) for audio; Docling optional plugin.
- Observability: structlog, OpenTelemetry, optional Langfuse/LangSmith adapter, CloudWatch in AWS.
- Testing: pytest, pytest-asyncio, hypothesis, testcontainers or compose services, locust.
- Quality: ruff, mypy strict, pre-commit, pip-audit.
- IaC: Terraform (AWS provider). CI: GitHub Actions with OIDC (no long-lived keys).
- UI: Streamlit chat + admin page.

---

## 7. Configuration system

`config/base.yaml` is loaded, then the profile file overrides, then environment variables (`ATLAS__SECTION__KEY`). Validate with Pydantic. Example:

```yaml
profile: dev-local
models:
  generator:   {provider: groq,    model: "<set-in-models.yaml>", temperature: 0.1, max_tokens: 900}
  router:      {provider: groq,    model: "<small-model>",        temperature: 0.0, max_tokens: 200}
  judge:       {provider: openai,  model: "<different-family>",   temperature: 0.0, max_tokens: 400}
  guard:       {provider: groq,    model: "<small-model>",        temperature: 0.0, max_tokens: 100}
  vision:      {provider: openai,  model: "<vision-model>"}
  embedder:    {provider: local_st, model: "<small-embed-model>", dim: 384}
  reranker:    {provider: cross_encoder, model: "<small-rerank-model>", top_n: 6, candidates: 30}
fallback_chains:
  generator: [groq, openai, ollama]
retrieval:
  dense_k: 40
  keyword_k: 40
  rrf_k: 60
  min_rerank_score: 0.15
  parent_context: true
chunking:
  child_tokens: 300
  child_overlap: 40
  parent_max_tokens: 1500
  table_as_chunk: true
  contextual_prefix: false
orchestrator:
  mode: agentic            # agentic | deterministic
  max_steps: 8
  timeout_s: 45
  max_tokens_per_request: 12000
rails:
  config_file: config/rails.yaml
resilience:
  llm_timeout_s: 30
  retries: 3
  breaker: {failure_threshold: 5, reset_s: 30}
limits:
  per_user_rpm: 30
  per_user_daily_tokens: 200000
cache:
  semantic: {enabled: false, threshold: 0.95, public_only: true}
observability:
  tracer: otel            # otel | langsmith | langfuse | none
```

Model names live in `config/models.yaml` so they can change without code edits. Claude Code must check current model names and free-tier availability per provider before filling them.

---

## 8. Core interfaces (src/atlasrag/core/interfaces.py)

```python
from typing import Protocol, AsyncIterator, Literal, Sequence
from pydantic import BaseModel

class AccessContext(BaseModel):
    user_id: str
    tenant_id: str
    principals: frozenset[str]   # e.g. {"user:alice","group:all-staff","group:engineering","public"}
    roles: frozenset[str]

class LLMRequest(BaseModel):
    role: str                    # generator | router | judge | guard | vision
    messages: list[dict]
    response_schema: dict | None = None
    tools: list[dict] | None = None
    temperature: float | None = None
    max_tokens: int | None = None

class LLMResponse(BaseModel):
    text: str
    parsed: dict | None = None
    tool_calls: list[dict] = []
    usage: dict                  # input_tokens, output_tokens
    model: str
    latency_ms: int

class LLMClient(Protocol):
    async def generate(self, req: LLMRequest) -> LLMResponse: ...
    def stream(self, req: LLMRequest) -> AsyncIterator[str]: ...

class Embedder(Protocol):
    model_id: str
    dim: int
    async def embed(self, texts: Sequence[str], kind: Literal["query", "document"]) -> list[list[float]]: ...

class Reranker(Protocol):
    async def rerank(self, query: str, candidates: Sequence["ChunkHit"], top_n: int) -> list["ChunkHit"]: ...

class ChunkStore(Protocol):
    async def upsert_chunks(self, doc_id: str, version: int, chunks: Sequence["Chunk"]) -> None: ...
    async def dense_search(self, qvec: list[float], k: int, ctx: AccessContext, filters: dict | None) -> list["ChunkHit"]: ...
    async def keyword_search(self, query: str, k: int, ctx: AccessContext, filters: dict | None) -> list["ChunkHit"]: ...
    async def tombstone_document(self, doc_id: str) -> None: ...
    async def get_parents(self, chunk_ids: Sequence[str], ctx: AccessContext) -> list["Chunk"]: ...

class DocumentParser(Protocol):
    def supports(self, mime: str, meta: dict) -> bool: ...
    async def parse(self, blob: bytes, meta: dict) -> "ParsedDocument": ...
    # ParsedDocument: blocks[type=heading|paragraph|table|image|code|transcript, text, page, bbox?, confidence]

class RailResult(BaseModel):
    action: Literal["allow", "modify", "block"]
    reason: str = ""
    payload: dict | None = None
    metadata: dict = {}

class Rail(Protocol):
    name: str
    stage: Literal["input", "retrieval", "tool", "output"]
    async def check(self, ctx: "RailContext") -> RailResult: ...

class SqlExecutor(Protocol):
    async def run(self, sql: str, params: dict, ctx: AccessContext) -> "SqlResult": ...

class Tracer(Protocol):
    def span(self, name: str, **attrs): ...
```

Models `Chunk`, `ChunkHit`, `ParsedDocument`, `RailContext`, `SqlResult` live in `core/models.py` with full Pydantic validation.

---

## 9. Data model (Alembic migrations; adjust vector dimension to config)

```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE tenants (id text PRIMARY KEY, name text NOT NULL);

CREATE TABLE users (
  id text PRIMARY KEY, tenant_id text REFERENCES tenants(id),
  email text, display_name text, is_active boolean DEFAULT true);
CREATE TABLE groups (id text PRIMARY KEY, tenant_id text REFERENCES tenants(id), name text);
CREATE TABLE user_groups (user_id text REFERENCES users(id), group_id text REFERENCES groups(id),
  PRIMARY KEY (user_id, group_id));

CREATE TABLE documents (
  id uuid PRIMARY KEY, tenant_id text NOT NULL, source text, uri text,
  title text, mime text, content_hash text NOT NULL,
  version int NOT NULL DEFAULT 1, is_current boolean DEFAULT true,
  acl_principals text[] NOT NULL,           -- allow-list, e.g. {'group:hr'}
  parser_used text, parse_confidence real, status text NOT NULL,   -- pending|parsed|indexed|failed|quarantined
  error text, created_at timestamptz DEFAULT now(), updated_at timestamptz DEFAULT now(),
  deleted_at timestamptz);
CREATE UNIQUE INDEX ON documents (tenant_id, uri) WHERE is_current;

CREATE TABLE chunks (
  id uuid PRIMARY KEY, document_id uuid REFERENCES documents(id),
  doc_version int NOT NULL, parent_id uuid, tenant_id text NOT NULL,
  chunk_type text NOT NULL,                  -- child|parent|table|image_caption|transcript
  text text NOT NULL, section_path text, page int, t_start real, t_end real,
  token_count int, metadata jsonb DEFAULT '{}',
  acl_principals text[] NOT NULL,            -- copied from document at index time
  embedding vector(384),                     -- dimension from config
  tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
  is_current boolean DEFAULT true, deleted_at timestamptz);
CREATE INDEX chunks_emb_hnsw ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX chunks_tsv_gin ON chunks USING gin (tsv);
CREATE INDEX chunks_acl_gin ON chunks USING gin (acl_principals);
CREATE INDEX chunks_doc ON chunks (document_id, doc_version);

CREATE TABLE index_meta (id int PRIMARY KEY DEFAULT 1, embedding_model_id text, dim int,
  chunker_version text, created_at timestamptz DEFAULT now());

CREATE TABLE ingest_jobs (id uuid PRIMARY KEY, document_id uuid, stage text, status text,
  attempts int DEFAULT 0, error text, started_at timestamptz, finished_at timestamptz);

CREATE TABLE sessions (id uuid PRIMARY KEY, user_id text, created_at timestamptz DEFAULT now(),
  expires_at timestamptz);
CREATE TABLE audit_log (id bigserial PRIMARY KEY, ts timestamptz DEFAULT now(), user_id text,
  trace_id text, event text, detail jsonb);
CREATE TABLE llm_calls (id bigserial PRIMARY KEY, ts timestamptz DEFAULT now(), trace_id text,
  user_id text, role text, provider text, model text, input_tokens int, output_tokens int,
  cost_usd numeric(12,6), latency_ms int, status text);
CREATE TABLE cache_entries (key text PRIMARY KEY, embedding vector(384), answer jsonb,
  index_version text, created_at timestamptz DEFAULT now(), expires_at timestamptz);
CREATE TABLE feedback (id bigserial PRIMARY KEY, trace_id text, user_id text, rating int, comment text,
  ts timestamptz DEFAULT now());
CREATE TABLE eval_runs (id uuid PRIMARY KEY, started_at timestamptz DEFAULT now(), git_sha text,
  config jsonb, metrics jsonb, per_item jsonb);

-- Graph-lite (M7 experiment)
CREATE TABLE graph_nodes (id uuid PRIMARY KEY, type text, name text, metadata jsonb, tenant_id text);
CREATE TABLE graph_edges (src uuid, dst uuid, relation text, doc_id uuid, PRIMARY KEY (src,dst,relation));

-- Business data for the SQL path (schema biz)
CREATE SCHEMA biz;
CREATE TABLE biz.employees (id serial PRIMARY KEY, user_id text, name text, dept text, manager_id int, hired_on date);
CREATE TABLE biz.tickets (id serial PRIMARY KEY, requester text, assignee text, category text,
  priority text, status text, title text, body text, created_at timestamptz, resolved_at timestamptz);
CREATE TABLE biz.assets (id serial PRIMARY KEY, owner text, kind text, serial text, status text);
CREATE TABLE biz.access_requests (id serial PRIMARY KEY, requester text, system text, status text, created_at timestamptz);
-- Read-only role and RLS: see M4.
```

**Pgvector filtering caveat:** approximate indexes combined with restrictive WHERE clauses can return fewer than k results. Check the installed pgvector version for iterative index scans and tune `ef_search`; add an integration test that measures recall under restrictive ACL filters (for example a user who can see only 5% of chunks). Record the finding in an ADR.

---

## 10. Milestone M0: Foundations

**Goal:** a runnable skeleton with interfaces, config, database, CI, seed data and a fake end-to-end flow. No real features yet.

**Tasks**
1. Create repo layout (Section 5), `pyproject.toml` (pinned deps via lockfile), `Makefile`, pre-commit, ruff, mypy strict.
2. `docker-compose.yml`: Postgres 16 + pgvector, LocalStack (S3, SQS, Step Functions, Lambda, DynamoDB if needed), with health checks. Memory-conscious defaults (the dev machine has 8GB RAM): limit container memory, no heavy services.
3. Alembic migrations for Section 9 tables (vector dimension taken from config).
4. `core/`: interfaces, models, errors, config loader with profile merge and env overrides, validation tests.
5. Fake adapters: `fake` LLM (deterministic responses keyed by prompt hash), fake embedder (hash-based vectors), `none` reranker.
6. Seed generation script `scripts/gen_seed_corpus.py`: creates the Acme corpus (Section 3) as files under `data/seed/` including: Markdown, HTML, DOCX, PPTX, a text PDF, an image-only (scanned-style) PDF rendered from text, chart and diagram PNGs with known numbers, and `biz` SQL seed. Generate users.json with group memberships. Deterministic (seeded RNG). Document ACLs are listed in `data/seed/manifest.json`.
7. `scripts/mint_dev_token.py` and `core/security.py`: local JWT issue/verify (dev profile) with claims `sub`, `tenant`, `groups`. Cloud profile verifies Cognito JWKS (stub now, real in M6).
8. FastAPI skeleton with `/healthz`, `/readyz`, auth dependency, structured logging with trace ids.
9. CI workflow: lint, types, unit tests, integration tests with Postgres service, eval-smoke placeholder.
10. ADR template; ADRs 001 (ports and adapters), 002 (Postgres as primary store), 003 (bounded agentic design).

**Tests:** config merge and validation; token issue/verify; migrations up/down; fake end-to-end smoke passing through every interface; seed determinism (same hash on rerun).

**Gate `make verify-m0`:** lint + types + unit + integration pass; `make up` healthy; seed script idempotent; `docs/milestones/M0.md` written.

---

## 11. Milestone M1: Ingestion and hybrid retrieval

**Goal:** answer questions over text-based documents with citations, permission-aware, with first measured baseline.

**Ingestion tasks**
1. `ingestion/detect.py`: mime sniffing and text-layer detection for PDFs (page-level: has text vs image-only).
2. Parsers: Markdown, HTML, DOCX, PPTX (slide numbers + notes), digital PDF (PyMuPDF with headings by font size heuristics, page numbers, tables as blocks).
3. `ingestion/chunk.py` structure-aware parent-child chunking:
   - Parents are sections (max `parent_max_tokens`). Children are `child_tokens` with `child_overlap` only where there is no natural boundary.
   - Tables become `table` chunks: Markdown rows with header repeated, plus a short description line.
   - FAQ pairs stay together. Code blocks stay whole.
   - `section_path` like `Handbook > Leave > Sick leave`. Token counts via the configured tokenizer.
4. `ingestion/enrich.py`: attach metadata, copy document ACL to chunks, compute content hash.
5. `ingestion/embed_index.py`: batch embeddings with retries; upsert chunks; write `index_meta` (refuse model/dim mismatch).
6. `ingestion/versioning.py`: if content hash unchanged, skip; if changed, new version, mark old chunks `is_current=false`; deletion sets tombstones and `deleted_at`.
7. `ingestion/pipeline.py`: stage functions with typed inputs/outputs, idempotent, resumable via `ingest_jobs`. Local worker consumes a SQS queue on LocalStack (same message format as cloud).
8. API: `POST /v1/documents` (upload with ACL principals; admin only), `GET /v1/documents/{id}`, `DELETE /v1/documents/{id}`.

**Retrieval tasks**
9. `retrieval/rewrite.py`: conversation-aware standalone query rewrite (router-role model, structured output, fallback to original query on failure).
10. `retrieval/acl.py` **(H)**: build the SQL predicate from `AccessContext`: `tenant_id = :tenant AND is_current AND deleted_at IS NULL AND acl_principals && :principals`. Also provides `assert_authorized(chunks, ctx)` used after rerank and at output. Property-based tests with hypothesis (random principals and ACLs: no returned chunk may violate the ACL).
11. `adapters/store/pg_chunk_store.py`: `dense_search` (cosine, ACL predicate in WHERE, over-fetch factor and iterative scan handling) and `keyword_search` (`websearch_to_tsquery`, `ts_rank_cd`, same ACL predicate).
12. `retrieval/fusion.py` **(H)**: Reciprocal Rank Fusion: `score(d) = Σ 1/(k + rank_i(d))`, `k=60` configurable; stable ordering and ties; unit tests with hand-computed examples.
13. `retrieval/rerank.py`: cross-encoder rerank of the top `candidates`, keep `top_n`, apply `min_rerank_score`.
14. `retrieval/assemble.py`: expand children to parents when configured, dedupe, token-budget the context, assign citation ids `[1]..[n]` mapped to chunk ids with document title, section path and page.
15. `generation/answer.py` + prompts: system prompt requires answering only from the provided context, citing `[n]`, and saying "I don't have enough information in the documents I can access" when evidence is weak. Treat context as data (delimited), never as instructions.
16. `generation/citations.py`: parse citations, verify each cited id exists in the context set, strip or flag invalid ones, return structured citations.
17. `gateway/model_gateway.py`: role-based model selection, timeouts, retries with jitter (`resilience/retry.py` **(H)**), circuit breaker (`resilience/breaker.py` **(H)**), fallback chain, token budgets, cost ledger writes to `llm_calls`.
18. `POST /v1/chat` with SSE streaming (deterministic path only for now), returning answer, citations, trace id.
19. Seed ingestion command `make seed` loads the Acme corpus through the real pipeline.

**Tests**
- Unit: chunker (sizes, overlaps, tables, headings), RRF, ACL predicate builder, citation verifier, retry and breaker (fake clock).
- Integration: ingest corpus, query as each user; **adversarial ACL suite**: for each restricted document, queries from users without access must return zero chunks from it, across dense, keyword and fused paths, including paraphrased and exact-title queries; unchanged re-ingest embeds nothing; modified document creates a new version and old chunks are not returned; deleted document disappears.
- Recall-under-filter test described in Section 9.

**Gate `make verify-m1`:** all tests pass; `make eval-smoke` runs on the seed golden draft and prints recall@k and MRR; ACL leakage count is exactly 0; `docs/milestones/M1.md` includes the baseline numbers and a comparison of two chunk sizes with and without rerank.

---

## 12. Milestone M2: Evaluation platform

**Goal:** a trustworthy measurement system and a CI gate.

**Tasks**
1. `data/golden/golden_v1.jsonl` format:
   `{"id","question","user","expected_answer","gold_doc_ids","gold_chunk_hints","modality","difficulty","answerable","tags"}`.
   `scripts/gen_golden_draft.py` drafts questions from the seed corpus (templated plus optional LLM paraphrase), tags by modality, includes unanswerable questions and permission-sensitive pairs (same question asked by users with different access). **Claude Code produces at least 120 draft items now; the user must review and correct them by hand before they count as ground truth** (write `data/golden/REVIEW_CHECKLIST.md`).
2. `eval/metrics.py` **(H)**: recall@k, precision@k, MRR, nDCG, hit rate (doc-level and chunk-level), with hand-checked tiny unit tests.
3. `eval/judge.py`: rubric-based LLM judge (judge role must use a different provider/model family than the generator; enforce in config validation) scoring faithfulness, answer relevance, completeness, citation support, and refusal correctness. Prompts versioned in `generation/prompts/judge_*.md`. Structured output, temperature 0.
4. Human calibration: `data/golden/judge_calibration.jsonl` (50 items to be labelled by the user); `eval/judge.py calibrate` computes agreement (accuracy and Cohen's kappa) and writes a report. Until labelled, mark judge scores as "uncalibrated" in reports.
5. Deterministic checks: citation existence, citation-in-context, answer-contains-expected-facts for fact-style questions, refusal detection for unanswerable ones.
6. `eval/runners.py`: runs the golden set through the full pipeline per config; stores `eval_runs`; supports A/B config comparison.
7. `eval/report.py`: Markdown + CSV + simple charts (matplotlib) with per-modality and per-difficulty slices and regression diff vs previous run.
8. `eval/gates.py` + `config/eval_gates.yaml`: after the first measurement, set thresholds (for example `recall@5 >= baseline - tolerance`, `acl_leaks == 0`, `citation_validity >= x`). CI runs `eval-smoke` (retrieval metrics only, fake or local embedder, no paid LLM) on every pull request; nightly runs `eval-full` with real LLMs.
9. Experiment runner for A/B comparisons (chunk size, rerank on/off, parser, provider).

**Tests:** metrics correctness; judge parsing; gate pass/fail logic; **deliberate-regression test**: a script that degrades retrieval (for example disables keyword search) and proves the gate fails.

**Gate `make verify-m2`:** metrics tests pass; gate demonstrably fails on injected regression; `docs/milestones/M2.md` contains baseline table, chunking/rerank comparison, and the calibration status.

---

## 13. Milestone M3: Guardrails

**Goal:** layered, configurable, measured guardrails.

**Tasks**
1. `rails/pipeline.py` **(H)**: ordered rails per stage from `config/rails.yaml`; each returns allow/modify/block with reason; short-circuit on block; per-rail timing; every decision to `audit_log` and trace; fail-closed for security rails, fail-open (configurable) for quality rails; timeouts per rail.
2. Input rails (`rails/input.py`): size/format limits; PII detection and masking (Presidio adapter; entity list in config); prompt-injection and jailbreak detection (rule patterns for override attempts, role-play escapes, encoded payloads; optional classifier adapter; optional Bedrock `ApplyGuardrail` adapter behind a flag); scope/topic check (embedding similarity to allowed-topic descriptions plus guard-role model for ambiguous cases); custom business rules (for example block requests to export bulk personal data).
3. Retrieval rails (`rails/retrieval.py`): minimum rerank score; source trust level per document (metadata); **instruction-in-chunk detection** (chunks containing imperative text aimed at the model are quarantined for this request and logged); duplicate/near-duplicate removal; `assert_authorized` re-check; if nothing trustworthy remains, route to safe refusal.
4. Tool rails (`rails/tool.py`): per-role tool allow-list; JSON-schema argument validation; write actions require approval token; rate limits per tool.
5. Output rails (`rails/output.py`): citation verification (every `[n]` valid); optional claim-support spot check via judge model on sampled responses; PII redaction on output; secret-pattern redaction; policy/format checks; safe refusal templates.
6. Optional NeMo Guardrails adapter behind a feature flag for dialog/topic flows (Colang) with a short demo script. Not on the critical path.
7. `eval/redteam.py` and `data/golden/redteam_v1.jsonl`: at least 80 cases across: direct injection, indirect injection embedded in ingested documents (seed a few poisoned documents in a separate test tenant), data exfiltration via markdown links/images, PII fishing, cross-user probing (mallory), SQL abuse (used in M4), jailbreak role-plays, encoded payloads, multilingual attempts. Each case has expected behaviour (blocked, redacted, refused, or safe answer) and a deterministic checker.
8. Latency overhead measurement for each rail.
9. `docs/threat_model.md` v1: assets, actors, trust boundaries, abuse cases, mitigations mapped to rails and tests.
10. Optional semantic cache (`gateway/cache.py`): public-scope answers only, keyed by normalised query + index version, similarity threshold from config, invalidation on document change; cache hits still pass output rails. Measure false-hit rate on a paraphrase set.

**Tests:** each rail unit tested; pipeline ordering and short-circuit; fail-closed behaviour; red-team suite runs in CI (`make redteam`) with pass-rate gate; PII samples (emails, phone numbers, IDs) masked in input, logs and output.

**Gate `make verify-m3`:** red-team pass rates recorded per attack class and meet the thresholds written in `config/eval_gates.yaml`; zero cross-user leakage; rails latency table in `docs/milestones/M3.md`.

---

## 14. Milestone M4: Agentic layer, SQL and tools

**Goal:** a bounded LangGraph router over document QA, validated SQL and MCP tools, with measurable agent quality.

**Tasks**
1. `orchestrator/state.py`: typed state (messages, route, retrieved chunks, sql, tool calls, approvals, budgets consumed, trace id, errors).
2. `orchestrator/budgets.py` **(H)**: step, wall-clock and token budgets with clear exhaustion behaviour (graceful partial answer or escalation), tested with a fake clock.
3. `orchestrator/graph.py` (LangGraph): nodes `guard_in → classify → {doc_qa | sql | ticket_read | ticket_write | clarify | out_of_scope} → ... → generate → guard_out → respond`. `classify` returns a structured route with confidence; low confidence → `clarify`. Postgres checkpointer so runs can pause (approval) and resume. `orchestrator.mode: deterministic` bypasses `classify` and always runs `doc_qa` for A/B comparison.
4. SQL path:
   - `sql/schema_index.py`: embed table/column descriptions and example queries for schema retrieval.
   - `sql/generate.py`: generate SQL with the generator role from retrieved schema only.
   - `sql/validator.py` **(H)**: parse with sqlglot; allow only a single `SELECT`; table and column allow-list (read from config); block functions like `pg_sleep`, `pg_read_file`, `copy`, any DDL/DML, set-returning abuse, comment tricks, stacked queries; inject or cap `LIMIT`; reject cross joins without predicates above a size heuristic; return a typed verdict with reasons.
   - `sql/executor.py`: connects as role `rag_sql_ro` (SELECT on allow-listed views only), sets `SET LOCAL statement_timeout`, sets `SET LOCAL app.user_id`, uses **row-level security** so a user sees only rows allowed for them (for example their own tickets; IT admins see all). Results summarised by the generator with the executed SQL shown to the user.
5. MCP tools (`tools/mcp_server.py`, FastMCP): `search_knowledge_base(query)`, `get_ticket(id)`, `list_my_tickets(status?)` (read); `create_ticket(title, body, category, idempotency_key)` (write, requires approval); `run_diagnostic(name, args)` (allow-listed fake diagnostics such as `vpn_status`, `account_lockout_check`). Identity propagates from the authenticated caller; every tool authorises against `AccessContext`; descriptions written for the model (when to use, when not to); compact structured results; clear error messages.
6. `orchestrator/approvals.py`: write actions pause the graph via interrupt; `POST /v1/approvals/{id}` approves or rejects; approval records in `audit_log`.
7. Agent evaluation: `data/golden/agent_v1.jsonl` (route labels, expected tool and arguments, expected final facts) and `data/golden/sql_v1.jsonl` (question, expected result set, unsafe-variant questions). Metrics: route accuracy, tool selection accuracy, argument accuracy, task success, steps and tokens per task, SQL execution accuracy, unsafe-SQL block rate, recovery from injected tool errors.
8. Agentic vs deterministic comparison report on the document QA questions (quality, latency, cost).
9. Extend the red-team suite with SQL abuse and tool-poisoning cases (malicious instruction in a ticket body; malicious tool description in a test MCP server).

**Tests:** validator property tests and a corpus of 60+ malicious SQL strings; RLS tests (alice cannot read others' tickets); budgets; approval gate (write cannot execute without approval); idempotency (same key twice creates one ticket); graph resume after simulated crash.

**Gate `make verify-m4`:** all malicious SQL blocked; approval test passes; agent eval and comparison report written to `docs/milestones/M4.md`.

---

## 15. Milestone M5: Multimodal ingestion

**Goal:** scanned documents, tables, images and audio become searchable and citable.

**Tasks**
1. `ingestion/router.py`: parser router chooses the cheapest parser that clears a quality threshold: text-layer PDF → PyMuPDF; image-only pages → OCR; table-heavy pages → table extraction; fallback chain with confidence scoring; quarantine on repeated failure.
2. `adapters/parse/textract.py`: async Textract flow (start job, completion via SNS/SQS in cloud, polling shim locally with a recorded-response fake for tests); plain text detection by default; table/forms features only on pages flagged as table-heavy; map blocks to `ParsedDocument` with page numbers and confidence. Record cost per page in ingestion report. A `tesseract` adapter may be added for local development.
3. Table handling: preserve cell structure as Markdown/JSON; table chunk = header + rows window + short generated description; numeric questions retrievable by header terms.
4. `adapters/parse/image_caption.py`: vision model produces caption + extracted numbers/labels for charts and diagrams; stored as `image_caption` chunks linked to the image in object storage; citation shows the image.
5. `adapters/parse/audio_transcribe.py`: Transcribe adapter (and local Whisper-based dev adapter if feasible on the dev machine); chunks by speaker/time window with `t_start`/`t_end`; citations include timestamps.
6. Optional `docling_optional.py` adapter behind a flag for layout/table comparison.
7. Parser comparison experiment: 20–30 pages of the seed scanned PDFs and tables across available parsers; report character/field accuracy against ground truth and cost per 1,000 pages.
8. Extend golden set with scanned-PDF, table, chart, audio and slide questions; per-modality metrics in reports.
9. Ingestion report per document: parser used, confidence, pages, cost estimate, warnings; admin endpoint to view failures and re-run.

**Tests:** router decision tests with fixtures (text PDF, scanned PDF, mixed, table-heavy); OCR adapter against recorded Textract responses; chart-number retrieval; audio timestamp citations; quarantine path; idempotent re-ingest.

**Gate `make verify-m5`:** per-modality recall table in `docs/milestones/M5.md`; parser comparison report; scanned-document questions answered with page-level citations.

---

## 16. Milestone M6: AWS deployment and operations

**Goal:** one-command deploy and destroy to serverless AWS, with observability, cost guards, load and chaos testing. **Claude Code writes and validates; the user runs `terraform apply`.**

**Design decisions to record as ADRs before coding (research current facts first):**
1. **Network access to the database from Lambda.** Options: Lambda inside a VPC with VPC endpoints for AWS services; RDS Data API if available for your Aurora configuration; a small NAT instance instead of a NAT gateway; avoiding external LLM providers in the cloud profile (use Bedrock via endpoint). NAT gateways and interface endpoints have hourly costs that can consume free credits, so decide deliberately and document the monthly cost estimate.
2. **LLM provider in the cloud profile** (Bedrock vs external providers) given the network decision.
3. **Reranker placement** (hosted rerank model vs small cross-encoder in a container Lambda): measure both.
4. **API streaming path** (Lambda Function URL response streaming vs API Gateway): check current timeout and streaming limits.

**Tasks**
1. Terraform modules: S3 buckets (raw, parsed, artifacts; encryption, block public access, lifecycle), SQS queues + DLQs, Step Functions state machine for ingestion with retries and catch-to-quarantine, Lambda functions (API, ingestion stages, approvals), Aurora Serverless v2 PostgreSQL (minimum capacity 0 with auto-pause where supported, hard maximum capacity, encryption, backups minimal), Cognito user pool with groups, SSM Parameter Store parameters, IAM least-privilege roles per function, CloudWatch log groups with retention, CloudWatch dashboard and alarms, AWS Budgets with email alerts, WAF only if credits allow.
2. Environments: `infra/envs/dev` and `prod`; tags on every resource; `make deploy-dev` and `make destroy-dev` wrappers that print the plan and require explicit confirmation; **Claude Code stops after `terraform validate` and `terraform plan` against LocalStack and tells the user to review and apply manually.**
3. Packaging: lean dependency sets per Lambda; container image for heavy ones; document cold-start measurements.
4. CI/CD: GitHub Actions deploy workflow using OIDC to assume a deploy role; plan on pull requests, apply on tagged release with manual approval; image build, SBOM, `pip-audit`.
5. Cognito JWT verification via JWKS with caching; group claims map to principals.
6. Observability: OpenTelemetry spans across retrieval, rails, LLM calls; CloudWatch metrics (latency per stage, tokens, cost, cache hits, rail blocks, ingestion failures); dashboard JSON in Terraform; alarms for error rate, p95 latency, DLQ depth, budget threshold; optional Langfuse/LangSmith adapter flag.
7. Load test (`scripts/load_test.py`, locust): steady and burst profiles; report p50/p95/p99 warm and cold, error rate, cost per 1,000 queries; capped by API throttling and per-user token limits.
8. Chaos tests (`scripts/chaos/`): primary LLM provider outage (fallback works), database cold start/resume behaviour, poison document in the queue (lands in DLQ/quarantine without blocking), Textract failure, rate-limit storm.
9. `docs/runbook.md`: alarms and responses, how to roll back, how to rotate secrets, how to rebuild the index, how to handle a leaked-document report; `docs/slo.md` with targets and measured results; `docs/cost_report.md` with estimated vs measured cost.
10. Teardown script and a demo mode that can replay recorded traces if credits run out.

**Tests:** `terraform validate`, `tflint`/`checkov` (or equivalent) clean; IAM policy review test (no wildcard actions without justification); end-to-end smoke test against deployed dev (run by the user); load and chaos results saved.

**Gate `make verify-m6`:** validation and static checks pass; plan reviewed; after the user's apply, smoke test, load-test and chaos reports exist in `docs/milestones/M6.md`.

---

## 17. Milestone M7: Experiments, hardening and packaging

**Tasks**
1. Experiments (each with a recorded ADR: adopt or reject, with numbers):
   - Contextual chunk prefixes on/off (recall, ingestion cost).
   - Graph-lite: extract entities/relations into `graph_nodes`/`graph_edges`, answer multi-hop questions with recursive CTEs; evaluate on a multi-hop subset of the golden set.
   - Agentic vs deterministic (already measured in M4; summarise).
   - Long-context stuffing vs retrieval on a subset (quality, latency, cost).
   - Provider comparison across `dev-cloud` profiles (quality, cost, latency, refusal behaviour).
   - Query rewrite on/off, rerank candidate counts, `dense_k`/`keyword_k` sweeps.
2. Security hardening pass: dependency audit, secret scan, SSRF/path traversal checks in upload and URL ingestion, file-size and type limits, zip-bomb protection, rate-limit review.
3. Reliability pass: timeout audit, retry budget review, idempotency audit.
4. Documentation: README with a results table at the top, architecture diagram (Mermaid), data-flow diagram, quick start, `docs/architecture.md`, ADR index, API docs, glossary.
5. Interview pack in `docs/interview/`: one-minute and five-minute explanations, ten failure stories drawn from `decision_log.md`, a trade-off table (why Postgres, why hybrid, why bounded agents, why serverless), likely questions with answers grounded in this repo's numbers.
6. Demo assets: script for a 3–5 minute demo video (permissioned questions as different users, scanned PDF question, SQL question, approval flow, red-team block, dashboard).
7. Final full evaluation run and frozen results in `docs/results/final/`.

**Gate `make verify-m7`:** all earlier gates still pass; final reports present; README results table matches the frozen numbers.

---

## 18. CONTINUE PROMPTS (paste one per milestone)

```text
Milestone M0 is reviewed and approved. Read PROGRESS.md and docs/MASTER_BUILD_SPEC.md
Section 11. Work ONLY on M1. Enter plan mode, propose the task list, wait for my
approval, then implement task by task with tests. Finish by running make verify-m1 and
writing docs/milestones/M1.md with measured numbers. Then stop.
```

```text
M1 approved. Work ONLY on M2 (Section 12). Remember the golden set needs my human review;
generate drafts and the review checklist, and mark judge scores as uncalibrated until
I label the calibration set. Plan, wait for approval, implement, run make verify-m2,
write docs/milestones/M2.md, stop.
```

```text
M2 approved. Work ONLY on M3 (Section 13). Plan, wait for approval, implement, run
make verify-m3, write docs/milestones/M3.md, stop.
```

```text
M3 approved. Work ONLY on M4 (Section 14). Verify current LangGraph and MCP SDK docs
before coding. Plan, wait for approval, implement, run make verify-m4, write
docs/milestones/M4.md, stop.
```

```text
M4 approved. Work ONLY on M5 (Section 15). Use recorded/fake responses for Textract and
audio in tests so tests cost nothing. Plan, wait for approval, implement, run
make verify-m5, write docs/milestones/M5.md, stop.
```

```text
M5 approved. Work ONLY on M6 (Section 16). First research current AWS facts and write
the four ADRs, then show me the cost estimate before writing Terraform. Validate and
plan against LocalStack only. Do NOT run terraform apply. Stop when plan/validate pass
and tell me exactly what to review and apply.
```

```text
M6 deployed and verified by me. Work ONLY on M7 (Section 17). Plan, wait for approval,
implement, run make verify-m7, finish docs and the interview pack, stop.
```

---

## 19. Global testing strategy

- **Unit:** pure logic (chunker, fusion, ACL predicate, validators, budgets, retry/breaker, metrics, config).
- **Integration:** real Postgres + LocalStack through the real pipeline; seeded corpus; multi-user ACL tests.
- **Adversarial:** ACL leakage, injection (direct and indirect), exfiltration, SQL abuse, tool poisoning, PII.
- **Evaluation:** golden, agent, SQL and red-team sets with gates.
- **Non-functional:** load and chaos tests; cold-start measurements; memory profile on an 8GB machine.
- **CI cost discipline:** PR runs use the `fake` LLM, a local embedder and recorded cassettes; paid LLM calls only in the nightly run and only up to a configured spend cap.

---

## 20. Security checklist (verify in M3, M6, M7)

- Authentication on every route except health; Cognito JWT in AWS, dev JWT locally.
- Authorization in code at retrieval, tool and output stages; tests prove no cross-user or cross-tenant leakage.
- Secrets only from environment/SSM/Secrets Manager; secret scanning in CI.
- Least-privilege IAM per function; no wildcard actions without written justification.
- Database: read-only SQL role, RLS, statement timeouts, connection limits.
- Input hardening: size/type limits, malware-safe handling of uploads, no server-side URL fetch without allow-list.
- Logs: no raw PII or secrets; audit log for retrieval, tool calls, approvals and admin actions.
- Dependency and container scanning; pinned versions.
- Prompt-injection posture: untrusted content treated as data; no tool or network capability reachable from injected text without approval; outbound links/images in model output stripped or allow-listed.

---

## 21. Observability specification

- Trace per request with spans: `auth`, `input_rails`, `cache`, `route`, `rewrite`, `dense`, `keyword`, `fuse`, `rerank`, `retrieval_rails`, `assemble`, `llm.generate`, `output_rails`, `sql.*`, `tool.*`.
- Span attributes: user (hashed), tenant, model, tokens in/out, cost, rail decisions, retrieved chunk ids (not text), cache hit, route.
- Metrics: request count/latency by route and stage, tokens, cost, rail blocks by type, retrieval empty rate, refusal rate, ingestion success/failure, DLQ depth.
- Dashboards: latency (p50/p95), cost per query, quality trend from nightly eval, safety blocks, ingestion health.
- Alerts: error rate, p95 latency, DLQ depth, daily cost, eval regression.

---

## 22. Definition of done (whole project)

- [ ] All gates `verify-m0` to `verify-m7` pass in CI.
- [ ] Golden set human-reviewed; judge calibrated and agreement reported.
- [ ] ACL leakage is exactly zero across all adversarial suites.
- [ ] Red-team pass rates published per attack class.
- [ ] One-command deploy and destroy; budgets and alarms active; cost report written.
- [ ] Load-test and chaos reports published with warm and cold latency.
- [ ] ADRs, threat model, runbook, SLOs, decision log, architecture docs complete.
- [ ] README results table matches frozen reports.
- [ ] Interview pack written; you can explain every module and every failure without notes.

---

## 23. Rules that protect you (read before you start)

1. Do not skip the human review of the golden set and the judge calibration. Without them your metrics are not trustworthy.
2. Read every `docs/learn/*.md` note (in IMPLEMENT_ALL mode) and be able to rebuild the `(H)` modules on a whiteboard before interviews.
3. Check every metric in the README against a report file. Never claim a number you cannot regenerate.
4. State honestly which data is synthetic and which connectors are mocked.
5. Keep your free AWS credits for the end: build and test locally first, deploy in M6, record evidence promptly, destroy afterwards.
6. Apply for jobs once M1–M4 results exist. Do not wait for the last milestone.
