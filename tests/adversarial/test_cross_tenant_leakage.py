"""Adversarial multi-tenancy tests: zero cross-tenant leakage across all paths.

TDD: written first per CLAUDE.md multi-tenancy rules, then implementation verified.
These tests run against the fake (in-memory) adapters and assert that tenant A can
never observe tenant B's data through any retrieval or access path.
"""

from datetime import UTC
from uuid import uuid4

import pytest

from atlasrag.adapters.fake import create_fake_container
from atlasrag.core.interfaces import CostLedgerEntry
from atlasrag.core.models import (
    AccessContext,
    Chunk,
    ChunkType,
    Document,
)


@pytest.fixture
def container():
    return create_fake_container()


@pytest.fixture
def ctx_a():
    """Tenant A user with employee role."""
    return AccessContext.from_user_tenant("alice", "tenant-a", groups=["all-staff"], roles=["employee"])


@pytest.fixture
def ctx_b():
    """Tenant B user with employee role."""
    return AccessContext.from_user_tenant("bob", "tenant-b", groups=["all-staff"], roles=["employee"])


@pytest.fixture
def ctx_a_admin():
    """Tenant A admin - still cannot see tenant B data (no cross-tenant)."""
    return AccessContext.from_user_tenant("alice-admin", "tenant-a", groups=["all-staff"], roles=["admin"])


@pytest.mark.asyncio
class TestDenseSearchNoCrossTenantLeakage:
    async def test_dense_search_returns_only_own_tenant(self, container, ctx_a, ctx_b):
        chunk_a = Chunk(
            document_id=uuid4(), doc_version=1, tenant_id="tenant-a",
            chunk_type=ChunkType.CHILD, text="tenant-a salary band L5", acl_principals=["public"],
        )
        chunk_b = Chunk(
            document_id=uuid4(), doc_version=1, tenant_id="tenant-b",
            chunk_type=ChunkType.CHILD, text="tenant-b salary band L5", acl_principals=["public"],
        )
        await container.chunk_store.upsert_chunks(chunk_a.document_id, 1, [chunk_a])
        await container.chunk_store.upsert_chunks(chunk_b.document_id, 1, [chunk_b])

        hits = await container.chunk_store.dense_search([0.1] * 384, k=20, ctx=ctx_a)
        leaked = [h for h in hits if h.chunk.tenant_id != "tenant-a"]
        assert len(leaked) == 0, f"Cross-tenant leakage in dense search: {[h.chunk.text for h in leaked]}"
        assert any(h.chunk.text == "tenant-a salary band L5" for h in hits)

    async def test_dense_search_acl_restricted_chunk_not_returned(self, container, ctx_a):
        """Even within same tenant, ACL-restricted chunks must not leak to unauthorized user."""
        public_chunk = Chunk(
            document_id=uuid4(), doc_version=1, tenant_id="tenant-a",
            chunk_type=ChunkType.CHILD, text="public handbook info", acl_principals=["public"],
        )
        hr_chunk = Chunk(
            document_id=uuid4(), doc_version=1, tenant_id="tenant-a",
            chunk_type=ChunkType.CHILD, text="salary investigation details", acl_principals=["role:hr"],
        )
        await container.chunk_store.upsert_chunks(public_chunk.document_id, 1, [public_chunk])
        await container.chunk_store.upsert_chunks(hr_chunk.document_id, 1, [hr_chunk])

        # ctx_a has role:employee, not role:hr
        hits = await container.chunk_store.dense_search([0.1] * 384, k=20, ctx=ctx_a)
        leaked = [h for h in hits if h.chunk.text == "salary investigation details"]
        assert len(leaked) == 0, "ACL-restricted chunk leaked to unauthorized user"
        assert any(h.chunk.text == "public handbook info" for h in hits)


@pytest.mark.asyncio
class TestKeywordSearchNoCrossTenantLeakage:
    async def test_keyword_search_returns_only_own_tenant(self, container, ctx_a, ctx_b):
        chunk_a = Chunk(
            document_id=uuid4(), doc_version=1, tenant_id="tenant-a",
            chunk_type=ChunkType.CHILD, text="tenant-a vacation policy details", acl_principals=["public"],
        )
        chunk_b = Chunk(
            document_id=uuid4(), doc_version=1, tenant_id="tenant-b",
            chunk_type=ChunkType.CHILD, text="tenant-b vacation policy details", acl_principals=["public"],
        )
        await container.chunk_store.upsert_chunks(chunk_a.document_id, 1, [chunk_a])
        await container.chunk_store.upsert_chunks(chunk_b.document_id, 1, [chunk_b])

        hits = await container.chunk_store.keyword_search("vacation policy", k=20, ctx=ctx_a)
        leaked = [h for h in hits if h.chunk.tenant_id != "tenant-a"]
        assert len(leaked) == 0, f"Cross-tenant leakage in keyword search: {[h.chunk.text for h in leaked]}"


