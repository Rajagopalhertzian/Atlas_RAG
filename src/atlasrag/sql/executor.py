"""SQL execution with Row-Level Security (RLS).

Executes validated read-only SQL against PostgreSQL, setting the tenant
context (RLS) before each query so that cross-tenant leakage is
impossible at the database layer.

The :class:`SqlExecutor` interface is implemented here for production;
the fake adapter in :mod:`atlasrag.adapters.fake` is used for tests.
"""

from __future__ import annotations

from typing import Any

from atlasrag.core.errors import SQLError
from atlasrag.core.interfaces import SqlExecutor
from atlasrag.core.models import AccessContext, SqlResult


class PostgresSqlExecutor(SqlExecutor):
    """Execute validated SQL with RLS tenant context.

    Parameters
    ----------
    pool:
        Async SQLAlchemy or psycopg connection pool.
    """

    def __init__(self, pool: Any) -> None:  # noqa: ANN401
        self._pool = pool

    async def validate(self, sql: str) -> None:
        """Validation is delegated to :class:`SQLValidator` before calling run."""
        # The executor trusts that validate() was already called by the
        # generator.  We still do a lightweight SELECT-only check here.
        if not sql.strip().upper().startswith("SELECT"):
            from atlasrag.core.errors import SQLValidationError
            raise SQLValidationError("Only SELECT queries are allowed", sql=sql)

    async def run(self, sql: str, params: dict[str, Any], ctx: AccessContext) -> SqlResult:
        """Execute *sql* with RLS set to ``ctx.tenant_id`` and principals."""
        # Validate before executing (defense in depth)
        await self.validate(sql)

        import time

        start = time.perf_counter()

        try:
            async with self._pool.acquire() as conn:
                # Set tenant context for RLS
                await conn.execute(
                    "SELECT set_tenant_context($1, $2)",
                    [ctx.tenant_id, list(ctx.principals)],
                )

                # Execute the query
                result = await conn.execute(sql, params)
                rows = [dict(r) for r in result]

        except Exception as exc:  # noqa: BLE001 — translate to SQLError
            raise SQLError(str(exc), sql=sql) from exc

        elapsed_ms = int((time.perf_counter() - start) * 1000)

        return SqlResult(
            rows=rows,
            row_count=len(rows),
            columns=list(rows[0].keys()) if rows else [],
            execution_time_ms=elapsed_ms,
        )
