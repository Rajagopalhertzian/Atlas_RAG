# Production Build Plan: Secure Multimodal Enterprise RAG (Hybrid + Bounded Agentic)

*Companion to the Capstone Architecture Decisions. Written to be handed to Claude Code milestone by milestone, and to double as your interview and resume source. Market evidence reviewed Dec 2026 (job postings from EY, Citi, Siemens Energy, Synopsys, Workato-style retrieval roles and others).*

## 1. Which RAG to build: the answer

**Build a hybrid-retrieval RAG core with a bounded agentic layer on top.** Not naive RAG, not a free-roaming agent, not GraphRAG-first.

### Why this is what the market is asking for

Across current postings for RAG and agentic AI engineers, the same requirements repeat:

- **Hybrid retrieval** (dense + BM25/sparse), **reranking** with cross-encoders, **query rewriting**, **metadata filtering**, chunking strategy, and "multi-step or agentic retrieval".
- **Evaluation frameworks**: golden datasets, regression tests, groundedness, retrieval metrics, agent task success (RAGAS / G-Eval / rubric scoring are named in postings).
- **Observability**: tracing, latency, token usage, cost, retrieval diagnostics, dashboards (LangSmith / OpenTelemetry named).
- **Guardrails and safety**: prompt-injection prevention, output filtering, hallucination detection, least-privilege access, red-teaming hooks, responsible-AI controls.
- **Agent frameworks**: LangGraph (explicitly named by large enterprises), human-in-the-loop, routing, error handling, MCP tool wrappers for enterprise systems.
- **Judgment**: several postings explicitly ask you to "decide when to use agentic workflows vs deterministic pipelines" and to "evaluate GraphRAG, long-context vs retrieval, agentic RAG and recommend what is worth adopting". A project that shows measured trade-offs answers this directly.
- **Production engineering**: event-driven ingestion and re-indexing, containers/Kubernetes or serverless, cloud deployment, security, cost targets, latency targets.
- **Enterprise retrieval**: permission-aware access, structured + unstructured context, graph + vector + business logic (seen in platform roles).

### The design that satisfies all of it

- **Deterministic core pipeline** for the main question-answering path (testable, cheap, predictable).
- **LangGraph router** for flexibility: document search, validated read-only SQL, MCP/API tools, clarifying questions, escalation. Bounded by step, time and cost budgets, with human approval for writes.
- **Experiments, reported honestly**: GraphRAG-lite, contextual chunk prefixes, long-context vs retrieval, agentic vs deterministic. "I measured it and here is what I adopted and rejected" is the strongest senior-level signal.

## 2. What "production, not a toy" means: the checklist

Your project must be able to tick every line below, with evidence in the repo.

**Correctness and quality**

- [ ] Golden dataset of 200+ questions across modalities, versioned in the repo
- [ ] Retrieval, generation, SQL, agent and safety metrics with a baseline and trend history
- [ ] CI gate that blocks merges on quality regressions
- [ ] Experiment reports (chunking, rerank, parser, provider, agentic vs deterministic)

**Security and governance**

- [ ] Authentication (Cognito/JWT) and role-based authorisation
- [ ] Permission-aware retrieval with an adversarial test proving zero cross-user leakage
- [ ] Guardrails at input, retrieval, tool and output stages, each with tests
- [ ] Red-team suite (injection, exfiltration, PII, SQL abuse) with published pass rates
- [ ] Threat model, secrets management, least-privilege IAM, audit log

**Reliability and operations**

- [ ] Timeouts, retries with jitter, circuit breaker, provider fallback, idempotent ingestion, dead-letter queues
- [ ] Tracing for every request; dashboards for latency, tokens, cost, errors, quality
- [ ] Alarms and a runbook for the top failure modes
- [ ] Load test with published p50/p95 latency and cost per query
- [ ] Documented SLO targets and measured results

**Delivery**

- [ ] Infrastructure as code (Terraform or CDK), two environments, one-command deploy and destroy
- [ ] CI/CD with linting, type checks, unit/integration tests, evaluation gate, image build, deploy
- [ ] Dependency and vulnerability scanning
- [ ] Cost report and budgets

**Documentation and proof**

- [ ] Architecture diagram, ADRs for every major decision, API docs, README with quick start
- [ ] Live demo link or recorded demo, short video walkthrough
- [ ] One public write-up (blog or article) with the numbers

## 3. Scope, SLOs and non-goals

