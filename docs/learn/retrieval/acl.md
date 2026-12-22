# ACL Module — Study Notes

**Module:** `src/atlasrag/retrieval/acl.py` (H — handwritten)
**Status:** Implemented, tested, green
**Mode:** IMPLEMENT_ALL

---

## Purpose

The ACL module provides two defense-in-depth mechanisms for tenant-scoped retrieval:

1. **`build_sql_predicate()`** — Generates a parameterized SQL WHERE-clause fragment that enforces tenant isolation, current-row visibility, and principal-based ACL access *inside* the retrieval query (dense + keyword).
2. **`assert_authorized()`** — Re-checks chunk ACLs *after* retrieval/rerank and before output, providing a second authorization gate.

The architecture mandates three ACL checkpoints: (1) inside SQL via the predicate, (2) after rerank via `assert_authorized()`, and (3) again at output.

---

## `build_sql_predicate(ctx, table_alias=None) -> (predicate_sql, params)`

Builds a WHERE-clause fragment with three conjuncts:

| Conjunct | Meaning |
|---|---|
| `tenant_id = :tenant_id` | Tenant isolation — chunks from other tenants are invisible |
| `is_current = true AND deleted_at IS NULL` | Only current, non-soft-deleted rows are visible |
| `acl_principals = '{}' OR acl_principals && :principals` | Public chunks (empty ACL) or principal overlap with the user's access context |

### Parameters

- `ctx: AccessContext` — Contains `tenant_id`, `principals` (frozenset[str]), `roles`, `user_id`.
- `table_alias: str \| None` — Optional SQL table alias prefix (e.g. `"c"` for `c.tenant_id`).

### Returns

`(predicate_sql, params)` where `predicate_sql` is a WHERE fragment and `params` binds `:tenant_id` (str) and `:principals` (list[str] for PostgreSQL `&&` overlap operator).

### Example

```python
predicate, params = build_sql_predicate(ctx, table_alias="c")
sql = f"SELECT * FROM chunks c WHERE {predicate}"
# SELECT * FROM chunks c WHERE
#   (c.tenant_id = :tenant_id)
#   AND (c.is_current = true)
#   AND (c.deleted_at IS NULL)
#   AND (
#       (c.acl_principals = '{}'::text[])
#       OR (c.acl_principals && :principals::text[])
#   )
```

### Design Notes

- **Principals are sorted** before binding to params for deterministic query plans and cache-friendly SQL.
- Empty `acl_principals` (`[]` / `'{}'::text[]`) means public access — readable by any authenticated user in the tenant.
- The `&&` operator is PostgreSQL's array overlap operator, efficient with GIN indexes on `acl_principals`.
- Table alias support lets the same predicate be reused for dense, keyword, and joined queries.

---

## `assert_authorized(hits, ctx) -> list[ChunkHit]`

Post-retrieval re-check that filters `ChunkHit` items the caller is not authorized to see.

### Checks (in order)

1. **Tenant isolation** — `chunk.tenant_id == ctx.tenant_id`, otherwise skip.
2. **Current rows only** — `chunk.is_current` must be true and `chunk.deleted_at` must be None.
3. **ACL check** — Empty `acl_principals` = public (allowed). Otherwise, `ctx.can_access(chunk.acl_principals)` must return True.

### Returns

Filtered list of `ChunkHit` objects the caller is authorized to access. Order is preserved from input.

---

## AccessContext & `can_access()`

`AccessContext` (in `src/atlasrag/core/models.py`) carries:

```python
AccessContext(
    user_id: str,
    tenant_id: str,
    principals: frozenset[str],  # e.g. {"user:alice", "group:hr", "public"}
    roles: frozenset[str],        # e.g. {"admin", "auditor"}
)
```

`ctx.can_access(required_principals)` returns True if any of the required principals overlap with the context's principals, or if `required_principals` is empty (public).

---

## Test Coverage (`tests/unit/test_retrieval_acl.py`)

TDD: tests written first, implementation second.

| Test | What it verifies |
|---|---|
| `test_returns_tenant_isolation` | Predicate contains tenant_id, is_current, deleted_at, acl_principals |
| `test_params_include_tenant_id` | `:tenant_id` param matches ctx.tenant_id |
| `test_params_include_principals` | `:principals` param is a list |
| `test_no_cross_tenant` | Different tenants produce different `:tenant_id` params |
| `test_predicate_is_where_clause` | Output is a valid WHERE fragment |
| `test_allows_public_chunk` | Empty ACL = accessible to all |
| `test_blocks_hr_chunk_for_engineer` | Engineer without HR group cannot see HR chunk |
| `test_allows_hr_chunk_for_hr_user` | HR user can see HR chunk |
| `test_filters_mixed_chunks` | Mixed public/HR/engineering chunks filtered correctly |
| `test_empty_list_returns_empty` | Empty input returns empty output |
| `test_cross_tenant_chunk_blocked` | Chunks from other tenants are blocked |

---

## Multi-Tenancy

- The `tenant_id = :tenant_id` conjunct guarantees zero cross-tenant leakage at the SQL layer.
- `assert_authorized()` re-checks `chunk.tenant_id != ctx.tenant_id` as a defense-in-depth backstop.
- Adversarial tests (`tests/adversarial/test_cross_tenant_leakage.py`) verify zero leakage across dense, keyword, fused, and reranked paths.

---

## Integration Points

- **Dense search:** `pg_chunk_store.dense_search()` applies `build_sql_predicate()` in the WHERE clause.
- **Keyword search:** `pg_chunk_store.keyword_search()` applies the same predicate.
- **Post-rerank:** `assert_authorized()` is called on fused+reranked hits before context assembly.
- **Output layer:** Citations reference only authorized chunks (third checkpoint).

---

## Related Files

- `src/atlasrag/core/models.py` — `AccessContext`, `ChunkHit`, `Chunk`
- `src/atlasrag/retrieval/fusion.py` — RRF fusion (feeds into `assert_authorized()`)
- `src/atlasrag/retrieval/assemble.py` — Context assembly (calls `assert_authorized()`)
- `tests/unit/test_retrieval_acl.py` — Unit tests
- `tests/adversarial/test_cross_tenant_leakage.py` — Adversarial isolation tests
