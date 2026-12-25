"""Tests for sql/schema_index.py."""


from atlasrag.sql.schema_index import SchemaIndex


class TestSchemaIndex:
    """Test the schema index for SQL generation."""

    def test_default_tables(self):
        idx = SchemaIndex()
        names = set(idx.table_names())
        expected = {"tenants", "documents", "chunks", "index_meta", "ingest_jobs", "audit_log", "cost_ledger"}
        assert expected.issubset(names)

    def test_get_table(self):
        idx = SchemaIndex()
        table = idx.get_table("documents")
        assert table is not None
        assert table.name == "documents"
        assert table.tenant_scoped is True

    def test_get_unknown_table(self):
        idx = SchemaIndex()
        assert idx.get_table("nonexistent") is None

    def test_column_names(self):
        idx = SchemaIndex()
        cols = idx.column_names("chunks")
        assert "id" in cols
        assert "tenant_id" in cols
        assert "text" in cols
        assert "document_id" in cols

    def test_is_tenant_scoped(self):
        idx = SchemaIndex()
        assert idx.is_tenant_scoped("documents") is True
        assert idx.is_tenant_scoped("chunks") is True
        assert idx.is_tenant_scoped("tenants") is False

    def test_column_info(self):
        idx = SchemaIndex()
        table = idx.get_table("documents")
        col = table.columns["tenant_id"]
        assert col.name == "tenant_id"
        assert col.type == "text"
        assert col.nullable is False
        assert col.tenant_scoped is True
