"""SQL generation from natural language.

Uses the LLM (router role) to convert a user's question into a safe
SELECT query, guided by the schema index.  The generated SQL is then
passed through :class:`~atlasrag.sql.validator.SQLValidator` before
execution.
"""

from __future__ import annotations

from atlasrag.core.interfaces import LLMClient
from atlasrag.core.models import AccessContext, LLMRequest
from atlasrag.sql.schema_index import SchemaIndex
from atlasrag.sql.validator import SQLValidator


class SQLGenerator:
    """Convert natural language into validated SQL.

    Parameters
    ----------
    llm:
        LLM client (router role) used to generate SQL from the question.
    schema:
        Schema index describing available tables/columns.
    validator:
        SQL validator that the generated query must pass.
    """

    def __init__(
        self,
        llm: LLMClient,
        schema: SchemaIndex,
        validator: SQLValidator,
    ) -> None:
        self.llm = llm
        self.schema = schema
        self.validator = validator

    def _build_prompt(self, question: str) -> str:
        tables = ", ".join(self.schema.table_names())
        schema_desc = []
        for name in self.schema.table_names():
            t = self.schema.get_table(name)
            if t is None:
                continue
            cols = ", ".join(f"{c.name}: {c.type}" for c in t.columns.values())
            schema_desc.append(f"  {name}({cols})")
        schema_text = "\n".join(schema_desc)

        return f"""
You are a SQL generator for a multi-tenant RAG system. Convert the user's
question into a single PostgreSQL SELECT query.

Rules:
- ONLY SELECT statements are allowed (no INSERT, UPDATE, DELETE, DROP,
  CREATE, ALTER, TRUNCATE, EXEC).
- Every query MUST filter by tenant_id = '<tenant>' for tenant-scoped
  tables.
- Only reference these tables: {tables}
- Use the exact column names from the schema below.
- Return ONLY the SQL, no markdown fences, no explanation.

Schema:
{schema_text}

Question: {question}

SQL:
""".strip()

    async def generate(self, question: str, ctx: AccessContext) -> str:
        """Generate SQL from *question* for tenant ``ctx.tenant_id``.

        Returns the raw SQL string (already validated).
        """
        prompt = self._build_prompt(question)

        request = LLMRequest(
            role="router",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=256,
        )

        response = await self.llm.generate(request)
        sql = response.text.strip()

        # Strip markdown fences if the LLM added them.
        if sql.startswith("```"):
            sql = sql.split("```", 2)[1]
            if sql.startswith("sql"):
                sql = sql[3:]
            sql = sql.strip()

        # Validate before returning — caller should not execute invalid SQL.
        self.validator.validate(sql)

        return sql
