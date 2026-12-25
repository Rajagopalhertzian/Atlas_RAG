"""Tests for tools/mcp_server.py — MCP tool implementations."""

from unittest.mock import AsyncMock

import pytest

from atlasrag.tools.mcp_server import (
    _create_ticket,
    _get_ticket,
    _list_my_tickets,
    _run_diagnostic,
    _search_knowledge_base,
)


class FakeContainer:
    """Minimal fake container for MCP tool tests."""

    def __init__(self):
        self.audit_log = AsyncMock()
        self.cost_ledger = AsyncMock()

        self.embedder = AsyncMock()
        self.embedder.embed.return_value = [[0.1, 0.2, 0.3]]

        self.reranker = AsyncMock()
        self.reranker.rerank.return_value = []

        self.chunk_store = AsyncMock()
        self.chunk_store.dense_search.return_value = []
        self.chunk_store.keyword_search.return_value = []


class TestSearchKnowledgeBase:
    """Test the search_knowledge_base tool."""

    @pytest.mark.asyncio
    async def test_search_returns_results(self):
        container = FakeContainer()
        from uuid import uuid4

        from atlasrag.core.models import Chunk, ChunkHit, ChunkType

        chunk = Chunk(
            id=uuid4(),
            document_id=uuid4(),
            doc_version=1,
            tenant_id="acme",
            chunk_type=ChunkType.CHILD,
            text="This is a test document about policies.",
        )
        hit = ChunkHit(chunk=chunk, score=0.9, rank=1, search_type="dense")
        container.chunk_store.dense_search.return_value = [hit]
        container.chunk_store.keyword_search.return_value = []
        container.reranker.rerank.return_value = [hit]

        result = await _search_knowledge_base(
            container,
            {"query": "policies", "tenant_id": "acme", "user_id": "alice", "k": 5},
        )

        assert len(result) == 1
        assert "policies" in result[0].text.lower() or "test document" in result[0].text

    @pytest.mark.asyncio
    async def test_search_enforces_tenant(self):
        container = FakeContainer()
        container.chunk_store.dense_search.return_value = []
        container.chunk_store.keyword_search.return_value = []
        container.reranker.rerank.return_value = []

        await _search_knowledge_base(
            container,
            {"query": "test", "tenant_id": "acme", "user_id": "alice"},
        )

        # Verify chunk_store was called with tenant context
        assert container.chunk_store.dense_search.called
        call_args = container.chunk_store.dense_search.call_args
        ctx = call_args.kwargs["ctx"]  # ctx is a keyword argument
        assert ctx.tenant_id == "acme"


class TestGetTicket:
    """Test the get_ticket tool."""

    @pytest.mark.asyncio
    async def test_get_ticket_returns_info(self):
        container = FakeContainer()
        result = await _get_ticket(
            container,
            {"ticket_id": "T-123", "tenant_id": "acme", "user_id": "alice"},
        )
        assert len(result) == 1
        assert "T-123" in result[0].text
        assert "acme" in result[0].text


class TestListMyTickets:
    """Test the list_my_tickets tool."""

    @pytest.mark.asyncio
    async def test_list_tickets_returns_empty(self):
        container = FakeContainer()
        result = await _list_my_tickets(
            container,
            {"tenant_id": "acme", "user_id": "alice", "limit": 10},
        )
        assert len(result) == 1
        assert "acme" in result[0].text


class TestCreateTicket:
    """Test the create_ticket tool."""

    @pytest.mark.asyncio
    async def test_create_ticket_returns_pending(self):
        container = FakeContainer()
        result = await _create_ticket(
            container,
            {
                "title": "Test ticket",
                "description": "Something is broken",
                "tenant_id": "acme",
                "user_id": "alice",
                "idempotency_key": "key-1",
            },
        )
        assert len(result) == 1
        text = result[0].text
        assert "key-1" in text or "approval" in text.lower() or "blocked" in text.lower()


class TestRunDiagnostic:
    """Test the run_diagnostic tool."""

    @pytest.mark.asyncio
    async def test_diagnostic_connectivity(self):
        container = FakeContainer()
        result = await _run_diagnostic(
            container,
            {"check": "connectivity", "tenant_id": "acme", "user_id": "alice"},
        )
        assert "OK" in result[0].text

    @pytest.mark.asyncio
    async def test_diagnostic_unknown(self):
        container = FakeContainer()
        result = await _run_diagnostic(
            container,
            {"check": "unknown_check", "tenant_id": "acme", "user_id": "alice"},
        )
        assert "Unknown" in result[0].text
