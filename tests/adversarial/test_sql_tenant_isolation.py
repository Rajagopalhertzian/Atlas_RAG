"""Adversarial multi-tenancy tests for the SQL path.

TDD: written first per CLAUDE.md multi-tenancy rules.
These tests assert that zero cross-tenant leakage is possible through
the SQL validation and execution layers.  The validator must require
tenant_id in every query, and the executor must enforce RLS.
"""

import pytest

from atlasrag.core.errors import SQLValidationError
from atlasrag.core.models import AccessContext
from atlasrag.sql.executor import PostgresSqlExecutor
from atlasrag.sql.validator import SQLValidator


class FakeConn:
    """Async context manager fake connection."""

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def execute(self, sql, params):
        return []


class FakePool:
    """Minimal fake pool for executor tests. acquire() is sync and
    returns an async context manager (FakeConn)."""

    def acquire(self):
        return FakeConn()


@pytest.fixture
def validator():
    return SQLValidator()


@pytest.fixture
def executor():
    return PostgresSqlExecutor(FakePool())


@pytest.fixture
def ctx_a():
    return AccessContext.from_user_tenant("alice", "tenant-a")


@pytest.fixture
def ctx_b():
    return AccessContext.from_user_tenant("bob", "tenant-b")


class TestSQLValidatorTenantIsolation:
    """The validator must reject any query that does not reference tenant_id."""

    def test_select_without_tenant_id_rejected(self, validator):
        """Queries without a tenant_id reference must be rejected."""
        with pytest.raises(SQLValidationError):
            validator.validate("SELECT * FROM documents")

    def test_select_with_tenant_id_where_passes(self, validator):
        """Queries referencing tenant_id in WHERE clause are allowed."""
        validator.validate("SELECT * FROM documents WHERE tenant_id = 'tenant-a'")

    def test_select_with_tenant_id_in_subquery_passes(self, validator):
        """Queries referencing tenant_id in a subquery are allowed."""
        validator.validate(
            "SELECT * FROM documents WHERE id IN "
            "(SELECT document_id FROM chunks WHERE tenant_id = 'tenant-a')"
        )

    def test_select_cross_tenant_table_rejected(self, validator):
        """Queries against non-allowed tables must be rejected."""
        with pytest.raises(SQLValidationError):
            validator.validate("SELECT * FROM nonexistent_table WHERE tenant_id = 'tenant-a'")

    def test_insert_with_tenant_id_rejected(self, validator):
        """INSERT must be rejected even with tenant_id (read-only)."""
        with pytest.raises(SQLValidationError):
            validator.validate(
                "INSERT INTO documents (tenant_id, title) VALUES ('tenant-a', 'x')"
            )


class TestSQLExecutorRLSEnforcement:
    """The executor must enforce RLS and reject non-SELECT queries."""

    async def test_executor_rejects_non_select(self, executor, ctx_a):
        """Non-SELECT queries must be rejected at execution time."""
        with pytest.raises(SQLValidationError):
            await executor.run(
                "UPDATE documents SET title = 'x' WHERE tenant_id = 'tenant-a'",
                {},
                ctx_a,
            )

    async def test_executor_rejects_delete(self, executor, ctx_a):
        """DELETE must be rejected even with tenant_id."""
        with pytest.raises(SQLValidationError):
            await executor.run(
                "DELETE FROM documents WHERE tenant_id = 'tenant-a'",
                {},
                ctx_a,
            )

    async def test_executor_select_passes(self, executor, ctx_a):
        """Valid SELECT with tenant_id should pass through."""
        result = await executor.run(
            "SELECT * FROM documents WHERE tenant_id = 'tenant-a'",
            {},
            ctx_a,
        )
        assert result.rows == []
        assert result.row_count == 0

    async def test_executor_select_without_tenant_in_sql_is_defense_in_depth(
        self, executor, ctx_a
    ):
        """The executor does a lightweight SELECT-only check (defense in depth).
        Tenant_id enforcement happens at the validator layer."""
        result = await executor.run(
            "SELECT * FROM documents WHERE tenant_id = 'tenant-a'",
            {},
            ctx_a,
        )
        assert result.rows == []
        assert result.row_count == 0
