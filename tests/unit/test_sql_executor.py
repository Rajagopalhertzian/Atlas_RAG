"""Tests for sql/executor.py — SQL execution with RLS."""

from unittest.mock import AsyncMock

import pytest

from atlasrag.core.models import AccessContext, SqlResult
from atlasrag.sql.executor import PostgresSqlExecutor


class FakeConn:
    """Fake connection for executor tests."""

    def __init__(self, rows=None):
        self._rows = rows or []
        self.execute = AsyncMock(return_value=self._rows)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class FakePool:
    """Fake connection pool for executor tests."""

    def __init__(self, rows=None):
        self._rows = rows or []
        self.acquire_calls = []

    def acquire(self):
        return FakeConn(self._rows)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class TestPostgresSqlExecutor:
    """Test the PostgreSQL SQL executor with RLS."""

    @pytest.mark.asyncio
    async def test_run_select(self):
        pool = FakePool(rows=[{"id": "1", "title": "Test"}])
        executor = PostgresSqlExecutor(pool)

        ctx = AccessContext.from_user_tenant("alice", "acme")
        result = await executor.run(
            "SELECT id, title FROM documents WHERE tenant_id = 'acme'",
            {"tenant_id": "acme"},
            ctx,
        )

        assert isinstance(result, SqlResult)
        assert result.row_count == 1
        assert result.rows[0]["title"] == "Test"

    @pytest.mark.asyncio
    async def test_run_rejects_non_select(self):
        pool = FakePool()
        executor = PostgresSqlExecutor(pool)

        ctx = AccessContext.from_user_tenant("alice", "acme")
        from atlasrag.core.errors import SQLValidationError
        with pytest.raises(SQLValidationError):
            await executor.run(
                "DELETE FROM documents WHERE tenant_id = 'acme'",
                {},
                ctx,
            )

    @pytest.mark.asyncio
    async def test_empty_result(self):
        pool = FakePool(rows=[])
        executor = PostgresSqlExecutor(pool)

        ctx = AccessContext.from_user_tenant("alice", "acme")
        result = await executor.run(
            "SELECT id FROM documents WHERE tenant_id = 'acme'",
            {"tenant_id": "acme"},
            ctx,
        )

        assert result.row_count == 0
        assert result.rows == []
        assert result.columns == []
