"""Integration tests for Alembic migrations (requires Postgres via `make up`)."""

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from atlasrag.core.config import get_settings


@pytest.mark.asyncio
@pytest.mark.integration
class TestMigrations:
    async def test_migrations_up_create_all_tables(self):
        settings = get_settings()
        engine = create_async_engine(settings.database_url_async)
        expected_tables = {
            "tenants", "documents", "chunks", "index_meta",
            "ingest_jobs", "audit_log", "cost_ledger",
        }
        try:
            async with engine.begin() as conn:
                result = await conn.execute(
                    text(
                        "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
                    )
                )
                tables = {row[0] for row in result.fetchall()}
            for table in expected_tables:
                assert table in tables, f"Missing table {table} after migration"
        finally:
            await engine.dispose()

    async def test_rls_enabled_on_tenant_tables(self):
        settings = get_settings()
        engine = create_async_engine(settings.database_url_async)
        tenant_tables = ["tenants", "documents", "chunks", "index_meta", "ingest_jobs", "audit_log", "cost_ledger"]
        try:
            async with engine.begin() as conn:
                for table in tenant_tables:
                    result = await conn.execute(
                        text(
                            "SELECT relrowsecurity FROM pg_class WHERE relname = :t"
                        ),
                        {"t": table},
                    )
                    row = result.fetchone()
                    assert row is not None, f"Table {table} not found"
                    assert row[0] is True, f"RLS not enabled on {table}"
        finally:
            await engine.dispose()

    async def test_set_tenant_context_function_exists(self):
        settings = get_settings()
        engine = create_async_engine(settings.database_url_async)
        try:
            async with engine.begin() as conn:
                result = await conn.execute(
                    text(
                        "SELECT proname FROM pg_proc WHERE proname = 'set_tenant_context'"
                    )
                )
                assert result.fetchone() is not None, "set_tenant_context function missing"
        finally:
            await engine.dispose()

    async def test_check_quota_function_exists(self):
        settings = get_settings()
        engine = create_async_engine(settings.database_url_async)
        try:
            async with engine.begin() as conn:
                result = await conn.execute(
                    text(
                        "SELECT proname FROM pg_proc WHERE proname = 'check_quota'"
                    )
                )
                assert result.fetchone() is not None, "check_quota function missing"
        finally:
            await engine.dispose()
