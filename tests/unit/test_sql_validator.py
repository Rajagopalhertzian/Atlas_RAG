"""Tests for sql/validator.py — TDD first (H module).

The SQL validator ensures that only safe, read-only, tenant-scoped
SELECT queries can be executed through the orchestrator's SQL path.
"""

import pytest

from atlasrag.core.errors import SQLValidationError
from atlasrag.sql.validator import SQLValidator


class TestSQLValidatorSelectOnly:
    """Only SELECT statements are allowed."""

    def test_simple_select_passes(self):
        v = SQLValidator()
        v.validate("SELECT id, title FROM documents WHERE tenant_id = 'acme'")  # should not raise

    def test_select_with_join_passes(self):
        v = SQLValidator()
        v.validate(
            "SELECT d.title, c.text FROM documents d "
            "JOIN chunks c ON c.document_id = d.id "
            "WHERE d.tenant_id = 'acme'"
        )

    def test_insert_rejected(self):
        v = SQLValidator()
        with pytest.raises(SQLValidationError):
            v.validate("INSERT INTO documents (tenant_id, title) VALUES ('acme', 'x')")

    def test_update_rejected(self):
        v = SQLValidator()
        with pytest.raises(SQLValidationError):
            v.validate("UPDATE documents SET title = 'x' WHERE tenant_id = 'acme'")

    def test_delete_rejected(self):
        v = SQLValidator()
        with pytest.raises(SQLValidationError):
            v.validate("DELETE FROM documents WHERE tenant_id = 'acme'")

    def test_drop_rejected(self):
        v = SQLValidator()
        with pytest.raises(SQLValidationError):
            v.validate("DROP TABLE documents")

    def test_create_rejected(self):
        v = SQLValidator()
        with pytest.raises(SQLValidationError):
            v.validate("CREATE TABLE foo (id INT)")

    def test_alter_rejected(self):
        v = SQLValidator()
        with pytest.raises(SQLValidationError):
            v.validate("ALTER TABLE documents ADD COLUMN foo INT")

    def test_truncate_rejected(self):
        v = SQLValidator()
        with pytest.raises(SQLValidationError):
            v.validate("TRUNCATE TABLE documents")

    def test_exec_rejected(self):
        v = SQLValidator()
        with pytest.raises(SQLValidationError):
            v.validate("EXEC some_procedure")

    def test_execute_rejected(self):
        v = SQLValidator()
        with pytest.raises(SQLValidationError):
            v.validate("EXECUTE some_procedure")

    def test_empty_sql_rejected(self):
        v = SQLValidator()
        with pytest.raises(SQLValidationError):
            v.validate("")

    def test_whitespace_only_sql_rejected(self):
        v = SQLValidator()
        with pytest.raises(SQLValidationError):
            v.validate("   ")


class TestSQLValidatorTenantIsolation:
    """Queries must be tenant-scoped."""

    def test_select_with_tenant_where_passes(self):
        v = SQLValidator()
        v.validate("SELECT * FROM documents WHERE tenant_id = 'acme'")

    def test_select_without_tenant_rejected(self):
        v = SQLValidator()
        with pytest.raises(SQLValidationError) as exc:
            v.validate("SELECT * FROM documents")
        assert "tenant" in str(exc.value).lower() or "acl" in str(exc.value).lower()


class TestSQLValidatorAllowedTables:
    """Only known tables may be referenced."""

    def test_documents_table_allowed(self):
        v = SQLValidator()
        v.validate("SELECT * FROM documents WHERE tenant_id = 'acme'")

    def test_chunks_table_allowed(self):
        v = SQLValidator()
        v.validate("SELECT * FROM chunks WHERE tenant_id = 'acme'")

    def test_unknown_table_rejected(self):
        v = SQLValidator()
        with pytest.raises(SQLValidationError):
            v.validate("SELECT * FROM secret_table WHERE tenant_id = 'acme'")
