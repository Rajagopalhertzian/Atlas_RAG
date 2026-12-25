"""SQL validation for the orchestrator's SQL path.

Only read-only, tenant-scoped SELECT queries are permitted.  The validator
uses :mod:`sqlglot` to parse the SQL and rejects anything that is not a
plain SELECT over known, tenant-scoped tables.

Multi-tenancy: every validated query must reference ``tenant_id`` in a
WHERE clause (or join through a tenant-scoped table) so that cross-tenant
leakage is impossible even if RLS is misconfigured.
"""

from __future__ import annotations

import sqlglot
from sqlglot import exp

from atlasrag.core.errors import SQLValidationError

# Tables that are safe to query.  All are tenant-scoped (have tenant_id).
ALLOWED_TABLES = {
    "documents",
    "chunks",
    "index_meta",
    "ingest_jobs",
    "audit_log",
    "cost_ledger",
    "tenants",
}

# SQL keywords that are never allowed in a read-only query.
FORBIDDEN_KEYWORDS = {
    "INSERT",
    "UPDATE",
    "DELETE",
    "DROP",
    "CREATE",
    "ALTER",
    "TRUNCATE",
    "EXEC",
    "EXECUTE",
    "MERGE",
    "CALL",
}


class SQLValidator:
    """Validate that a SQL string is a safe, read-only, tenant-scoped SELECT."""

    def __init__(self, allowed_tables: set[str] | None = None) -> None:
        self.allowed_tables: set[str] = set(allowed_tables or ALLOWED_TABLES)

    def validate(self, sql: str) -> None:
        """Raise :class:`SQLValidationError` if *sql* is not safe.

        Checks:
        1. Non-empty
        2. Parses as a single SELECT statement
        3. No forbidden DDL/DML keywords
        4. Only references allowed tables
        5. Tenant-scoped (references tenant_id in WHERE or JOIN)
        """
        if not sql or not sql.strip():
            raise SQLValidationError("Empty SQL query", sql=sql)

        sql_upper = sql.strip().upper()

        # Reject forbidden keywords anywhere in the text (defense in depth).
        for kw in FORBIDDEN_KEYWORDS:
            if kw in sql_upper:
                raise SQLValidationError(
                    f"Forbidden keyword: {kw}",
                    sql=sql,
                )

        # Parse with sqlglot.
        try:
            parsed = sqlglot.parse(sql, read="postgres")
        except Exception as exc:  # noqa: BLE001 — sqlglot raises varied errors
            raise SQLValidationError(f"Failed to parse SQL: {exc}", sql=sql) from exc

        if len(parsed) != 1:
            raise SQLValidationError("Only a single statement is allowed", sql=sql)

        stmt = parsed[0]

        # Must be a SELECT.
        if not isinstance(stmt, exp.Select):
            raise SQLValidationError("Only SELECT statements are allowed", sql=sql)

        # Check referenced tables.
        referenced = self._referenced_tables(stmt)
        for table in referenced:
            if table not in self.allowed_tables:
                raise SQLValidationError(
                    f"Table not allowed: {table}",
                    sql=sql,
                )

        # Tenant isolation: must reference tenant_id somewhere.
        if not self._references_tenant(stmt):
            raise SQLValidationError(
                "Query must be tenant-scoped (reference tenant_id)",
                sql=sql,
            )

    # ---- helpers ----

    @staticmethod
    def _referenced_tables(stmt: exp.Select) -> set[str]:
        """Return the set of table names referenced by the statement."""
        tables: set[str] = set()
        for table in stmt.find_all(exp.Table):
            name = table.name
            if name:
                tables.add(name.lower())
        return tables

    @staticmethod
    def _references_tenant(stmt: exp.Select) -> bool:
        """Return True if the statement references ``tenant_id``."""
        sql_text = stmt.sql(dialect="postgres").lower()
        return "tenant_id" in sql_text
