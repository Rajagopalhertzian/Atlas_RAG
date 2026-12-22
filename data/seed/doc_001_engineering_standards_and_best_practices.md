# Acme Engineering Standards

## Overview

This document outlines the engineering standards and best practices for all software development at Acme Corporation.

## Technology Stack

### Backend
- **Primary**: Python 3.12+, FastAPI, PostgreSQL 16, Redis
- **Message Queue**: RabbitMQ / AWS SQS
- **Search**: Elasticsearch / PostgreSQL FTS
- **Vector DB**: pgvector

### Frontend
- **Framework**: React 18+, TypeScript
- **State Management**: Zustand / React Query
- **Styling**: Tailwind CSS
- **Testing**: Vitest, Playwright

### Infrastructure
- **Containerization**: Docker, Docker Compose
- **Orchestration**: Kubernetes (EKS)
- **CI/CD**: GitHub Actions
- **Monitoring**: Prometheus, Grafana, OpenTelemetry
- **Logging**: Structured JSON logs, Loki

## Code Quality

### Linting & Formatting
- **Python**: Ruff (lint), Ruff format (format), mypy (types)
- **TypeScript**: ESLint, Prettier, tsc
- **Pre-commit**: All checks must pass

### Testing
- **Unit Tests**: Minimum 80% coverage
- **Integration Tests**: All API endpoints
- **Contract Tests**: API schemas
- **E2E Tests**: Critical user flows

### Code Review
- All changes require PR review
- Minimum 1 approval from code owner
- CI must pass before merge

## Architecture Principles

### API Design
- RESTful with JSON
- OpenAPI 3.1 specification
- Versioned APIs (/v1/, /v2/)
- Consistent error responses

### Database
- Migrations via Alembic
- Soft deletes preferred
- Indexes for query performance
- Row-level security for multi-tenancy

### Security
- JWT authentication (RS256)
- RBAC with fine-grained permissions
- Audit logging for all mutations
- Secrets in vault, never in code

## Development Workflow

### Branching
- `main` - production ready
- `develop` - integration branch
- `feature/*` - feature branches
- `hotfix/*` - urgent fixes

### Commits
- Conventional commits format
- Atomic commits
- Descriptive messages

### Releases
- Semantic versioning
- Automated changelog
- Canary deployments
