# AtlasRAG

Secure Multimodal Enterprise RAG Platform with Bounded Agentic Layer.

## Features

- **Hybrid Retrieval**: pgvector + PostgreSQL FTS with RRF fusion and cross-encoder reranking
- **Multi-Tenancy**: Strict isolation with Row-Level Security, per-tenant quotas, and ACL filtering
- **Guardrails**: Layered input/retrieval/tool/output rails with PII detection, injection prevention, citation verification
- **Agentic Layer**: LangGraph router with step/time/token budgets, validated SQL, MCP tools with human approval
- **Evaluation**: Golden datasets, LLM judge, recall@k/MRR/nDCG metrics with CI gates
- **AWS Deployment**: Terraform modules for serverless deployment with Cognito, Aurora, Lambda, Step Functions

## Quick Start

```bash
# Install dependencies
make install

# Start infrastructure (PostgreSQL + LocalStack)
make up

# Run migrations
make migrate-up

# Generate seed corpus
make seed

# Mint a dev token
make dev-token USER=alice

# Start API server
make run
```

## Development

```bash
# Run tests
make test

# Run linting
make lint

# Type checking
make typecheck

# Run evaluation smoke test
make eval-smoke
```

## Architecture

See [MASTER_BUILD_SPEC.md](docs/MASTER_BUILD_SPEC.md) for full specification.

## License

MIT