### Initial SLO targets (calibrate after your first measurements)

- Retrieval recall@5 on the golden set: baseline first, then improve by a stated margin
- Faithfulness (groundedness) score: target at or above your calibrated threshold, with citation accuracy near-perfect
- p95 end-to-end latency for a standard question: set a target (for example a few seconds with streaming for time-to-first-token), reported warm and cold
- ACL leakage: exactly zero across the adversarial suite
- Injection and PII red-team: pass-rate target stated and tracked
- Cost per 100 queries: stated and tracked per provider profile

### Non-goals (state them in the README; scoping is a senior skill)

- No custom model training, no multi-region active-active, no UI polish beyond a clean chat and admin view, no unbounded autonomous agents, no managed graph database.

## 4. Repository layout and ownership

```
core/interfaces/      LLMClient, Embedder, VectorStore, KeywordIndex,
                      GraphStore, DocumentParser, Rail, SqlExecutor
adapters/             groq, openai, anthropic, bedrock, ollama,
                      postgres, s3vectors, textract, transcribe
ingestion/            detect, parse, chunk, enrich, embed, index, versioning
retrieval/            query_rewrite, hybrid_search, acl_filter (H), fusion (H), rerank
rails/                pipeline (H), input, retrieval, tool, output
sql/                  schema_index, generator, validator (H), executor
orchestrator/         LangGraph router, state, budgets, approvals
tools/                MCP server: tickets, diagnostics
api/                  FastAPI app, auth, streaming, rate limits
eval/                 datasets, metrics (H), judge, runners, reports
observability/        tracing, metrics, cost ledger
infra/                Terraform, environments, budgets
docs/                 ADRs, threat model, runbook, diagrams
tests/                unit, integration, adversarial, load
```

**(H) = HANDWRITTEN by you.** Claude Code creates the interface, docstring and failing tests; you implement and defend these. Suggested handwritten set: `acl_filter`, `fusion`, `rails/pipeline`, `sql/validator`, `eval/metrics`, plus the router state design and retry/circuit-breaker logic. Everything else can be generated and reviewed.

## 5. Milestones

Timeline assumes about 10–12 hours per week. Each milestone has acceptance criteria. A milestone is done only when its evidence is in the repo.

### M0: Foundations (week 1)

**Tasks:** repo and layout, interfaces, config profiles (`dev-local`, `dev-cloud`, `aws`), docker-compose (Postgres + pgvector, LocalStack), CI (lint, types, tests), pre-commit, `CLAUDE.md`, ADR template, seed golden set (30 questions, two users with different permissions). **Acceptance:** `docker compose up` works; CI is green; one fake end-to-end call passes through every interface with stubs. **Resume line unlocked:** none yet; this is the base.

### M1: Ingestion and hybrid retrieval (weeks 2–4)

**Tasks:** parsers for Markdown, HTML, DOCX, PPTX, digital PDF; structure-aware parent-child chunking; metadata and ACL capture; embeddings; Postgres schema with pgvector HNSW and full-text index; hash-based incremental ingestion with tombstones; hybrid search with RRF; cross-encoder rerank; ACL pre-filter inside the query; grounded generation with verified citations; refusal on weak evidence. **Acceptance:** golden-set baseline recorded; recall@k and MRR reported; two chunking strategies compared; adversarial ACL suite shows zero leakage; re-ingesting an unchanged corpus re-embeds nothing. **Evidence:** eval report v1, ACL test output, ingestion report. **Resume line:** "Built a permission-aware hybrid RAG service (pgvector + full-text, RRF, cross-encoder rerank); improved recall@5 from X to Y; zero unauthorised-chunk leakage across N adversarial tests."

### M2: Evaluation platform (week 5)

**Tasks:** metric library (recall, precision, MRR, nDCG, faithfulness, relevance, citation accuracy, refusal correctness); LLM judge with rubric and a different model family; human-labelled calibration set (about 50); regression gate in CI (fast subset) and nightly full run; results history. **Acceptance:** a deliberate bad change (for example a broken chunker) fails CI; judge agreement with human labels reported. **Evidence:** screenshot or file of the failing CI run, calibration report. **Resume line:** "Designed an evaluation harness (retrieval + groundedness + safety) with a CI quality gate that blocks regressions; LLM judge calibrated against human labels."

### M3: Guardrails (weeks 6–7)

