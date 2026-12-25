"""Tests for sql/generate.py — SQL generation from natural language."""

from unittest.mock import MagicMock

import pytest

from atlasrag.core.models import AccessContext
from atlasrag.sql.generate import SQLGenerator
from atlasrag.sql.schema_index import SchemaIndex
from atlasrag.sql.validator import SQLValidator


class FakeLLM:
    """Fake LLM that returns canned SQL."""

    def __init__(self, sql: str):
        self._sql = sql
        self.provider_name = "fake"
        self.model_id = "fake"

    async def generate(self, request):
        return MagicMock(
            text=self._sql,
            usage={"input_tokens": 10, "output_tokens": 5},
        )


class TestSQLGenerator:
    """Test SQL generation from natural language."""

    @pytest.mark.asyncio
    async def test_generate_select(self):
        validator = SQLValidator()
        schema = SchemaIndex()
        llm = FakeLLM("SELECT id, title FROM documents WHERE tenant_id = 'acme'")
        generator = SQLGenerator(llm=llm, schema=schema, validator=validator)

        ctx = AccessContext.from_user_tenant("alice", "acme")
        sql = await generator.generate("List all documents", ctx)

        assert "SELECT" in sql.upper()
        assert "documents" in sql.lower()
        assert "tenant_id" in sql.lower()

    @pytest.mark.asyncio
    async def test_generate_strips_markdown_fences(self):
        validator = SQLValidator()
        schema = SchemaIndex()
        llm = FakeLLM("```sql\nSELECT id FROM documents WHERE tenant_id = 'acme'\n```")
        generator = SQLGenerator(llm=llm, schema=schema, validator=validator)

        ctx = AccessContext.from_user_tenant("alice", "acme")
        sql = await generator.generate("List documents", ctx)

        assert "```" not in sql
        assert "SELECT" in sql.upper()

    @pytest.mark.asyncio
    async def test_generate_rejects_unsafe_sql(self):
        validator = SQLValidator()
        schema = SchemaIndex()
        llm = FakeLLM("DROP TABLE documents")
        generator = SQLGenerator(llm=llm, schema=schema, validator=validator)

        ctx = AccessContext.from_user_tenant("alice", "acme")
        from atlasrag.core.errors import SQLValidationError
        with pytest.raises(SQLValidationError):
            await generator.generate("Drop everything", ctx)

    @pytest.mark.asyncio
    async def test_generate_requires_tenant(self):
        validator = SQLValidator()
        schema = SchemaIndex()
        llm = FakeLLM("SELECT * FROM documents")
        generator = SQLGenerator(llm=llm, schema=schema, validator=validator)

        ctx = AccessContext.from_user_tenant("alice", "acme")
        from atlasrag.core.errors import SQLValidationError
        with pytest.raises(SQLValidationError):
            await generator.generate("List all documents", ctx)
