# Code Review Exercise: ACL Module

## File Under Review

`src/atlasrag/retrieval/acl.py` — SQL predicate builder for tenant-scoped retrieval.

## Task

Review the following code and identify security issues, bugs, and improvements.

## Seeded Issues

### Issue 1: Missing tenant_id validation

```python
def build_acl_predicate(ctx: AccessContext) -> str:
    """Build SQL WHERE clause for tenant-scoped retrieval."""
    # BUG: No validation that ctx.tenant_id is set
    return f"WHERE tenant_id = '{ctx.tenant_id}'"
```

**Severity**: High  
**Fix**: Validate `ctx.tenant_id` is not None/empty. Use parameterized queries to prevent SQL injection.

### Issue 2: ACL filter only applied before rerank

```python
# Retrieval applies ACL filter in SQL
results = dense_search(embedding, acl_predicate)

# Reranker may reorder results from other tenants
reranked = reranker.rerank(query, results)

# No re-check after rerank — defense-in-depth gap
return assemble_context(reranked)
```

**Severity**: High  
**Fix**: Re-check `chunk.tenant_id == ctx.tenant_id` after rerank and before output.

### Issue 3: No audit logging for cross-tenant access

```python
# Cross-tenant attempts are silently filtered, not logged
results = [r for r in results if r.chunk.tenant_id == ctx.tenant_id]
```

**Severity**: Medium  
**Fix**: Log cross-tenant access attempts to `audit_log` with severity=WARNING.

### Issue 4: SQL injection via f-string

```python
return f"WHERE tenant_id = '{ctx.tenant_id}'"
```

**Severity**: Critical  
**Fix**: Use parameterized queries: `WHERE tenant_id = %s` with parameter binding.

## Expected Findings

| # | Issue | Severity | Category |
|---|-------|----------|----------|
| 1 | Missing tenant_id validation | High | Validation |
| 2 | No post-rerank ACL re-check | High | Defense-in-depth |
| 3 | No audit logging for cross-tenant | Medium | Observability |
| 4 | SQL injection via f-string | Critical | Injection |

## Scoring

- **4/4 issues found**: Excellent security mindset
- **2-3 issues found**: Good, review training recommended
- **0-1 issues found**: Needs significant security training
