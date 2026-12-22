"""End-to-end smoke test through every fake adapter interface."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from atlasrag.adapters.fake import create_fake_container
from atlasrag.core.errors import QuotaExceededError, SQLValidationError
from atlasrag.core.interfaces import AuditLogEntry, CostLedgerEntry, ServiceContainer
from atlasrag.core.models import (
    AccessContext,
    Chunk,
    ChunkHit,
    ChunkType,
    Document,
    IndexMeta,
    IngestJob,
    IngestJobStatus,
    LLMRequest,
    ParsedDocument,
    RailContext,
    RailResult,
    SqlResult,
    Tenant,
    TenantQuota,
    TenantStatus,
    TenantTier,
)


@pytest.fixture
def container() -> ServiceContainer:
    return create_fake_container()


@pytest.fixture
def ctx_acme() -> AccessContext:
    return AccessContext.from_user_tenant("alice", "acme", groups=["all-staff"], roles=["employee"])


@pytest.fixture
def ctx_other() -> AccessContext:
    return AccessContext.from_user_tenant("bob", "other-tenant", groups=["all-staff"])


@pytest.fixture
def sample_chunk() -> Chunk:
    return Chunk(
        document_id=uuid4(),
        doc_version=1,
        tenant_id="acme",
        chunk_type=ChunkType.CHILD,
        text="This is a sample chunk about AtlasRAG engineering standards.",
        section_path="Engineering > Standards",
        acl_principals=["public", "role:engineer"],
    )


@pytest.mark.asyncio
class TestLLMClient:
    async def test_generate_deterministic(self, container):
        req = LLMRequest(role="generator", messages=[{"role": "user", "content": "hello"}])
        resp1 = await container.llm_generator.generate(req)
        resp2 = await container.llm_generator.generate(req)
        assert resp1.text == resp2.text  # deterministic
        assert isinstance(resp1.usage, dict)
        assert resp1.latency_ms >= 0
        assert resp1.model == "fake-generator"

    async def test_stream_yields_tokens(self, container):
        req = LLMRequest(role="router", messages=[{"role": "user", "content": "stream me"}])
        tokens = []
        async for token in container.llm_router.stream(req):
            tokens.append(token)
        assert len(tokens) > 0
        assert "".join(tokens).strip() != ""


@pytest.mark.asyncio
class TestEmbedder:
    async def test_embed_deterministic(self, container):
        texts = ["hello world", "foo bar"]
        emb1 = await container.embedder.embed(texts, kind="document")
        emb2 = await container.embedder.embed(texts, kind="document")
        assert emb1 == emb2
        assert len(emb1) == 2
        assert all(len(v) == container.embedder.dim for v in emb1)
        assert container.embedder.dim == 384

    async def test_query_vs_document_kind(self, container):
        eq = await container.embedder.embed(["same text"], kind="query")
        ed = await container.embedder.embed(["same text"], kind="document")
        # Hash-based embedder ignores kind, so equal
        assert eq == ed


@pytest.mark.asyncio
class TestReranker:
    async def test_rerank_returns_top_n(self, container):
        hits = [
            ChunkHit(chunk=Chunk(document_id=uuid4(), doc_version=1, tenant_id="acme", chunk_type=ChunkType.CHILD, text="one", acl_principals=["public"]), score=0.1),
            ChunkHit(chunk=Chunk(document_id=uuid4(), doc_version=1, tenant_id="acme", chunk_type=ChunkType.CHILD, text="two", acl_principals=["public"]), score=0.5),
            ChunkHit(chunk=Chunk(document_id=uuid4(), doc_version=1, tenant_id="acme", chunk_type=ChunkType.CHILD, text="three", acl_principals=["public"]), score=0.3),
        ]
        reranked = await container.reranker.rerank("query", hits, top_n=2)
        assert len(reranked) == 2
        for i, hit in enumerate(reranked):
            assert hit.rank == i + 1
            assert hit.search_type == "reranked"


@pytest.mark.asyncio
class TestChunkStore:
    async def test_upsert_and_dense_search(self, container, ctx_acme, sample_chunk):
        await container.chunk_store.upsert_chunks(sample_chunk.document_id, 1, [sample_chunk])
        hits = await container.chunk_store.dense_search([0.1] * 384, k=10, ctx=ctx_acme)
        assert len(hits) >= 1
        assert all(h.search_type == "dense" for h in hits)
        assert hits[0].chunk.document_id == sample_chunk.document_id

    async def test_dense_search_acl_filters(self, container, ctx_acme, ctx_other, sample_chunk):
        # Chunk accessible to acme (has public)
        await container.chunk_store.upsert_chunks(uuid4(), 1, [sample_chunk])
        # Create a chunk restricted to other tenant
        restricted = Chunk(
            document_id=uuid4(),
            doc_version=1,
            tenant_id="acme",
            chunk_type=ChunkType.CHILD,
            text="secret restricted chunk",
            acl_principals=["role:admin"],  # acme ctx doesn't have role:admin
        )
        await container.chunk_store.upsert_chunks(restricted.document_id, 1, [restricted])
        hits = await container.chunk_store.dense_search([0.1] * 384, k=10, ctx=ctx_acme)
        texts = {h.chunk.text for h in hits}
        assert "secret restricted chunk" not in texts

    async def test_cross_tenant_isolation(self, container, ctx_acme, ctx_other):
        # Insert chunk for acme
        acme_chunk = Chunk(
            document_id=uuid4(), doc_version=1, tenant_id="acme",
            chunk_type=ChunkType.CHILD, text="acme-only data", acl_principals=["public"],
        )
        # Insert chunk for other tenant
        other_chunk = Chunk(
            document_id=uuid4(), doc_version=1, tenant_id="other-tenant",
            chunk_type=ChunkType.CHILD, text="other-tenant secret", acl_principals=["public"],
        )
        await container.chunk_store.upsert_chunks(acme_chunk.document_id, 1, [acme_chunk])
        await container.chunk_store.upsert_chunks(other_chunk.document_id, 1, [other_chunk])

        hits = await container.chunk_store.dense_search([0.1] * 384, k=10, ctx=ctx_acme)
        texts = {h.chunk.text for h in hits}
        assert "acme-only data" in texts
        assert "other-tenant secret" not in texts

        hits_other = await container.chunk_store.dense_search([0.1] * 384, k=10, ctx=ctx_other)
        texts_other = {h.chunk.text for h in hits_other}
        assert "other-tenant secret" in texts_other
        assert "acme-only data" not in texts_other

    async def test_keyword_search(self, container, ctx_acme, sample_chunk):
        await container.chunk_store.upsert_chunks(sample_chunk.document_id, 1, [sample_chunk])
        hits = await container.chunk_store.keyword_search("engineering standards", k=10, ctx=ctx_acme)
        assert len(hits) >= 1
        assert all(h.search_type == "keyword" for h in hits)

    async def test_keyword_search_no_match(self, container, ctx_acme, sample_chunk):
        await container.chunk_store.upsert_chunks(sample_chunk.document_id, 1, [sample_chunk])
        hits = await container.chunk_store.keyword_search("zzz_nomatch_xyz", k=10, ctx=ctx_acme)
        assert len(hits) == 0

    async def test_tombstone_document(self, container, ctx_acme, sample_chunk):
        await container.chunk_store.upsert_chunks(sample_chunk.document_id, 1, [sample_chunk])
        await container.chunk_store.tombstone_document(sample_chunk.document_id)
        hits = await container.chunk_store.dense_search([0.1] * 384, k=10, ctx=ctx_acme)
        assert len(hits) == 0

    async def test_get_chunk_by_id(self, container, ctx_acme, sample_chunk):
        await container.chunk_store.upsert_chunks(sample_chunk.document_id, 1, [sample_chunk])
        got = await container.chunk_store.get_chunk_by_id(sample_chunk.id, ctx_acme)
        assert got is not None
        assert got.id == sample_chunk.id

    async def test_get_chunk_by_id_acl_denied(self, container, ctx_acme, ctx_other):
        chunk = Chunk(
            document_id=uuid4(), doc_version=1, tenant_id="acme",
            chunk_type=ChunkType.CHILD, text="private", acl_principals=["role:admin"],
        )
        await container.chunk_store.upsert_chunks(chunk.document_id, 1, [chunk])
        got = await container.chunk_store.get_chunk_by_id(chunk.id, ctx_acme)
        assert got is None

    async def test_count_chunks(self, container, ctx_acme):
        count_before = await container.chunk_store.count_chunks(ctx_acme)
        for i in range(3):
            chunk = Chunk(
                document_id=uuid4(), doc_version=1, tenant_id="acme",
                chunk_type=ChunkType.CHILD, text=f"count chunk {i}", acl_principals=["public"],
            )
            await container.chunk_store.upsert_chunks(chunk.document_id, 1, [chunk])
        count_after = await container.chunk_store.count_chunks(ctx_acme)
        assert count_after >= count_before + 3


@pytest.mark.asyncio
class TestDocumentParser:
    async def test_parse_plain_text(self, container):
        parser = container.document_parsers[0]
        blob = b"# Hello\n\nThis is a paragraph."
        doc = await parser.parse(blob, {"source": "test"})
        assert isinstance(doc, ParsedDocument)
        assert len(doc.blocks) == 1
        assert doc.blocks[0].type == "paragraph"
        assert "Hello" in doc.blocks[0].text
        assert doc.parser_used == "fake"

    def test_parser_supported_mimes(self, container):
        parser = container.document_parsers[0]
        assert parser.supports("text/markdown", {})
        assert parser.supports("text/plain", {})
        assert not parser.supports("application/pdf", {})


@pytest.mark.asyncio
class TestDocumentStore:
    async def test_crud(self, container, ctx_acme):
        doc = Document(
            tenant_id="acme",
            title="Test Doc",
            mime="text/markdown",
            content_hash="abc123",
            acl_principals=["public"],
        )
        created = await container.document_store.create_document(doc)
        assert created.id is not None
        assert created.tenant_id == "acme"

        got = await container.document_store.get_document(created.id, ctx_acme)
        assert got is not None
        assert got.title == "Test Doc"

        got.title = "Updated Title"
        updated = await container.document_store.update_document(got)
        assert updated.title == "Updated Title"

        docs = await container.document_store.list_documents(ctx_acme)
        assert len(docs) >= 1
        assert any(d.id == created.id for d in docs)

        deleted = await container.document_store.delete_document(created.id, ctx_acme)
        assert deleted is True

    async def test_get_document_cross_tenant_blocked(self, container, ctx_acme, ctx_other):
        doc = Document(
            tenant_id="acme", title="Acme Doc", mime="text/markdown",
            content_hash="hash1", acl_principals=["public"],
        )
        created = await container.document_store.create_document(doc)
        got = await container.document_store.get_document(created.id, ctx_other)
        assert got is None

    async def test_get_document_by_hash(self, container):
        doc = Document(
            tenant_id="acme", title="Hash Doc", mime="text/markdown",
            content_hash="uniquehash99", acl_principals=["public"],
        )
        await container.document_store.create_document(doc)
        found = await container.document_store.get_document_by_hash("acme", "uniquehash99")
        assert found is not None
        assert found.content_hash == "uniquehash99"
        not_found = await container.document_store.get_document_by_hash("acme", "nope")
        assert not_found is None


@pytest.mark.asyncio
class TestIngestJobStore:
    async def test_job_lifecycle(self, container):
        job = IngestJob(
            document_id=uuid4(),
            stage="parse",
            status=IngestJobStatus.PENDING,
        )
        created = await container.ingest_job_store.create_job(job)
        assert created.id is not None

        # List pending BEFORE claiming
        pending = await container.ingest_job_store.list_pending_jobs()
        assert len(pending) >= 1

        got = await container.ingest_job_store.get_job(created.id)
        assert got is not None
        assert got.status == IngestJobStatus.PENDING

        # Claim the job (transitions PENDING -> RUNNING)
        claimed = await container.ingest_job_store.claim_job(created.id, "worker-1")
        assert claimed is not None
        assert claimed.status == IngestJobStatus.RUNNING
        assert claimed.metadata.get("worker_id") == "worker-1"

        # Update the job while running
        claimed.status = IngestJobStatus.COMPLETED
        updated = await container.ingest_job_store.update_job(claimed)
        assert updated.status == IngestJobStatus.COMPLETED


@pytest.mark.asyncio
class TestIndexMetaStore:
    async def test_upsert_and_get(self, container):
        meta = IndexMeta(
            tenant_id="acme",
            embedding_model_id="fake-embedder",
            dim=384,
            chunker_version="v1",
        )
        created = await container.index_meta_store.upsert_index_meta(meta)
        assert created.tenant_id == "acme"

        got = await container.index_meta_store.get_index_meta("acme")
        assert got is not None
        assert got.dim == 384

        deleted = await container.index_meta_store.delete_index_meta("acme")
        assert deleted is True
        assert await container.index_meta_store.get_index_meta("acme") is None


@pytest.mark.asyncio
class TestTenantStore:
    async def test_tenant_crud(self, container):
        tenant = Tenant(
            id="test-tenant",
            name="Test Tenant",
            display_name="Test Tenant Inc",
            tier=TenantTier.PRO,
            status=TenantStatus.ACTIVE,
        )
        created = await container.tenant_store.create_tenant(tenant)
        assert created.id == "test-tenant"

        got = await container.tenant_store.get_tenant("test-tenant")
        assert got is not None
        assert got.name == "Test Tenant"

        got.display_name = "Updated"
        updated = await container.tenant_store.update_tenant(got)
        assert updated.display_name == "Updated"

        tenants = await container.tenant_store.list_tenants()
        assert len(tenants) >= 1

        deleted = await container.tenant_store.delete_tenant("test-tenant", hard=True)
        assert deleted is True
        assert await container.tenant_store.get_tenant("test-tenant") is None

    async def test_soft_delete_default(self, container):
        tenant = Tenant(
            id="soft-tenant", name="Soft", display_name="Soft Tenant",
            status=TenantStatus.ACTIVE,
        )
        await container.tenant_store.create_tenant(tenant)
        deleted = await container.tenant_store.delete_tenant("soft-tenant", hard=False)
        assert deleted is True
        got = await container.tenant_store.get_tenant("soft-tenant")
        assert got is not None
        assert got.status == TenantStatus.DELETED

    async def test_check_quota(self, container):
        tenant = Tenant(
            id="quota-tenant", name="Quota", display_name="Quota Tenant",
            quotas=TenantQuota(max_documents=2, max_chunks=10),
        )
        await container.tenant_store.create_tenant(tenant)
        q1 = await container.tenant_store.check_quota("quota-tenant", "documents", 1)
        assert q1.max_documents == 2
        q2 = await container.tenant_store.check_quota("quota-tenant", "documents", 1)
        assert q2.max_documents == 2
        # Third call would exceed limit of 2
        with pytest.raises(QuotaExceededError):
            await container.tenant_store.check_quota("quota-tenant", "documents", 1)

    async def test_quota_isolation_between_tenants(self, container):
        t1 = Tenant(id="q1", name="T1", display_name="T1", quotas=TenantQuota(max_documents=1))
        t2 = Tenant(id="q2", name="T2", display_name="T2", quotas=TenantQuota(max_documents=100))
        await container.tenant_store.create_tenant(t1)
        await container.tenant_store.create_tenant(t2)
        await container.tenant_store.check_quota("q1", "documents", 1)
        with pytest.raises(QuotaExceededError):
            await container.tenant_store.check_quota("q1", "documents", 1)
        # q2 unaffected
        await container.tenant_store.check_quota("q2", "documents", 50)

    async def test_release_quota(self, container):
        tenant = Tenant(id="rel", name="Rel", display_name="Rel", quotas=TenantQuota(max_documents=5))
        await container.tenant_store.create_tenant(tenant)
        await container.tenant_store.check_quota("rel", "documents", 3)
        await container.tenant_store.release_quota("rel", "documents", 1)
        usage = await container.tenant_store.get_quota_usage("rel")
        assert usage["documents"] == 2


@pytest.mark.asyncio
class TestCostLedger:
    async def test_record_and_query(self, container):
        from uuid import uuid4
        entry = CostLedgerEntry(
            tenant_id="acme",
            user_id="alice",
            trace_id=str(uuid4()),
            model_role="generator",
            provider="fake",
            model="fake-generator",
            input_tokens=10,
            output_tokens=5,
            estimated_cost_usd=0.001,
        )
        await container.cost_ledger.record(entry)
        costs = await container.cost_ledger.get_tenant_costs(
            "acme", datetime.now(UTC) - timedelta(days=1), datetime.now(UTC)
        )
        assert len(costs) >= 1
        assert costs[0].tenant_id == "acme"

    async def test_cost_ledger_tenant_isolation(self, container):
        from uuid import uuid4
        now = datetime.now(UTC)
        await container.cost_ledger.record(CostLedgerEntry(
            tenant_id="acme", user_id="alice", trace_id=str(uuid4()),
            model_role="generator", provider="fake", model="m",
            input_tokens=1, output_tokens=1, estimated_cost_usd=0.001,
        ))
        await container.cost_ledger.record(CostLedgerEntry(
            tenant_id="other", user_id="bob", trace_id=str(uuid4()),
            model_role="generator", provider="fake", model="m",
            input_tokens=1, output_tokens=1, estimated_cost_usd=0.001,
        ))
        acme_costs = await container.cost_ledger.get_tenant_costs("acme", now - timedelta(days=1), now + timedelta(days=1))
        assert all(c.tenant_id == "acme" for c in acme_costs)


@pytest.mark.asyncio
class TestAuditLog:
    async def test_log_and_query(self, container):
        entry = AuditLogEntry(
            tenant_id="acme",
            actor_user_id="alice",
            action="document.upload",
            resource_type="document",
            resource_id="doc-1",
            severity="info",
            details={"size": 100},
        )
        await container.audit_log.log(entry)
        results = await container.audit_log.query(tenant_id="acme")
        assert len(results) >= 1
        assert results[0].action == "document.upload"

    async def test_audit_log_cross_tenant_query(self, container):
        await container.audit_log.log(AuditLogEntry(
            tenant_id="acme", actor_user_id="alice", action="read",
            resource_type="document", severity="info",
        ))
        await container.audit_log.log(AuditLogEntry(
            tenant_id="other", actor_user_id="bob", action="read",
            resource_type="document", severity="critical",
        ))
        acme = await container.audit_log.query(tenant_id="acme")
        assert all(e.tenant_id == "acme" for e in acme)
        critical = await container.audit_log.query(severity="critical")
        assert any(e.tenant_id == "other" for e in critical)


@pytest.mark.asyncio
class TestQueue:
    async def test_send_receive_delete(self, container):
        msg_id = await container.queue.send("ingest-jobs", {"document_id": str(uuid4()), "stage": "parse"})
        assert msg_id
        msgs = await container.queue.receive("ingest-jobs", max_messages=5)
        assert len(msgs) == 1
        assert msgs[0].body["stage"] == "parse"
        await container.queue.delete("ingest-jobs", msgs[0].receipt_handle)
        remaining = await container.queue.receive("ingest-jobs", max_messages=5)
        assert len(remaining) == 0

    async def test_change_visibility_noop(self, container):
        await container.queue.send("q", {"x": 1})
        msgs = await container.queue.receive("q")
        await container.queue.change_visibility("q", msgs[0].receipt_handle, 300)  # should not raise


@pytest.mark.asyncio
class TestObjectStore:
    async def test_put_get_delete_exists(self, container):
        etag = await container.object_store.put("raw", "doc1.pdf", b"%PDF-1.4 fake", content_type="application/pdf")
        assert etag
        assert await container.object_store.exists("raw", "doc1.pdf") is True
        data = await container.object_store.get("raw", "doc1.pdf")
        assert data == b"%PDF-1.4 fake"
        await container.object_store.delete("raw", "doc1.pdf")
        assert await container.object_store.exists("raw", "doc1.pdf") is False

    async def test_presign_urls(self, container):
        get_url = await container.object_store.presign_get("raw", "doc1.pdf")
        put_url = await container.object_store.presign_put("raw", "doc2.pdf")
        assert get_url.startswith("https://")
        assert put_url.startswith("https://")


@pytest.mark.asyncio
class TestCache:
    async def test_get_set_delete_exists(self, container):
        assert await container.cache.exists("k1") is False
        await container.cache.set("k1", b"value1", ttl_seconds=60)
        assert await container.cache.exists("k1") is True
        val = await container.cache.get("k1")
        assert val == b"value1"
        await container.cache.delete("k1")
        assert await container.cache.exists("k1") is False

    async def test_clear_namespace(self, container):
        await container.cache.set("acme:key1", b"v1")
        await container.cache.set("acme:key2", b"v2")
        await container.cache.set("other:key1", b"v3")
        await container.cache.clear_namespace("acme:")
        assert await container.cache.exists("acme:key1") is False
        assert await container.cache.exists("acme:key2") is False
        assert await container.cache.exists("other:key1") is True


@pytest.mark.asyncio
class TestSqlExecutor:
    async def test_select_only(self, container):
        await container.sql_executor.validate("SELECT id FROM chunks WHERE tenant_id = :t")
        result = await container.sql_executor.run(
            "SELECT id FROM chunks WHERE tenant_id = :t", {"t": "acme"}, AccessContext(user_id="alice", tenant_id="acme")
        )
        assert isinstance(result, SqlResult)
        assert result.rows == []  # fake returns empty

    async def test_rejects_non_select(self, container):
        with pytest.raises(SQLValidationError):
            await container.sql_executor.validate("DELETE FROM chunks")
        with pytest.raises(SQLValidationError):
            await container.sql_executor.validate("INSERT INTO chunks VALUES (1)")
        with pytest.raises(SQLValidationError):
            await container.sql_executor.validate("DROP TABLE chunks")
        with pytest.raises(SQLValidationError):
            await container.sql_executor.validate("UPDATE chunks SET text = 'x'")

    async def test_run_invalidates_first(self, container):
        with pytest.raises(SQLValidationError):
            await container.sql_executor.run("DELETE FROM chunks", {}, AccessContext(user_id="alice", tenant_id="acme"))


@pytest.mark.asyncio
class TestTracer:
    def test_span_context_manager(self, container):
        with container.tracer.span("test-span", attr="value") as span:
            span.set_attribute("key", "val")
        # should not raise

    def test_inject_extract_context(self, container):
        carrier: dict[str, str] = {}
        container.tracer.inject_context(carrier)
        assert "trace-id" in carrier
        container.tracer.extract_context(carrier)  # should not raise


@pytest.mark.asyncio
class TestRail:
    async def test_rail_allow(self, container):
        rail = container.rails[0]
        ctx = RailContext(
            access_context=AccessContext(user_id="alice", tenant_id="acme"),
            request_data={"query": "hello"},
        )
        result = await rail.check(ctx)
        assert isinstance(result, RailResult)
        assert result.action == "allow"


@pytest.mark.asyncio
class TestMultiTenancyAcrossInterfaces:
    """Cross-tenant isolation across all retrieval-ish interfaces."""

    async def test_chunk_store_tenant_isolation_dense_and_keyword(self, container):
        ctx_a = AccessContext.from_user_tenant("a-user", "tenant-a", groups=["all-staff"])
        ctx_b = AccessContext.from_user_tenant("b-user", "tenant-b", groups=["all-staff"])

        chunk_a = Chunk(
            document_id=uuid4(), doc_version=1, tenant_id="tenant-a",
            chunk_type=ChunkType.CHILD, text="tenant-a revenue numbers", acl_principals=["public"],
        )
        chunk_b = Chunk(
            document_id=uuid4(), doc_version=1, tenant_id="tenant-b",
            chunk_type=ChunkType.CHILD, text="tenant-b revenue numbers", acl_principals=["public"],
        )
        await container.chunk_store.upsert_chunks(chunk_a.document_id, 1, [chunk_a])
        await container.chunk_store.upsert_chunks(chunk_b.document_id, 1, [chunk_b])

        hits_a = await container.chunk_store.dense_search([0.1] * 384, k=10, ctx=ctx_a)
        hits_b = await container.chunk_store.dense_search([0.1] * 384, k=10, ctx=ctx_b)
        texts_a = {h.chunk.text for h in hits_a}
        texts_b = {h.chunk.text for h in hits_b}
        assert "tenant-a revenue numbers" in texts_a
        assert "tenant-b revenue numbers" not in texts_a
        assert "tenant-b revenue numbers" in texts_b
        assert "tenant-a revenue numbers" not in texts_b

        kw_a = await container.chunk_store.keyword_search("revenue", k=10, ctx=ctx_a)
        kw_b = await container.chunk_store.keyword_search("revenue", k=10, ctx=ctx_b)
        assert any("tenant-a" in h.chunk.text for h in kw_a)
        assert not any("tenant-b" in h.chunk.text for h in kw_a)
        assert any("tenant-b" in h.chunk.text for h in kw_b)
        assert not any("tenant-a" in h.chunk.text for h in kw_b)

    async def test_determinism_across_calls(self, container):
        texts = ["determinism test sentence one", "determinism test sentence two"]
        e1 = await container.embedder.embed(texts, kind="document")
        e2 = await container.embedder.embed(texts, kind="document")
        assert e1 == e2