**Tasks:** rails pipeline (allow / modify / block with reason and logging); input rails (PII with Presidio, injection and jailbreak detection, scope); retrieval rails (relevance floor, trust level, instruction-in-chunk detection); output rails (citation verification, PII redaction, policy); optional Bedrock Guardrails and NeMo adapters; red-team suite of 50+ cases. **Acceptance:** published pass rates per attack class; each rail has unit tests and at least one adversarial test; latency overhead of rails measured. **Evidence:** red-team report, rails latency table, threat model v1. **Resume line:** "Implemented layered guardrails (input, retrieval, tool, output) with a 50+ case red-team suite; reduced successful injections from X% to Y% with Z ms overhead."

### M4: Agentic layer, SQL and tools (weeks 8–9)

**Tasks:** LangGraph router with typed state, budgets (steps, time, tokens) and checkpointing; text-to-SQL with schema retrieval, SQL parsing and allow-listing, read-only role, row and time limits; FastMCP server with read tools and one write tool behind approval and idempotency keys; human-in-the-loop interrupt; agent evaluation set (route accuracy, tool-argument accuracy, task success); comparison of agentic router vs deterministic pipeline on the same questions. **Acceptance:** malicious-SQL suite fully blocked; approval gate proven by test; agent vs deterministic comparison report with cost and latency. **Evidence:** agent eval report, SQL abuse test output. **Resume line:** "Built a bounded LangGraph router over document search, validated read-only SQL and MCP tools with human approval for writes; agent task success X%; evaluated agentic vs deterministic paths on cost, latency and accuracy."

### M5: Multimodal ingestion (weeks 10–11)

**Tasks:** text-layer detection and OCR escalation (Textract async via Step Functions); table chunks with header context; image and chart captioning with a vision model; audio transcription with timestamps; parser router that picks the cheapest parser clearing a quality threshold; parser comparison on 20–30 real pages; per-modality evaluation slices; quarantine path for failures. **Acceptance:** per-modality recall reported; scanned-PDF questions answered with page-level citations; cost per 1,000 pages reported. **Evidence:** parser comparison report, modality slice table. **Resume line:** "Built a multimodal, event-driven ingestion pipeline (OCR, tables, images, audio) with a cost-aware parser router; X% recall on scanned documents at $Y per 1,000 pages."

### M6: Cloud deployment and operations (weeks 12–13)

**Tasks:** Terraform for S3, SQS and DLQ, Step Functions, Lambda, Aurora Serverless v2 (minimum capacity zero, hard maximum), DynamoDB, Cognito, API entry with streaming; GitHub Actions with OIDC deploy; two environments; budgets and alarms; CloudWatch dashboards and LLM tracing; load test; chaos tests (provider outage, DB cold start, poison documents); runbook; teardown script. Rehearse the whole deploy on LocalStack first. **Acceptance:** one-command deploy and destroy; load-test results with p50/p95 cold and warm; provider-outage test shows graceful fallback; cost report matches budget. **Evidence:** dashboard screenshots, load-test report, runbook, cost report. **Resume line:** "Deployed to serverless AWS with Terraform and CI/CD; p95 latency X s warm, Y s cold; sustained Z concurrent users; $W per 1,000 queries; automated fallback across LLM providers."

### M7: Experiments and write-up (week 14)

**Tasks:** graph-lite experiment (nodes/edges in Postgres, multi-hop questions); contextual-prefix chunking experiment; long-context vs retrieval comparison; provider comparison (quality, cost, latency); final README, architecture diagram, ADR index, demo video, public article. **Acceptance:** each experiment has a decision recorded (adopt or reject) with numbers. **Resume line:** "Evaluated GraphRAG, contextual chunking and long-context alternatives against a hybrid baseline; adopted X, rejected Y based on measured results."

## 6. How the project maps to what interviewers test

- **RAG depth:** M1, M5 (chunking choices, hybrid retrieval, reranking, parsing trade-offs).
- **Evaluation maturity:** M2, M4, M7 (golden sets, judge calibration, regression gates, experiments).
- **Security thinking:** M1 (ACLs), M3 (rails), M4 (SQL and tool control), threat model.
- **Agent judgment:** M4 (router, budgets, approvals, agentic vs deterministic).
- **Backend and cloud engineering:** M1, M6 (idempotent ingestion, queues, IaC, CI/CD, cost, load testing).
- **Operational ownership:** M6 (SLOs, alarms, runbook, chaos tests).
- **Leadership signals:** ADRs, design docs, experiment reports, public write-up.

