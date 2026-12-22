"""Tests for retrieval/acl.py - SQL predicate builder and assert_authorized.

TDD: tests written first, then implementation.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from atlasrag.core.models import AccessContext, Chunk, ChunkHit, ChunkType
from atlasrag.retrieval.acl import assert_authorized, build_sql_predicate


@pytest.fixture
def ctx_alice():
    return AccessContext(
        user_id="alice",
        tenant_id="acme",
        principals={"user:alice", "tenant:acme", "group:all-staff", "group:engineering", "public"},
        roles=set(),
    )


@pytest.fixture
def ctx_bob():
    return AccessContext(
        user_id="bob",
        tenant_id="acme",
        principals={"user:bob", "tenant:acme", "group:all-staff", "group:hr", "public"},
        roles=set(),
    )


@pytest.fixture
def ctx_other_tenant():
    return AccessContext(
        user_id="mallory",
        tenant_id="other_corp",
        principals={"user:mallory", "tenant:other_corp", "public"},
        roles=set(),
    )


@pytest.fixture
def ctx_eve():
    return AccessContext(
        user_id="eve",
        tenant_id="acme",
        principals={"user:eve", "tenant:acme", "group:contractors", "public"},
        roles=set(),
    )


@pytest.fixture
def public_chunk():
    return Chunk(
        id=uuid4(),
        document_id=uuid4(),
        doc_version=1,
        tenant_id="acme",
        chunk_type=ChunkType.CHILD,
        text="public info",
        acl_principals=[],
    )


@pytest.fixture
def hr_chunk():
    return Chunk(
        id=uuid4(),
        document_id=uuid4(),
        doc_version=1,
        tenant_id="acme",
        chunk_type=ChunkType.CHILD,
        text="HR salary info",
        acl_principals=["group:hr"],
    )


@pytest.fixture
def engineering_chunk():
    return Chunk(
        id=uuid4(),
        document_id=uuid4(),
        doc_version=1,
        tenant_id="acme",
        chunk_type=ChunkType.CHILD,
        text="engineering standards",
        acl_principals=["group:engineering"],
    )


class TestBuildSqlPredicate:
    """Test the SQL predicate builder for ACL filtering."""

    def test_returns_tenant_isolation(self, ctx_alice):
        predicate, params = build_sql_predicate(ctx_alice)
        assert "tenant_id" in predicate
        assert "is_current" in predicate
        assert "deleted_at" in predicate
        assert "acl_principals" in predicate

    def test_params_include_tenant_id(self, ctx_alice):
        predicate, params = build_sql_predicate(ctx_alice)
        assert params.get("tenant_id") == "acme"

    def test_params_include_principals(self, ctx_alice):
        predicate, params = build_sql_predicate(ctx_alice)
        assert "principals" in params
        # principals should be an array for PostgreSQL ANY/overlap operator
        assert isinstance(params["principals"], list)

    def test_no_cross_tenant(self, ctx_alice, ctx_other_tenant):
        pred_a, params_a = build_sql_predicate(ctx_alice)
        pred_b, params_b = build_sql_predicate(ctx_other_tenant)
        assert params_a["tenant_id"] != params_b["tenant_id"]

    def test_predicate_is_where_clause(self, ctx_alice):
        predicate, params = build_sql_predicate(ctx_alice)
        # Should be usable as a WHERE clause fragment
        assert predicate.strip().upper().startswith("(") or predicate.strip().upper().startswith("TENANT_ID")


class TestAssertAuthorized:
    """Test the post-retrieval ACL re-check."""

    def test_allows_public_chunk(self, ctx_alice, public_chunk):
        hits = [ChunkHit(chunk=public_chunk, score=0.9, search_type="dense")]
        result = assert_authorized(hits, ctx_alice)
        assert len(result) == 1
        assert result[0].chunk.id == public_chunk.id

    def test_blocks_hr_chunk_for_engineer(self, ctx_alice, hr_chunk):
        hits = [ChunkHit(chunk=hr_chunk, score=0.9, search_type="dense")]
        result = assert_authorized(hits, ctx_alice)
        assert len(result) == 0

    def test_allows_hr_chunk_for_hr_user(self, ctx_bob, hr_chunk):
        hits = [ChunkHit(chunk=hr_chunk, score=0.9, search_type="dense")]
        result = assert_authorized(hits, ctx_bob)
        assert len(result) == 1

    def test_filters_mixed_chunks(self, ctx_alice, public_chunk, hr_chunk, engineering_chunk):
        hits = [
            ChunkHit(chunk=public_chunk, score=0.9, search_type="dense"),
            ChunkHit(chunk=hr_chunk, score=0.8, search_type="dense"),
            ChunkHit(chunk=engineering_chunk, score=0.7, search_type="dense"),
        ]
        result = assert_authorized(hits, ctx_alice)
        ids = {h.chunk.id for h in result}
        assert public_chunk.id in ids
        assert engineering_chunk.id in ids
        assert hr_chunk.id not in ids

    def test_empty_list_returns_empty(self, ctx_alice):
        result = assert_authorized([], ctx_alice)
        assert result == []

    def test_cross_tenant_chunk_blocked(self, ctx_alice, hr_chunk):
        # Chunk from a different tenant should be blocked
        hr_chunk.tenant_id = "other_tenant"
        hits = [ChunkHit(chunk=hr_chunk, score=0.9, search_type="dense")]
        result = assert_authorized(hits, ctx_alice)
        assert len(result) == 0
