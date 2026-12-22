"""AtlasRAG Adapters Package.

This package contains adapter implementations for all interfaces.
"""

from atlasrag.adapters.fake import (
    FakeAuditLog,
    FakeCache,
    FakeChunkStore,
    FakeCostLedger,
    FakeDocumentParser,
    FakeDocumentStore,
    FakeEmbedder,
    FakeIndexMetaStore,
    FakeIngestJobStore,
    FakeLLMClient,
    FakeObjectStore,
    FakeQueue,
    FakeReranker,
    FakeSqlExecutor,
    FakeTenantStore,
    FakeTracer,
    create_fake_container,
)

__all__ = [
    "FakeAuditLog",
    "FakeCache",
    "FakeChunkStore",
    "FakeCostLedger",
    "FakeDocumentParser",
    "FakeDocumentStore",
    "FakeEmbedder",
    "FakeIndexMetaStore",
    "FakeIngestJobStore",
    "FakeLLMClient",
    "FakeObjectStore",
    "FakeQueue",
    "FakeReranker",
    "FakeSqlExecutor",
    "FakeTenantStore",
    "FakeTracer",
    "create_fake_container",
]