### Event-driven ingestion talking point

Some postings mention Kafka for re-indexing. Your design uses S3 events, SQS and Step Functions. Be ready to explain why that fits a serverless, low-volume deployment and when you would move to Kafka or MSK (very high throughput, replay, multiple consumers, ordering guarantees).

## 7. Working with Claude Code (operating procedure)

1. **Keep `CLAUDE.md` short and current** (under about 200 lines): architecture rules, handwritten modules, commands, "never touch real AWS".
2. **One milestone per session.** Start in plan mode, read the plan, correct it, then execute one task at a time.
3. **Prompt template per task:** "Read CLAUDE.md and the Architecture Decisions doc. Task: \<one thing>. Constraints: \<interfaces to use, files allowed>. Definition of done: \<tests and metric>. Do not implement HANDWRITTEN modules; create tests only."
4. **Tests first:** ask for failing tests, then implement (yourself for handwritten modules).
5. **Review every diff.** Run the 60-second rule: if you cannot explain it, rewrite it.
6. **Use it as an adversary:** ask it to attack your rails, ACL filter and SQL validator, and to review your threat model.
7. **Commit per task** with a message that states the metric or test that justifies it; clear the session between unrelated tasks.
8. **Cloud safety:** develop against LocalStack; you run `terraform plan` and `apply` yourself after reading the plan.
9. **Decision log:** after every task, add a dated line (tried, failed, changed, metric before and after). This is your interview story bank.

## 8. Packaging for resume and interviews

### Artifacts to produce

- One-page architecture diagram and ADR index
- Eval report with charts (baseline vs final, per modality)
- Red-team report and threat model
- Load-test and cost report
- 3–5 minute demo video and live or recorded demo link
- Public article: for example "What I learned building permission-aware RAG on serverless AWS"
- Repo README with a "Results" table at the top

### Resume structure (2–3 bullets, metrics first)

Project headline: *Secure Multimodal Enterprise RAG Platform (Python, FastAPI, LangGraph, pgvector, AWS serverless)*. Use the milestone resume lines above, filled with your real numbers. Never list a metric you cannot reproduce from the repo.

### Honest scoping statements to prepare

- Which data was synthetic or public and how it mirrors enterprise data.
- Which connectors are mocked and how you would harden them.
- What you would change at 100x scale (managed vector engine, Kafka, multi-tenant isolation, dedicated GPU endpoints).

## 9. Risks and mitigations

- **Scope creep:** the cut list is audio → graph-lite → images → NeMo adapter → alternate stores. Never cut hybrid retrieval, ACLs, evaluation, guardrails or deployment.
- **Cloud credits and time window:** the free plan runs for a limited window; build and test locally first, deploy late, record evidence promptly, and keep a destroy script and budget alarms.
- **8GB machine:** use hosted LLM and embedding APIs, small local models only for experiments, Docker for Postgres and LocalStack, and no heavy OCR stacks locally (use Textract or a small parser).
- **Understanding gap from AI-generated code:** handwritten modules, the 60-second rule, decision log, weekly out-loud explanations.
- **Metric theatre:** judge calibration, human-labelled subset, deterministic checks for safety and citations.
- **Provider/API changes:** adapters, pinned versions, contract tests, fallback chain.

## 10. Week-by-week summary

- **Week 1:** M0
- **Weeks 2–4:** M1
- **Week 5:** M2
- **Weeks 6–7:** M3
- **Weeks 8–9:** M4
- **Weeks 10–11:** M5
- **Weeks 12–13:** M6
- **Week 14:** M7, polish, demo, write-up, start applying with the M1–M4 results as soon as they exist (do not wait for the end)

## 11. Open decisions (answer as you go; record each as an ADR)

- AWS account status and region (credits eligibility, model and Textract availability).
- Primary generation provider per profile and the judge model (different family).
- Reranker: hosted rerank model vs small cross-encoder in a container.
- UI: Streamlit vs a small React app.
- Which synthetic or public corpus to use (policies, wiki pages, ticket exports) and how to create permission groups for it.
- Tracing tool: LangSmith, Langfuse or OpenTelemetry-only.

## 12. Definition of done for the whole project

The project is finished when a stranger can clone the repo, deploy with one command, ask permission-sensitive questions across all content types, see traces and costs, run the evaluation suite, and read the numbers in the README, and when you can explain every architectural decision and every failure you hit along the way without notes.
