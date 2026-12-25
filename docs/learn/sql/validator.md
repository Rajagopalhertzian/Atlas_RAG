# SQL Validator — Study Notes

## Overview

The `SQLValidator` class (`src/atlasrag/sql/validator.py`) ensures that
only safe, read-only, tenant-scoped SELECT queries can be executed through
the orchestrator's SQL path. It uses `sqlglot` for SQL parsing and analysis.

## Validation Checks

The validator performs five checks on every SQL string:

1. **Non-empty** — rejects empty or whitespace-only SQL.
2. **SELECT-only** — parses with `sqlglot` and verifies the statement is an
   `exp.Select` node. Any other statement type (INSERT, UPDATE, DELETE, etc.)
   is rejected.
3. **No forbidden keywords** — defense-in-depth text scan for INSERT, UPDATE,
   DELETE, DROP, CREATE, ALTER, TRUNCATE, EXEC, EXECUTE, MERGE, CALL.
4. **Allowed tables only** — verifies every referenced table is in the
   `ALLOWED_TABLES` set (documents, chunks, index_meta, ingest_jobs,
   audit_log, cost_ledger, tenants).
5. **Tenant-scoped** — requires the SQL to reference `tenant_id` somewhere,
   preventing cross-tenant data access even if RLS is misconfigured.

## Multi-Tenancy

Every validated query MUST reference `tenant_id`. This is defense-in-depth
alongside PostgreSQL Row-Level Security (RLS). Even if an attacker bypasses
RLS, the validator ensures the query is tenant-scoped.

## Allowed Tables

| Table | Tenant-Scoped | Purpose |
|-------|--------------|---------|
| documents | Yes | Document metadata |
| chunks | Yes | Document chunks with embeddings |
| index_meta | Yes | Per-tenant embedding index metadata |
| ingest_jobs | Yes | Ingestion job tracking |
| audit_log | Yes | Audit trail |
| cost_ledger | Yes | LLM cost tracking |
| tenants | No | Tenant definitions |

## Usage

```python
validator = SQLValidator()
validator.validate("SELECT id, title FROM documents WHERE tenant_id = 'acme'")
# Raises SQLValidationError for unsafe queries
```

## Integration

The `SQLGenerator` (`src/atlasrag/sql/generate.py`) calls `validator.validate()`
on LLM-generated SQL before returning it. The `PostgresSqlExecutor`
(`src/atlasrag/sql/executor.py`) also calls `validate()` in `run()` as
defense in depth.

## Testing

See `tests/unit/test_sql_validator.py` for TDD tests covering SELECT-only,
forbidden keywords, tenant isolation, and allowed tables.
