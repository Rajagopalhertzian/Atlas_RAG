"""Schema introspection for the SQL path.

The schema index describes which tables and columns are available for
SQL generation, so the LLM can produce valid, tenant-scoped queries.

In production this introspects the live PostgreSQL catalog; in tests it
returns a fixed, fake schema.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ColumnInfo:
    name: str
    type: str
    nullable: bool = True
    tenant_scoped: bool = False


@dataclass
class TableInfo:
    name: str
    columns: dict[str, ColumnInfo] = field(default_factory=dict)
    tenant_scoped: bool = False


class SchemaIndex:
    """In-memory schema index for SQL generation.

    Maps table names to column information.  Used by the SQL generator
    to build valid queries and by the validator to check table names.
    """

    def __init__(self) -> None:
        self._tables: dict[str, TableInfo] = {}
        self._build_default()

    def _build_default(self) -> None:
        """Build the default schema for AtlasRAG's core tables."""
        # tenants
        self._tables["tenants"] = TableInfo(
            name="tenants",
            tenant_scoped=False,
            columns={
                "id": ColumnInfo("id", "text", nullable=False),
                "name": ColumnInfo("name", "text", nullable=False),
                "display_name": ColumnInfo("display_name", "text", nullable=False),
                "tier": ColumnInfo("tier", "text", nullable=False),
                "status": ColumnInfo("status", "text", nullable=False),
                "settings": ColumnInfo("settings", "jsonb", nullable=False),
                "quotas": ColumnInfo("quotas", "jsonb", nullable=False),
                "created_at": ColumnInfo("created_at", "timestamp", nullable=False),
                "updated_at": ColumnInfo("updated_at", "timestamp", nullable=False),
                "deleted_at": ColumnInfo("deleted_at", "timestamp", nullable=True),
            },
        )

        # documents
        self._tables["documents"] = TableInfo(
            name="documents",
            tenant_scoped=True,
            columns={
                "id": ColumnInfo("id", "uuid", nullable=False),
                "tenant_id": ColumnInfo("tenant_id", "text", nullable=False, tenant_scoped=True),
                "source": ColumnInfo("source", "text", nullable=True),
                "uri": ColumnInfo("uri", "text", nullable=True),
                "title": ColumnInfo("title", "text", nullable=True),
                "mime": ColumnInfo("mime", "text", nullable=True),
                "content_hash": ColumnInfo("content_hash", "text", nullable=False),
                "version": ColumnInfo("version", "integer", nullable=False),
                "is_current": ColumnInfo("is_current", "boolean", nullable=False),
                "acl_principals": ColumnInfo("acl_principals", "text[]", nullable=False),
                "parser_used": ColumnInfo("parser_used", "text", nullable=True),
                "parse_confidence": ColumnInfo("parse_confidence", "real", nullable=True),
                "status": ColumnInfo("status", "text", nullable=False),
                "error": ColumnInfo("error", "text", nullable=True),
                "created_at": ColumnInfo("created_at", "timestamp", nullable=False),
                "updated_at": ColumnInfo("updated_at", "timestamp", nullable=False),
                "deleted_at": ColumnInfo("deleted_at", "timestamp", nullable=True),
            },
        )

        # chunks
        self._tables["chunks"] = TableInfo(
            name="chunks",
            tenant_scoped=True,
            columns={
                "id": ColumnInfo("id", "uuid", nullable=False),
                "document_id": ColumnInfo("document_id", "uuid", nullable=False),
                "doc_version": ColumnInfo("doc_version", "integer", nullable=False),
                "parent_id": ColumnInfo("parent_id", "uuid", nullable=True),
                "tenant_id": ColumnInfo("tenant_id", "text", nullable=False, tenant_scoped=True),
                "chunk_type": ColumnInfo("chunk_type", "text", nullable=False),
                "text": ColumnInfo("text", "text", nullable=False),
                "section_path": ColumnInfo("section_path", "text", nullable=True),
                "page": ColumnInfo("page", "integer", nullable=True),
                "t_start": ColumnInfo("t_start", "real", nullable=True),
                "t_end": ColumnInfo("t_end", "real", nullable=True),
                "token_count": ColumnInfo("token_count", "integer", nullable=True),
                "metadata": ColumnInfo("metadata", "jsonb", nullable=False),
                "acl_principals": ColumnInfo("acl_principals", "text[]", nullable=False),
                "embedding": ColumnInfo("embedding", "vector(384)", nullable=True),
                "is_current": ColumnInfo("is_current", "boolean", nullable=False),
                "deleted_at": ColumnInfo("deleted_at", "timestamp", nullable=True),
            },
        )

        # index_meta
        self._tables["index_meta"] = TableInfo(
            name="index_meta",
            tenant_scoped=True,
            columns={
                "id": ColumnInfo("id", "integer", nullable=False),
                "tenant_id": ColumnInfo("tenant_id", "text", nullable=False, tenant_scoped=True),
                "embedding_model_id": ColumnInfo("embedding_model_id", "text", nullable=False),
                "dim": ColumnInfo("dim", "integer", nullable=False),
                "chunker_version": ColumnInfo("chunker_version", "text", nullable=False),
                "created_at": ColumnInfo("created_at", "timestamp", nullable=False),
            },
        )

        # ingest_jobs
        self._tables["ingest_jobs"] = TableInfo(
            name="ingest_jobs",
            tenant_scoped=True,
            columns={
                "id": ColumnInfo("id", "uuid", nullable=False),
                "document_id": ColumnInfo("document_id", "uuid", nullable=False),
                "tenant_id": ColumnInfo("tenant_id", "text", nullable=False, tenant_scoped=True),
                "stage": ColumnInfo("stage", "text", nullable=False),
                "status": ColumnInfo("status", "text", nullable=False),
                "attempts": ColumnInfo("attempts", "integer", nullable=False),
                "error": ColumnInfo("error", "text", nullable=True),
                "started_at": ColumnInfo("started_at", "timestamp", nullable=True),
                "finished_at": ColumnInfo("finished_at", "timestamp", nullable=True),
                "metadata": ColumnInfo("metadata", "jsonb", nullable=False),
            },
        )

        # audit_log
        self._tables["audit_log"] = TableInfo(
            name="audit_log",
            tenant_scoped=True,
            columns={
                "id": ColumnInfo("id", "uuid", nullable=False),
                "tenant_id": ColumnInfo("tenant_id", "text", nullable=False, tenant_scoped=True),
                "actor_user_id": ColumnInfo("actor_user_id", "text", nullable=False),
                "action": ColumnInfo("action", "text", nullable=False),
                "resource_type": ColumnInfo("resource_type", "text", nullable=False),
                "resource_id": ColumnInfo("resource_id", "text", nullable=True),
                "severity": ColumnInfo("severity", "text", nullable=False),
                "details": ColumnInfo("details", "jsonb", nullable=False),
                "ip_address": ColumnInfo("ip_address", "inet", nullable=True),
                "user_agent": ColumnInfo("user_agent", "text", nullable=True),
                "timestamp": ColumnInfo("timestamp", "timestamp", nullable=False),
            },
        )

        # cost_ledger
        self._tables["cost_ledger"] = TableInfo(
            name="cost_ledger",
            tenant_scoped=True,
            columns={
                "id": ColumnInfo("id", "uuid", nullable=False),
                "tenant_id": ColumnInfo("tenant_id", "text", nullable=False, tenant_scoped=True),
                "user_id": ColumnInfo("user_id", "text", nullable=False),
                "trace_id": ColumnInfo("trace_id", "text", nullable=False),
                "model_role": ColumnInfo("model_role", "text", nullable=False),
                "provider": ColumnInfo("provider", "text", nullable=False),
                "model": ColumnInfo("model", "text", nullable=False),
                "input_tokens": ColumnInfo("input_tokens", "integer", nullable=False),
                "output_tokens": ColumnInfo("output_tokens", "integer", nullable=False),
                "estimated_cost_usd": ColumnInfo("estimated_cost_usd", "numeric", nullable=False),
                "timestamp": ColumnInfo("timestamp", "timestamp", nullable=False),
            },
        )

    def table_names(self) -> list[str]:
        """Return all known table names."""
        return list(self._tables.keys())

    def get_table(self, name: str) -> TableInfo | None:
        """Return :class:`TableInfo` for *name*, or ``None`` if unknown."""
        return self._tables.get(name.lower())

    def column_names(self, table: str) -> list[str]:
        """Return column names for *table*."""
        t = self.get_table(table)
        if t is None:
            return []
        return list(t.columns.keys())

    def is_tenant_scoped(self, table: str) -> bool:
        """Return True if *table* is tenant-scoped (has tenant_id)."""
        t = self.get_table(table)
        return bool(t and t.tenant_scoped)
