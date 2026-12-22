# Acme Product Roadmap - Q1 2024

## Vision

Empower every team to build intelligent applications with secure, scalable RAG.

## Themes

### 1. Enterprise Readiness
- Multi-tenancy with strict isolation
- Advanced RBAC and ABAC
- Audit logging and compliance reports
- SSO/SAML/OIDC integration

### 2. Retrieval Excellence
- Hybrid search (dense + keyword + rerank)
- Query rewriting and expansion
- Parent-child chunking with context
- Citation verification

### 3. Developer Experience
- Comprehensive API with OpenAPI spec
- SDKs for Python, TypeScript, Go
- Local development with Docker Compose
- Extensible parser/plugin architecture

### 4. Operational Excellence
- Full observability (metrics, logs, traces)
- Cost tracking and optimization
- Automated evaluation pipelines
- Chaos engineering readiness

## Epics

### EPIC-101: Multi-Tenant Foundation
**Target**: Jan 15
- Tenant CRUD API
- Row-level security policies
- Quota enforcement
- Cross-tenant isolation tests

### EPIC-102: Hybrid Retrieval Pipeline
**Target**: Jan 31
- pgvector + PostgreSQL FTS
- RRF fusion with stable ordering
- Cross-encoder reranking
- ACL filtering at retrieval time

### EPIC-103: Guardrails Framework
**Target**: Feb 15
- Input rails (size, PII, injection)
- Retrieval rails (relevance, trust)
- Tool rails (allow-list, approval)
- Output rails (citations, PII redaction)

### EPIC-104: Agentic Orchestrator
**Target**: Feb 28
- LangGraph router with budgets
- SQL generation + validation
- MCP tool integration
- Human approval for writes

### EPIC-105: Evaluation Platform
**Target**: Mar 15
- Golden dataset (120+ items)
- LLM judge with rubric
- Recall@k, MRR, nDCG metrics
- CI gate with thresholds

### EPIC-106: Multimodal Ingestion
**Target**: Mar 31
- PDF parsing (digital + scanned)
- Table extraction (Markdown/JSON)
- Image captioning
- Audio transcription

## Key Metrics

| Metric | Current | Target Q1 |
|--------|---------|-----------|
| Recall@5 | - | > 0.85 |
| MRR | - | > 0.75 |
| ACL Leakage | - | 0 |
| p95 Latency | - | < 2s |
| Cost/1k queries | - | < $0.50 |

## Risks

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| pgvector scaling | Medium | High | Test with 1M+ vectors early |
| Cross-encoder latency | High | Medium | Batch reranking, caching |
| Multi-tenant isolation bugs | Low | Critical | Adversarial tests from day 1 |
| LLM provider reliability | Medium | Medium | Fallback chains, circuit breakers |

## Dependencies

- PostgreSQL 16 with pgvector 0.7+
- LocalStack for AWS services
- Groq/OpenAI/Ollama for LLMs
- Sentence Transformers for embeddings
