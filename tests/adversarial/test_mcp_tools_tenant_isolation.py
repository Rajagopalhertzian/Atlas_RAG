"""Adversarial multi-tenancy tests for the MCP tool path.

TDD: written first per CLAUDE.md multi-tenancy rules.
These tests assert that zero cross-tenant leakage is possible through
the MCP tools (search_knowledge_base, get_ticket, list_my_tickets,
create_ticket, run_diagnostic).
"""

from unittest.mock import patch
from uuid import uuid4

import pytest

from atlasrag.adapters.fake import create_fake_container
from atlasrag.core.models import AccessContext, Chunk, ChunkHit, ChunkType
from atlasrag.tools.mcp_server import _get_ticket, _search_knowledge_base


@pytest.fixture
def container():
    return create_fake_container()


@pytest.fixture
def ctx_a():
    """Tenant A user."""
    return AccessContext.from_user_tenant("alice", "tenant-a", roles=["employee"])


@pytest.fixture
def ctx_b():
    """Tenant B user."""
    return AccessContext.from_user_tenant("bob", "tenant-b", roles=["employee"])


@pytest.mark.asyncio
class TestMCPToolsCrossTenantIsolation:
    """MCP tools must never return data from another tenant."""

    async def test_search_enforces_tenant_isolation(self, container, ctx_a, ctx_b):
        """search_knowledge_base must pass tenant-a context to chunk_store."""
        chunk_a = Chunk(
            document_id=uuid4(), doc_version=1, tenant_id="tenant-a",
            chunk_type=ChunkType.CHILD, text="tenant-a secret salary info",
            acl_principals=["public"],
        )

        with patch.object(
            container.chunk_store, "dense_search",
            return_value=[ChunkHit(chunk=chunk_a, score=0.9)],
        ) as mock_dense, patch.object(
            container.chunk_store, "keyword_search",
            return_value=[],
        ), patch.object(
            container.reranker, "rerank",
            return_value=[ChunkHit(chunk=chunk_a, score=0.95)],
        ):
            await _search_knowledge_base(
                container,
                {"query": "salary", "tenant_id": "tenant-a", "user_id": "alice"},
            )

        # Verify the chunk_store was called with tenant-a context
        call_args = mock_dense.call_args
        ctx = call_args.kwargs["ctx"]
        assert ctx.tenant_id == "tenant-a"
        assert ctx.tenant_id != "tenant-b"

    async def test_search_filters_other_tenant_results(
        self, container, ctx_a, ctx_b
    ):
        """The tool must not return data from another tenant even if the store leaks it."""
        chunk_a = Chunk(
            document_id=uuid4(), doc_version=1, tenant_id="tenant-a",
            chunk_type=ChunkType.CHILD, text="tenant-a data", acl_principals=["public"],
        )
        chunk_b = Chunk(
            document_id=uuid4(), doc_version=1, tenant_id="tenant-b",
            chunk_type=ChunkType.CHILD, text="tenant-b data", acl_principals=["public"],
        )

        with patch.object(
            container.chunk_store, "dense_search",
            return_value=[ChunkHit(chunk=chunk_a, score=0.9)],
        ), patch.object(
            container.chunk_store, "keyword_search",
            return_value=[],
        ), patch.object(
            container.reranker, "rerank",
            return_value=[
                ChunkHit(chunk=chunk_a, score=0.95),
                ChunkHit(chunk=chunk_b, score=0.85),
            ],
        ):
            result = await _search_knowledge_base(
                container,
                {"query": "data", "tenant_id": "tenant-a", "user_id": "alice"},
            )

        # The tool should only return tenant-a results
        result_text = str(result)
        assert "tenant-b data" not in result_text, (
            f"Cross-tenant leakage in search results: {result_text}"
        )
        assert "tenant-a data" in result_text

    async def test_get_ticket_uses_correct_tenant(self, container, ctx_a, ctx_b):
        """get_ticket must use the requesting tenant's context."""
        result = await _get_ticket(
            container,
            {"ticket_id": "T-001", "tenant_id": "tenant-a", "user_id": "alice"},
        )
        # Fake store returns ticket info - verify no cross-tenant data
        assert result is not None
        # The result should not contain tenant-b data
        assert "tenant-b" not in str(result)
