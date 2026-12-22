"""ACL predicate builder and post-retrieval authorization check.

build_sql_predicate() generates a SQL WHERE-clause fragment for ACL
filtering inside retrieval queries (dense + keyword). It is parameterised
to prevent SQL injection.

assert_authorized() re-checks chunk ACLs after rerank and before output,
providing defense-in-depth.
"""

from __future__ import annotations

from typing import Any

from atlasrag.core.models import AccessContext, ChunkHit


def build_sql_predicate(
    ctx: AccessContext, table_alias: str | None = None
) -> tuple[str, dict[str, Any]]:
    """Build a SQL WHERE-clause fragment for tenant-scoped ACL filtering.

    The predicate enforces:
      1. Tenant isolation: tenant_id = :tenant_id
      2. Current rows only: is_current = true AND deleted_at IS NULL
      3. ACL access: empty acl_principals = public, otherwise overlap with user's principals

    Args:
        ctx: Access context with tenant_id and principals.
        table_alias: Optional SQL table alias (e.g. "c" for chunks).

    Returns:
        (predicate_sql, params) where predicate_sql is a WHERE clause fragment
        and params contains :tenant_id and :principals bound parameters.

    Example:
        predicate, params = build_sql_predicate(ctx)
        sql = f"SELECT * FROM chunks WHERE {predicate}"
    """
    prefix = f"{table_alias}." if table_alias else ""

    # Convert principals frozenset to sorted list for deterministic params
    principals_list = sorted(ctx.principals)

    predicate = f"""
        ({prefix}tenant_id = :tenant_id)
        AND ({prefix}is_current = true)
        AND ({prefix}deleted_at IS NULL)
        AND (
            ({prefix}acl_principals = '{{}}'::text[])
            OR ({prefix}acl_principals && :principals::text[])
        )
    """

    params: dict[str, Any] = {
        "tenant_id": ctx.tenant_id,
        "principals": principals_list,
    }

    return predicate.strip(), params


def assert_authorized(
    hits: list[ChunkHit],
    ctx: AccessContext,
) -> list[ChunkHit]:
    """Re-check chunk ACLs after retrieval/rerank (defense in depth).

    Filters hits to only those the calling context is authorized to see.
    This is the post-retrieval re-check mandated by the security architecture:
    ACL filter runs inside SQL, then is re-checked after rerank, then again
    at output.

    Args:
        hits: Chunk hits from retrieval (may be dense, keyword, fused, or reranked).
        ctx: Access context of the calling user.

    Returns:
        Filtered list of ChunkHits the user is authorized to access.
    """
    authorized: list[ChunkHit] = []
    for hit in hits:
        chunk = hit.chunk
        # Tenant isolation check
        if chunk.tenant_id != ctx.tenant_id:
            continue
        # Current rows only
        if not chunk.is_current or chunk.deleted_at is not None:
            continue
        # ACL check
        if not chunk.acl_principals:
            # Empty ACL = public access
            authorized.append(hit)
        elif ctx.can_access(chunk.acl_principals):
            authorized.append(hit)
    return authorized
