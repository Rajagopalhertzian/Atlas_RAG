"""SQL validation and execution package for AtlasRAG.

Exports:

- :class:`~atlasrag.sql.schema_index.SchemaIndex` — schema introspection
- :class:`~atlasrag.sql.validator.SQLValidator` — read-only SQL validation
- :class:`~atlasrag.sql.generate.SQLGenerator` — NL-to-SQL generation
- :class:`~atlasrag.sql.executor.PostgresSqlExecutor` — RLS-backed SQL execution
"""

from atlasrag.sql.executor import PostgresSqlExecutor
from atlasrag.sql.generate import SQLGenerator
from atlasrag.sql.schema_index import ColumnInfo, SchemaIndex, TableInfo
from atlasrag.sql.validator import SQLValidator

__all__ = [
    "SchemaIndex",
    "TableInfo",
    "ColumnInfo",
    "SQLValidator",
    "SQLGenerator",
    "PostgresSqlExecutor",
]
