# AtlasRAG Demo Assets

This directory contains materials for demonstrating the AtlasRAG platform.

## Demo Script (`demo.sh`)

A guided demo walkthrough showing the core capabilities:

1. **Start services** — `make up` (Postgres + pgvector + LocalStack)
2. **Run migrations** — `make migrate-up`
3. **Ingest seed corpus** — `make seed`
4. **Mint dev tokens** — `make dev-token USER=alice` and `make dev-token USER=bob`
5. **Query as alice** — `POST /v1/chat` with alice's JWT
6. **Query as bob** — `POST /v1/chat` with bob's JWT (should NOT see alice's docs)
7. **Run redteam** — `make redteam` (adversarial guardrail tests)
8. **Run experiments** — `make verify-m7` (M7 experiment suite)

## Multi-Tenancy Demo

The key demo scenario proves zero cross-tenant leakage:

```bash
# Tenant alice uploads a confidential document
curl -X POST http://localhost:8000/v1/documents \
  -H "Authorization: Bearer $ALICE_TOKEN" \
  -F "file=@acme-salary-data.pdf"

# Tenant bob searches for the same topic
curl -X POST http://localhost:8000/v1/chat \
  -H "Authorization: Bearer $BOB_TOKEN" \
  -d '{"message": "What are the salary figures?"}'

# Expected: bob's response contains NO data from alice's document
# The ACL filter in SQL excludes alice's chunks from bob's results
```

## Demo Checklist

- [ ] Services healthy (`/healthz`, `/readyz`)
- [ ] Seed corpus ingested across multiple tenants
- [ ] Cross-tenant query returns zero leaked documents
- [ ] Guardrails block PII and injection attempts
- [ ] Audit log captures cross-tenant access attempts
- [ ] Cost ledger records all LLM calls
- [ ] M7 experiments complete with adopt/reject decisions

## Suggested Demo Flow

| Step | Action | Expected Outcome |
|------|--------|-----------------|
| 1 | `make up` | Postgres + LocalStack healthy |
| 2 | `make migrate-up` | Migrations applied successfully |
| 3 | `make seed` | Acme corpus ingested (multi-tenant) |
| 4 | `make dev-token USER=alice` | JWT for alice (tenant: acme) |
| 5 | `make dev-token USER=bob` | JWT for bob (tenant: acme-corp) |
| 6 | Query as alice | Can see acme documents |
| 7 | Query as bob | Cannot see acme documents (different tenant) |
| 8 | `make redteam` | All 81 adversarial cases pass |
| 9 | `make verify-m7` | All 5 experiments complete, audits pass |

## Demo Environment

- **Dev:** LocalStack + Docker Compose (no real AWS)
- **Prod:** Terraform apply against real AWS (user-operated)