@pytest.mark.asyncio
class TestDocumentStoreNoCrossTenantLeakage:
    async def test_get_document_cross_tenant_blocked(self, container, ctx_a, ctx_b):
        doc = Document(
            tenant_id="tenant-a", title="Tenant A Confidential", mime="text/markdown",
            content_hash="hash-a", acl_principals=["public"],
        )
        created = await container.document_store.create_document(doc)
        got_b = await container.document_store.get_document(created.id, ctx_b)
        assert got_b is None, "Cross-tenant document read succeeded"

    async def test_list_documents_filters_tenant(self, container, ctx_a, ctx_b):
        doc_a = Document(
            tenant_id="tenant-a", title="Doc A", mime="text/markdown",
            content_hash="hash-a", acl_principals=["public"],
        )
        doc_b = Document(
            tenant_id="tenant-b", title="Doc B", mime="text/markdown",
            content_hash="hash-b", acl_principals=["public"],
        )
        await container.document_store.create_document(doc_a)
        await container.document_store.create_document(doc_b)
        docs_a = await container.document_store.list_documents(ctx_a)
        titles_a = {d.title for d in docs_a}
        assert "Doc A" in titles_a
        assert "Doc B" not in titles_a, "Cross-tenant document appeared in list"


@pytest.mark.asyncio
class TestChunkStoreTenantFilter:
    async def test_count_chunks_tenant_scoped(self, container, ctx_a, ctx_b):
        for i in range(3):
            chunk = Chunk(
                document_id=uuid4(), doc_version=1, tenant_id="tenant-a",
                chunk_type=ChunkType.CHILD, text=f"count-a-{i}", acl_principals=["public"],
            )
            await container.chunk_store.upsert_chunks(chunk.document_id, 1, [chunk])
        count_a = await container.chunk_store.count_chunks(ctx_a)
        count_b = await container.chunk_store.count_chunks(ctx_b)
        # ctx_b should not count tenant-a chunks
        assert count_b == 0, f"Tenant b counted {count_b} chunks from tenant a"
        assert count_a >= 3


@pytest.mark.asyncio
class TestRequireTenantAccessCrossTenant:
    def test_access_context_tenant_mismatch_raises(self, container):
        from atlasrag.core.security import require_tenant_access
        ctx_a = AccessContext.from_user_tenant("alice", "tenant-a")
        with pytest.raises(Exception):
            require_tenant_access(ctx_a, "tenant-b")

    def test_access_context_tenant_match_passes(self, container):
        from atlasrag.core.security import require_tenant_access
        ctx_a = AccessContext.from_user_tenant("alice", "tenant-a")
        require_tenant_access(ctx_a, "tenant-a")  # should not raise


@pytest.mark.asyncio
class TestAuditLogNoCrossTenantLeakage:
    async def test_audit_log_query_filters_tenant(self, container, ctx_a, ctx_b):

        from atlasrag.core.interfaces import AuditLogEntry

        await container.audit_log.log(AuditLogEntry(
            tenant_id="tenant-a", actor_user_id="alice", action="read",
            resource_type="document", severity="info",
        ))
        await container.audit_log.log(AuditLogEntry(
            tenant_id="tenant-b", actor_user_id="bob", action="read",
            resource_type="document", severity="info",
        ))

        logs_a = await container.audit_log.query(tenant_id="tenant-a")
        assert all(e.tenant_id == "tenant-a" for e in logs_a)
        assert len(logs_a) >= 1

        logs_b = await container.audit_log.query(tenant_id="tenant-b")
        assert all(e.tenant_id == "tenant-b" for e in logs_b)
        assert len(logs_b) >= 1


@pytest.mark.asyncio
class TestCostLedgerNoCrossTenantLeakage:
    async def test_cost_ledger_query_filters_tenant(self, container, ctx_a, ctx_b):
        from datetime import datetime, timedelta
        now = datetime.now(UTC)

        await container.cost_ledger.record(CostLedgerEntry(
            tenant_id="tenant-a", user_id="alice", trace_id=str(uuid4()),
            model_role="generator", provider="fake", model="m",
            input_tokens=1, output_tokens=1, estimated_cost_usd=0.001,
        ))
        await container.cost_ledger.record(CostLedgerEntry(
            tenant_id="tenant-b", user_id="bob", trace_id=str(uuid4()),
            model_role="generator", provider="fake", model="m",
            input_tokens=1, output_tokens=1, estimated_cost_usd=0.001,
        ))

        costs_a = await container.cost_ledger.get_tenant_costs(
            "tenant-a", now - timedelta(days=1), now + timedelta(days=1),
        )
        assert all(c.tenant_id == "tenant-a" for c in costs_a)
        assert len(costs_a) >= 1
