#!/usr/bin/env python3
"""Generate the Acme seed corpus for AtlasRAG.

This script creates a deterministic set of test documents covering various
document types and topics for evaluation and testing.
"""

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from atlasrag.core.models import DocumentStatus

# Seed corpus - deterministic documents for testing
SEED_DOCUMENTS = [
    {
        "tenant_id": "acme",
        "source": "seed",
        "uri": "seed://acme/employee_handbook.md",
        "title": "Acme Employee Handbook",
        "mime": "text/markdown",
        "content": """# Acme Corporation Employee Handbook

## Welcome to Acme

Welcome to Acme Corporation! We're excited to have you on board. This handbook provides an overview of our policies, benefits, and expectations.

## Company Overview

Acme Corporation is a leading provider of innovative solutions for the modern workplace. Founded in 2010, we've grown from a small startup to a global enterprise with over 5,000 employees across 20 countries.

## Employment Policies

### Equal Opportunity
Acme is an equal opportunity employer. We celebrate diversity and are committed to creating an inclusive environment for all employees.

### Code of Conduct
All employees are expected to conduct themselves professionally and ethically. This includes:
- Treating colleagues with respect
- Protecting confidential information
- Following all applicable laws and regulations
- Avoiding conflicts of interest

### Remote Work Policy
Acme supports flexible work arrangements. Employees may work remotely up to 3 days per week with manager approval.

## Benefits

### Health Insurance
Comprehensive medical, dental, and vision coverage for employees and dependents.

### Retirement
401(k) matching up to 6% of salary.

### Time Off
- 15 days PTO per year
- 10 company holidays
- Parental leave: 12 weeks paid

## Security

### Data Protection
All employees must complete annual security training. Customer data must be encrypted at rest and in transit.

### Access Control
Access to systems is granted on a need-to-know basis. Multi-factor authentication is required for all external access.

## Performance

### Reviews
Annual performance reviews conducted in Q1. Promotions based on merit and business need.

### Learning
$2,000 annual learning budget per employee for courses, conferences, and certifications.
""",
        "acl_principals": ["public", "role:employee", "role:hr"],
        "metadata": {"department": "HR", "version": "2024.1"},
    },
    {
        "tenant_id": "acme",
        "source": "seed",
        "uri": "seed://acme/engineering_standards.md",
        "title": "Engineering Standards and Best Practices",
        "mime": "text/markdown",
        "content": """# Acme Engineering Standards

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
""",
        "acl_principals": ["public", "role:engineer", "role:tech-lead"],
        "metadata": {"department": "Engineering", "version": "2024.2"},
    },
    {
        "tenant_id": "acme",
        "source": "seed",
        "uri": "seed://acme/security_policy.md",
        "title": "Acme Information Security Policy",
        "mime": "text/markdown",
        "content": """# Acme Information Security Policy

## Purpose

This policy establishes the framework for protecting Acme's information assets and ensuring compliance with regulatory requirements.

## Scope

Applies to all employees, contractors, and third parties with access to Acme information systems.

## Data Classification

### Public
Information approved for public release (marketing materials, public docs).

### Internal
Internal business information not for external disclosure (handbooks, policies).

### Confidential
Sensitive business information (financials, customer data, roadmaps).

### Restricted
Highly sensitive information (PII, credentials, encryption keys, legal matters).

## Access Control

### Principle of Least Privilege
Access granted on need-to-know basis. Regular access reviews quarterly.

### Authentication
- MFA required for all external access
- Password policy: 12+ chars, rotated annually
- Service accounts use short-lived tokens

### Authorization
- Role-based access control (RBAC)
- Attribute-based access control (ABAC) for data
- Just-in-time access for elevated privileges

## Data Protection

### Encryption
- **At Rest**: AES-256 for all databases and file storage
- **In Transit**: TLS 1.3 minimum
- **Key Management**: AWS KMS / HashiCorp Vault

### Data Retention
- Customer data: 7 years after contract end
- Logs: 1 year hot, 7 years cold
- Backups: 30 days incremental, 1 year annual

### Data Loss Prevention
- DLP policies on email and cloud storage
- No PII in logs or non-production environments
- Automated scanning for secrets in code

## Incident Response

### Classification
- **SEV-1**: Active breach, customer data exposed
- **SEV-2**: Vulnerability with exploit potential
- **SEV-3**: Policy violation, no immediate threat

### Response Process
1. Detect & Alert
2. Triage & Classify
3. Contain & Eradicate
4. Recover & Restore
5. Post-Incident Review

### Notification
- SEV-1: CISO, Legal, CEO within 1 hour
- Customers: Within 24 hours if data affected
- Regulators: Per GDPR/CCPA requirements

## Compliance

### Standards
- SOC 2 Type II
- ISO 27001
- GDPR
- CCPA

### Audits
- Annual third-party penetration test
- Quarterly internal vulnerability scans
- Continuous compliance monitoring

## Training

### Mandatory
- Annual security awareness (all employees)
- Secure coding (engineers)
- Incident response (on-call)

### Specialized
- Privacy engineering (product)
- Threat modeling (architects)
""",
        "acl_principals": ["role:security", "role:admin", "role:legal"],
        "metadata": {"department": "Security", "classification": "confidential", "version": "2024.1"},
    },
    {
        "tenant_id": "acme",
        "source": "seed",
        "uri": "seed://acme/api_documentation.md",
        "title": "Acme Platform API Documentation",
        "mime": "text/markdown",
        "content": """# Acme Platform API Reference

## Base URL

```
Production:  https://api.acme.com/v1
Staging:     https://api-staging.acme.com/v1
Development: http://localhost:8000/v1
```

## Authentication

All API requests require a Bearer token in the Authorization header:

```
Authorization: Bearer <access_token>
```

Tokens are obtained via OAuth 2.0 or JWT issued by Acme Auth Service.

## Rate Limits

| Tier | Requests/Minute | Requests/Day |
|------|-----------------|--------------|
| Free | 10 | 1,000 |
| Pro | 300 | 500,000 |
| Enterprise | 1,000 | Unlimited |

Exceeding limits returns HTTP 429 with Retry-After header.

## Endpoints

### Documents

#### Upload Document
```
POST /v1/documents
Content-Type: multipart/form-data

Fields:
- file: (binary) Document file
- acl_principals: (string) JSON array of principals
- metadata: (string) JSON object
```

Response: 201 Created with document object.

#### List Documents
```
GET /v1/documents?limit=100&offset=0&status=indexed
```

Response: 200 OK with paginated document list.

#### Get Document
```
GET /v1/documents/{document_id}
```

Response: 200 OK with document details.

#### Delete Document
```
DELETE /v1/documents/{document_id}
```

Response: 204 No Content.

### Chat

#### Send Message (Streaming)
```
POST /v1/chat
Content-Type: application/json

{
  "message": "What is the remote work policy?",
  "session_id": "optional-uuid",
  "stream": true
}
```

Response: Server-Sent Events stream with chunks:
```
data: {"type": "token", "content": "Based on the handbook, "}
data: {"type": "token", "content": "employees may work remotely "}
data: {"type": "citation", "citations": [...]}
data: {"type": "done", "session_id": "uuid"}
```

#### Send Message (Non-Streaming)
```
POST /v1/chat
Content-Type: application/json

{
  "message": "What is the remote work policy?",
  "stream": false
}
```

Response: 200 OK with complete answer and citations.

### Tenants

#### Create Tenant
```
POST /v1/tenants
Content-Type: application/json

{
  "id": "acme",
  "name": "Acme Corp",
  "display_name": "Acme Corporation",
  "tier": "pro"
}
```

#### Get Tenant
```
GET /v1/tenants/{tenant_id}
```

#### Update Tenant
```
PATCH /v1/tenants/{tenant_id}
```

#### List Tenants
```
GET /v1/tenants?limit=100&offset=0
```

### Health

#### Liveness
```
GET /healthz
```
Response: 200 OK { "status": "healthy" }

#### Readiness
```
GET /readyz
```
Response: 200 OK { "status": "ready", "checks": {...} }

## Error Responses

All errors follow RFC 7807 Problem Details:

```json
{
  "type": "https://api.acme.com/errors/validation-error",
  "title": "Validation Error",
  "status": 400,
  "detail": "Invalid request body",
  "instance": "/v1/documents",
  "errors": [
    { "field": "file", "message": "File is required" }
  ]
}
```

## Webhooks

### Document Indexed
```json
{
  "event": "document.indexed",
  "timestamp": "2024-01-15T10:30:00Z",
  "tenant_id": "acme",
  "data": {
    "document_id": "uuid",
    "status": "indexed",
    "chunks": 42
  }
}
```

### Ingestion Failed
```json
{
  "event": "ingestion.failed",
  "timestamp": "2024-01-15T10:30:00Z",
  "tenant_id": "acme",
  "data": {
    "document_id": "uuid",
    "error": "Unsupported file format",
    "stage": "parse"
  }
}
```
""",
        "acl_principals": ["public", "role:developer", "role:api-user"],
        "metadata": {"department": "Engineering", "version": "2024.3"},
    },
    {
        "tenant_id": "acme",
        "source": "seed",
        "uri": "seed://acme/incident_response_runbook.md",
        "title": "Incident Response Runbook",
        "mime": "text/markdown",
        "content": """# Incident Response Runbook

## Overview

This runbook provides step-by-step procedures for responding to security and operational incidents at Acme.

## Severity Levels

| Level | Definition | Response Time | Escalation |
|-------|------------|---------------|------------|
| SEV-1 | Customer-facing outage, data breach | 15 min | CTO, CISO, Legal |
| SEV-2 | Degraded performance, partial outage | 30 min | Engineering Lead |
| SEV-3 | Minor issue, workaround exists | 2 hours | On-call Engineer |

## SEV-1: Data Breach Response

### Immediate Actions (0-15 min)

1. **Acknowledge Alert**
   - Page on-call security engineer
   - Create incident channel (#incident-YYYYMMDD-XXX)
   - Assign Incident Commander

2. **Contain**
   - Identify affected systems
   - Isolate compromised accounts/systems
   - Preserve evidence (snapshots, logs)

3. **Assess**
   - Determine data exposed
   - Identify attack vector
   - Estimate number of affected customers

### Short-term Actions (15 min - 4 hours)

4. **Notify Leadership**
   - CISO briefs CEO/Legal
   - Prepare customer notification draft
   - Engage external IR firm if needed

5. **Investigate**
   - Forensic analysis of affected systems
   - Review access logs
   - Identify root cause

6. **Remediate**
   - Patch vulnerabilities
   - Rotate compromised credentials
   - Deploy additional monitoring

### Long-term Actions (4 hours - 7 days)

7. **Customer Notification**
   - Send breach notification per GDPR/CCPA
   - Provide credit monitoring if PII exposed
   - Update status page

8. **Post-Incident Review**
   - Root cause analysis (5 Whys)
   - Action items with owners and deadlines
   - Update runbooks and defenses

## SEV-2: Service Degradation

### Common Scenarios

#### Database Performance
1. Check pg_stat_activity for long queries
2. Identify missing indexes
3. Consider read replica promotion
4. Scale up read pool

#### High Error Rate
1. Check error logs for patterns
2. Check recent deployments
3. Rollback if deployment-related
4. Add circuit breakers

#### Queue Backlog
1. Check consumer health
2. Scale consumers horizontally
3. Check for poison messages
4. Increase visibility timeout

## Communication Templates

### Internal Slack
```
🚨 INCIDENT DECLARED: SEV-{1|2|3}
Title: {brief description}
Commander: @{user}
Channel: #{incident-channel}
Started: {timestamp}
Impact: {customer-facing? data?}
```

### Customer Status Page
```
Title: {Service} Degradation
Status: Investigating | Identified | Monitoring | Resolved
Message: We are investigating reports of {issue}. {Workaround if any}.
Next Update: {time}
```

## Contacts

| Role | Primary | Backup |
|------|---------|--------|
| Incident Commander | Security Lead | Engineering Lead |
| Communications | VP Engineering | CTO |
| Legal | General Counsel | Outside Counsel |
| Customer Success | CS Director | CS Manager |

## Tools

- **Alerting**: PagerDuty
- **Chat**: Slack (#incidents)
- **Docs**: Confluence (runbooks)
- **Status**: status.acme.com
- **Logs**: Loki/Grafana
- **Traces**: Jaeger
- **Metrics**: Prometheus/Grafana
""",
        "acl_principals": ["role:security", "role:oncall", "role:engineering-lead"],
        "metadata": {"department": "Security", "classification": "restricted", "version": "2024.1"},
    },
    {
        "tenant_id": "acme",
        "source": "seed",
        "uri": "seed://acme/product_roadmap_q1.md",
        "title": "Product Roadmap Q1 2024",
        "mime": "text/markdown",
        "content": """# Acme Product Roadmap - Q1 2024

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
""",
        "acl_principals": ["role:product", "role:engineering-lead", "role:exec"],
        "metadata": {"department": "Product", "classification": "confidential", "quarter": "Q1-2024"},
    },
    {
        "tenant_id": "acme",
        "source": "seed",
        "uri": "seed://acme/onboarding_checklist.md",
        "title": "New Employee Onboarding Checklist",
        "mime": "text/markdown",
        "content": """# New Employee Onboarding Checklist

## Pre-Start (Before Day 1)

### IT Setup
- [ ] Laptop ordered and configured
- [ ] Email account created
- [ ] Slack workspace invite sent
- [ ] GitHub organization access granted
- [ ] 1Password vault created
- [ ] VPN access configured

### Access Provisioning
- [ ] AWS console access (role-based)
- [ ] Kubernetes cluster access
- [ ] Database read access (staging)
- [ ] Monitoring dashboards (Grafana)
- [ ] Incident response pager (if applicable)

### Documentation
- [ ] Employee handbook shared
- [ ] Engineering standards shared
- [ ] Security policy acknowledged
- [ ] Team wiki pages bookmarked

## Day 1: Orientation

### Morning (9:00 - 12:00)
- [ ] Welcome meeting with manager
- [ ] Office/remote setup walkthrough
- [ ] HR onboarding (benefits, policies)
- [ ] Security training (30 min video)
- [ ] Laptop setup and verification

### Afternoon (1:00 - 5:00)
- [ ] Team introductions
- [ ] Buddy assignment
- [ ] Development environment setup
- [ ] First commit: "Hello World" to team repo
- [ ] Calendar setup (team meetings, 1:1s)

## Week 1: Foundation

### Technical
- [ ] Complete dev environment setup
- [ ] Run full test suite locally
- [ ] Deploy to staging environment
- [ ] Review architecture docs
- [ ] Shadow on-call engineer (if applicable)

### Process
- [ ] Attend sprint planning
- [ ] Attend daily standups
- [ ] Review PR review guidelines
- [ ] Learn incident response process
- [ ] Complete code review for 2 PRs

### Social
- [ ] Coffee chats with 3 team members
- [ ] Join team lunch/coffee
- [ ] Attend company all-hands (if scheduled)

## Month 1: Contribution

### Technical Milestones
- [ ] First independent PR merged
- [ ] First bug fix deployed to production
- [ ] Complete onboarding project (assigned by manager)
- [ ] Present learnings to team

### Knowledge
- [ ] Deep dive into 2 core systems
- [ ] Understand data flow end-to-end
- [ ] Know how to debug production issues
- [ ] Familiar with on-call runbooks

### Process
- [ ] Lead a sprint ceremony
- [ ] Write/update documentation
- [ ] Participate in incident retrospective
- [ ] Complete 30-day check-in with manager

## Role-Specific Additions

### Software Engineer
- [ ] Contribute to core library
- [ ] Add integration test
- [ ] Optimize a slow query

### Platform Engineer
- [ ] Deploy a service to staging
- [ ] Update Terraform module
- [ ] Improve CI/CD pipeline

### Security Engineer
- [ ] Run SAST/DAST scan
- [ ] Review threat model
- [ ] Update security policy

### Product Manager
- [ ] Review 5 customer interviews
- [ ] Write PRD for small feature
- [ ] Attend sales call

## Resources

### Key Links
- Team Wiki: https://wiki.acme.com/teams/{team}
- Architecture: https://wiki.acme.com/architecture
- Runbooks: https://wiki.acme.com/runbooks
- API Docs: https://api-docs.acme.com

### Key People
- Manager: {manager}
- Buddy: {buddy}
- Tech Lead: {tech_lead}
- HR Partner: {hr_partner}

### Slack Channels
- #team-{team} - Team discussion
- #engineering - All engineering
- #random - Social
- #incidents - Incident response
- #deployments - Deploy notifications
""",
        "acl_principals": ["public", "role:employee", "role:manager", "role:hr"],
        "metadata": {"department": "HR", "version": "2024.1"},
    },
    {
        "tenant_id": "acme",
        "source": "seed",
        "uri": "seed://acme/vpc_architecture.md",
        "title": "AWS VPC Architecture",
        "mime": "text/markdown",
        "content": """# Acme AWS VPC Architecture

## Overview

This document describes the network architecture for Acme's AWS deployment.

## VPC Design

### Main VPC (Production)
- **CIDR**: 10.0.0.0/16
- **Region**: us-east-1
- **AZs**: us-east-1a, us-east-1b, us-east-1c

### Subnets

| Name | CIDR | AZ | Type | Purpose |
|------|------|-----|------|---------|
| public-1a | 10.0.0.0/20 | us-east-1a | Public | ALB, NAT Gateway |
| public-1b | 10.0.16.0/20 | us-east-1b | Public | ALB, NAT Gateway |
| public-1c | 10.0.32.0/20 | us-east-1c | Public | ALB, NAT Gateway |
| private-app-1a | 10.0.64.0/19 | us-east-1a | Private | Application (ECS/EKS) |
| private-app-1b | 10.0.96.0/19 | us-east-1b | Private | Application (ECS/EKS) |
| private-app-1c | 10.0.128.0/19 | us-east-1c | Private | Application (ECS/EKS) |
| private-data-1a | 10.0.160.0/19 | us-east-1a | Private | RDS, ElastiCache |
| private-data-1b | 10.0.192.0/19 | us-east-1b | Private | RDS, ElastiCache |
| private-data-1c | 10.0.224.0/19 | us-east-1c | Private | RDS, ElastiCache |

## Connectivity

### Internet Access
- **Ingress**: Application Load Balancer in public subnets
- **Egress**: NAT Gateways in public subnets (one per AZ)

### VPC Endpoints (Gateway)
- S3: com.amazonaws.us-east-1.s3
- DynamoDB: com.amazonaws.us-east-1.dynamodb

### VPC Endpoints (Interface)
- ECR: com.amazonaws.us-east-1.ecr.api
- ECR DKR: com.amazonaws.us-east-1.ecr.dkr
- CloudWatch: com.amazonaws.us-east-1.logs
- CloudWatch Metrics: com.amazonaws.us-east-1.monitoring
- X-Ray: com.amazonaws.us-east-1.xray
- Secrets Manager: com.amazonaws.us-east-1.secretsmanager
- KMS: com.amazonaws.us-east-1.kms
- SQS: com.amazonaws.us-east-1.sqs
- Step Functions: com.amazonaws.us-east-1.states

### Peering
- **Shared Services VPC**: 10.1.0.0/16 (Security, DNS, Monitoring)
- **Data Lake VPC**: 10.2.0.0/16 (Analytics, ML)

## Security

### Network ACLs
- **Public Subnets**: Allow HTTP/HTTPS in, ephemeral ports out
- **Private App**: Allow from ALB SG, deny all else
- **Private Data**: Allow from App SG on specific ports (5432, 6379)

### Security Groups

#### ALB SG
- Inbound: 443 from 0.0.0.0/0
- Outbound: 443 to App SG

#### App SG
- Inbound: 443 from ALB SG, 8080 from App SG (service mesh)
- Outbound: 443 to Data SG, 443 to VPC Endpoints, 53 to VPC DNS

#### Data SG
- Inbound: 5432 from App SG, 6379 from App SG
- Outbound: None

### Flow Logs
- Enabled for all subnets
- Destination: CloudWatch Logs + S3 (90 day retention)
- Filter: REJECT traffic for security analysis

## DNS

### Private Hosted Zones
- `internal.acme.com` - Internal services
- `data.acme.com` - Database endpoints
- `cache.acme.com` - Redis endpoints

### Resolver Rules
- Forward `corp.acme.com` to on-prem AD (via Direct Connect)
- Forward `aws.acme.com` to Route 53 Resolver

## Monitoring

### VPC Flow Logs Analysis
- Athena queries on S3 exports
- Alert on: REJECT to data subnets, unusual port access

### Network Metrics
- NAT Gateway bytes/packets
- ALB target response time
- VPC Endpoint latency

## Disaster Recovery

### Backup VPC (us-west-2)
- Identical CIDR structure
- Pilot light: NAT GWs, VPC Endpoints
- RDS cross-region replica
- S3 cross-region replication

### Failover Procedure
1. Promote RDS replica
2. Update Route 53 health checks
3. Scale ASG in backup region
4. Validate application health
""",
        "acl_principals": ["role:platform", "role:security", "role:devops"],
        "metadata": {"department": "Platform", "cloud": "aws", "region": "us-east-1", "version": "2024.1"},
    },
    {
        "tenant_id": "acme",
        "source": "seed",
        "uri": "seed://acme/database_schema.md",
        "title": "Database Schema Reference",
        "mime": "text/markdown",
        "content": """# Acme Database Schema Reference

## Overview

PostgreSQL 16 schema for the AtlasRAG platform with pgvector extension.

## Extensions

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS btree_gin;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
```

## Core Tables

### tenants
```sql
CREATE TABLE tenants (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    display_name TEXT NOT NULL,
    tier TEXT NOT NULL DEFAULT 'free',
    status TEXT NOT NULL DEFAULT 'active',
    settings JSONB NOT NULL DEFAULT '{}',
    quotas JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at TIMESTAMPTZ
);

-- RLS
ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON tenants
    USING (id = current_setting('app.current_tenant', true));
```

### documents
```sql
CREATE TABLE documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    source TEXT,
    uri TEXT,
    title TEXT,
    mime TEXT,
    content_hash TEXT NOT NULL,
    version INT NOT NULL DEFAULT 1,
    is_current BOOLEAN NOT NULL DEFAULT TRUE,
    acl_principals TEXT[] NOT NULL DEFAULT '{}',
    parser_used TEXT,
    parse_confidence REAL,
    status TEXT NOT NULL DEFAULT 'pending',
    error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at TIMESTAMPTZ,

    UNIQUE (tenant_id, content_hash, version)
);

-- Indexes
CREATE INDEX idx_documents_tenant ON documents(tenant_id);
CREATE INDEX idx_documents_hash ON documents(tenant_id, content_hash);
CREATE INDEX idx_documents_status ON documents(tenant_id, status) WHERE is_current;
CREATE INDEX idx_documents_acl ON documents USING GIN (acl_principals);

-- RLS
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
CREATE POLICY doc_tenant_isolation ON documents
    USING (tenant_id = current_setting('app.current_tenant', true));
CREATE POLICY doc_acl_check ON documents
    USING (
        acl_principals = '{}' OR
        acl_principals && string_to_array(current_setting('app.current_principals', true), ',')
    );
```

### chunks
```sql
CREATE TABLE chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES documents(id),
    doc_version INT NOT NULL,
    parent_id UUID REFERENCES chunks(id),
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    chunk_type TEXT NOT NULL,
    text TEXT NOT NULL,
    section_path TEXT,
    page INT,
    t_start REAL,
    t_end REAL,
    token_count INT,
    metadata JSONB NOT NULL DEFAULT '{}',
    acl_principals TEXT[] NOT NULL DEFAULT '{}',
    embedding VECTOR(384),
    is_current BOOLEAN NOT NULL DEFAULT TRUE,
    deleted_at TIMESTAMPTZ,

    -- For parent-child queries
    CONSTRAINT valid_parent CHECK (parent_id IS NULL OR parent_id != id)
);

-- Indexes
CREATE INDEX idx_chunks_tenant ON chunks(tenant_id);
CREATE INDEX idx_chunks_document ON chunks(document_id, doc_version) WHERE is_current;
CREATE INDEX idx_chunks_parent ON chunks(parent_id) WHERE is_current;
CREATE INDEX idx_chunks_acl ON chunks USING GIN (acl_principals);
CREATE INDEX idx_chunks_embedding ON chunks USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);
CREATE INDEX idx_chunks_fts ON chunks USING GIN (to_tsvector('english', text));

-- RLS
ALTER TABLE chunks ENABLE ROW LEVEL SECURITY;
CREATE POLICY chunk_tenant_isolation ON chunks
    USING (tenant_id = current_setting('app.current_tenant', true));
CREATE POLICY chunk_acl_check ON chunks
    USING (
        acl_principals = '{}' OR
        acl_principals && string_to_array(current_setting('app.current_principals', true), ',')
    );
```

### index_meta
```sql
CREATE TABLE index_meta (
    id INT PRIMARY KEY DEFAULT 1,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    embedding_model_id TEXT NOT NULL,
    dim INT NOT NULL,
    chunker_version TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE (tenant_id)
);

-- RLS
ALTER TABLE index_meta ENABLE ROW LEVEL SECURITY;
CREATE POLICY index_meta_tenant_isolation ON index_meta
    USING (tenant_id = current_setting('app.current_tenant', true));
```

### ingest_jobs
```sql
CREATE TABLE ingest_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES documents(id),
    stage TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    attempts INT NOT NULL DEFAULT 0,
    error TEXT,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    metadata JSONB NOT NULL DEFAULT '{}'
);

-- Indexes
CREATE INDEX idx_ingest_jobs_status ON ingest_jobs(status) WHERE status IN ('pending', 'running');
CREATE INDEX idx_ingest_jobs_document ON ingest_jobs(document_id);
```

### audit_log
```sql
CREATE TABLE audit_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    actor_user_id TEXT NOT NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    severity TEXT NOT NULL DEFAULT 'info',
    details JSONB NOT NULL DEFAULT '{}',
    ip_address INET,
    user_agent TEXT,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indexes
CREATE INDEX idx_audit_log_tenant ON audit_log(tenant_id, timestamp DESC);
CREATE INDEX idx_audit_log_actor ON audit_log(actor_user_id, timestamp DESC);
CREATE INDEX idx_audit_log_action ON audit_log(action, timestamp DESC);

-- RLS
ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;
CREATE POLICY audit_log_tenant_isolation ON audit_log
    USING (tenant_id = current_setting('app.current_tenant', true));
```

### cost_ledger
```sql
CREATE TABLE cost_ledger (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    user_id TEXT NOT NULL,
    trace_id TEXT NOT NULL,
    model_role TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    input_tokens INT NOT NULL,
    output_tokens INT NOT NULL,
    estimated_cost_usd NUMERIC(10, 6) NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indexes
CREATE INDEX idx_cost_ledger_tenant ON cost_ledger(tenant_id, timestamp DESC);
CREATE INDEX idx_cost_ledger_user ON cost_ledger(tenant_id, user_id, timestamp DESC);
CREATE INDEX idx_cost_ledger_trace ON cost_ledger(trace_id);

-- RLS
ALTER TABLE cost_ledger ENABLE ROW LEVEL SECURITY;
CREATE POLICY cost_ledger_tenant_isolation ON cost_ledger
    USING (tenant_id = current_setting('app.current_tenant', true));
```

## Functions

### Set Tenant Context
```sql
CREATE OR REPLACE FUNCTION set_tenant_context(p_tenant_id TEXT, p_principals TEXT[])
RETURNS VOID AS $$
BEGIN
    PERFORM set_config('app.current_tenant', p_tenant_id, false);
    PERFORM set_config('app.current_principals', array_to_string(p_principals, ','), false);
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;
```

### Check Quota
```sql
CREATE OR REPLACE FUNCTION check_quota(p_tenant_id TEXT, p_type TEXT, p_amount INT DEFAULT 1)
RETURNS BOOLEAN AS $$
DECLARE
    v_limit INT;
    v_current INT;
BEGIN
    -- Get limit from tenant quotas
    SELECT quotas->p_type->>'max' INTO v_limit FROM tenants WHERE id = p_tenant_id;
    IF v_limit IS NULL OR v_limit = -1 THEN
        RETURN TRUE;
    END IF;

    -- Get current usage (simplified)
    SELECT COUNT(*) INTO v_current FROM documents WHERE tenant_id = p_tenant_id AND is_current;

    RETURN (v_current + p_amount) <= v_limit;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;
```

## Vector Search Queries

### Dense Search with ACL
```sql
SELECT id, document_id, text, embedding <=> $1 AS distance
FROM chunks
WHERE tenant_id = $2
  AND is_current
  AND (acl_principals = '{}' OR acl_principals && $3)
ORDER BY embedding <=> $1
LIMIT $4;
```

### Keyword Search with ACL
```sql
SELECT id, document_id, text, ts_rank_cd(to_tsvector('english', text), plainto_tsquery('english', $1)) AS rank
FROM chunks
WHERE tenant_id = $2
  AND is_current
  AND (acl_principals = '{}' OR acl_principals && $3)
  AND to_tsvector('english', text) @@ plainto_tsquery('english', $1)
ORDER BY rank DESC
LIMIT $4;
```

### Hybrid Search (RRF in application layer)
```sql
-- Dense results
SELECT *, 'dense' AS source FROM (
    SELECT id, document_id, text, embedding <=> $1 AS score
    FROM chunks
    WHERE tenant_id = $2 AND is_current AND (acl_principals = '{}' OR acl_principals && $3)
    ORDER BY embedding <=> $1 LIMIT $4
) d

UNION ALL

-- Keyword results
SELECT *, 'keyword' AS source FROM (
    SELECT id, document_id, text, ts_rank_cd(to_tsvector('english', text), plainto_tsquery('english', $1)) AS score
    FROM chunks
    WHERE tenant_id = $2 AND is_current AND (acl_principals = '{}' OR acl_principals && $3)
      AND to_tsvector('english', text) @@ plainto_tsquery('english', $1)
    ORDER BY score DESC LIMIT $4
) k
ORDER BY source, score;
```
""",
        "acl_principals": ["role:engineer", "role:platform", "role:dba"],
        "metadata": {"department": "Engineering", "component": "database", "version": "2024.1"},
    },
]


def compute_hash(content: str) -> str:
    """Compute SHA256 hash of content."""
    return hashlib.sha256(content.encode()).hexdigest()


def main():
    """Generate seed corpus."""
    # Output directory
    seed_dir = Path(__file__).parent.parent / "data" / "seed"
    seed_dir.mkdir(parents=True, exist_ok=True)

    manifest = []

    for i, doc in enumerate(SEED_DOCUMENTS):
        content = doc["content"]
        content_hash = compute_hash(content)

        # Create document metadata
        doc_meta = {
            "index": i,
            "tenant_id": doc["tenant_id"],
            "source": doc["source"],
            "uri": doc["uri"],
            "title": doc["title"],
            "mime": doc["mime"],
            "content_hash": content_hash,
            "acl_principals": doc["acl_principals"],
            "metadata": doc["metadata"],
            "status": DocumentStatus.INDEXED.value,
        }

        # Write content file (binary so bytes match the SHA256 hash exactly)
        content_file = seed_dir / f"doc_{i:03d}_{doc['title'].lower().replace(' ', '_')[:50]}.md"
        content_file.write_bytes(content.encode("utf-8"))

        # Write metadata file
        meta_file = seed_dir / f"doc_{i:03d}_{doc['title'].lower().replace(' ', '_')[:50]}.json"
        meta_file.write_text(json.dumps(doc_meta, indent=2), encoding="utf-8")

        manifest.append({
            "file": content_file.name,
            "meta_file": meta_file.name,
            **doc_meta
        })

    # Write manifest
    manifest_file = seed_dir / "manifest.json"
    manifest_file.write_text(json.dumps({
        "generated_at": datetime.now(UTC).isoformat() + "Z",
        "document_count": len(SEED_DOCUMENTS),
        "documents": manifest
    }, indent=2), encoding="utf-8")

    print(f"Generated {len(SEED_DOCUMENTS)} seed documents in {seed_dir}")
    print(f"Manifest written to {manifest_file}")


if __name__ == "__main__":
    main()
