"""Tests for orchestrator/graph.py — node-level tests with mocked container."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from atlasrag.core.errors import ApprovalRequiredError, BudgetExhaustedError
from atlasrag.core.models import AccessContext
from atlasrag.orchestrator.graph import AtlasRAGGraph, _consume_step
from atlasrag.orchestrator.state import OrchestratorState


class FakeContainer:
    """Minimal fake container for graph tests."""

    def __init__(self):
        self.audit_log = AsyncMock()
        self.cost_ledger = AsyncMock()

        # LLM clients
        self.llm_router = AsyncMock()
        self.llm_generator = AsyncMock()

        # Services
        self.embedder = AsyncMock()
        self.reranker = AsyncMock()
        self.chunk_store = AsyncMock()
        self.sql_executor = AsyncMock()


class TestConsumeStep:
    """Test the _consume_step helper."""

    def test_consume_within_budget(self):
        state = OrchestratorState(user_id="u", tenant_id="t", message="hi")
        state.steps_remaining = 5
        _consume_step(state, 10)
        assert state.steps_remaining == 4
        assert not state.budget_exceeded

    def test_consume_exceeds_budget(self):
        state = OrchestratorState(user_id="u", tenant_id="t", message="hi")
        state.steps_remaining = 0
        state.budget_exceeded = False
        with pytest.raises(BudgetExhaustedError):
            _consume_step(state, 10)
        assert state.budget_exceeded is True
        assert state.budget_type == "steps"


class TestGraphNodes:
    """Test individual graph nodes."""

    @pytest.fixture
    def container(self):
        return FakeContainer()

    @pytest.fixture
    def graph(self, container):
        return AtlasRAGGraph(container=container)

    @pytest.mark.asyncio
    async def test_guard_in_allows(self, graph, container):
        state = OrchestratorState(
            user_id="alice",
            tenant_id="acme",
            message="Hello",
            access_context=AccessContext.from_user_tenant("alice", "acme"),
        )
        result = await graph._node_guard_in(state)
        assert result.next_node == "classify"
        assert result.error is None

    @pytest.mark.asyncio
    async def test_guard_in_blocks(self, graph, container):
        # Make the rail pipeline return block by patching
        from atlasrag.rails.pipeline import RailPipeline
        original_process = RailPipeline.process

        async def mock_process(self, ctx, stage):
            from atlasrag.core.models import RailResult
            return RailResult(action="block", reason="blocked by rail")

        RailPipeline.process = mock_process
        try:
            state = OrchestratorState(
                user_id="alice",
                tenant_id="acme",
                message="Hello",
                access_context=AccessContext.from_user_tenant("alice", "acme"),
            )
            result = await graph._node_guard_in(state)
            assert result.next_node == "respond"
            assert "blocked" in result.error
        finally:
            RailPipeline.process = original_process

    @pytest.mark.asyncio
    async def test_classify_doc_qa(self, graph, container):
        container.llm_router.generate.return_value = MagicMock(
            text="doc_qa",
            usage={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
        )
        state = OrchestratorState(
            user_id="alice",
            tenant_id="acme",
            message="What is the policy?",
            access_context=AccessContext.from_user_tenant("alice", "acme"),
        )
        result = await graph._node_classify(state)
        assert result.classification == "doc_qa"
        assert result.next_node == "doc_qa"

    @pytest.mark.asyncio
    async def test_classify_out_of_scope(self, graph, container):
        container.llm_router.generate.return_value = MagicMock(
            text="invalid_category",
            usage={"input_tokens": 10, "output_tokens": 5},
        )
        state = OrchestratorState(
            user_id="alice",
            tenant_id="acme",
            message="Hello",
            access_context=AccessContext.from_user_tenant("alice", "acme"),
        )
        result = await graph._node_classify(state)
        assert result.classification == "out_of_scope"

    @pytest.mark.asyncio
    async def test_clarify_node(self, graph, container):
        state = OrchestratorState(
            user_id="alice",
            tenant_id="acme",
            message="?",
            access_context=AccessContext.from_user_tenant("alice", "acme"),
        )
        result = await graph._node_clarify(state)
        assert result.next_node == "respond"
        assert "clarify" in result.final_response.lower()

    @pytest.mark.asyncio
    async def test_out_of_scope_node(self, graph, container):
        state = OrchestratorState(
            user_id="alice",
            tenant_id="acme",
            message="?",
            access_context=AccessContext.from_user_tenant("alice", "acme"),
        )
        result = await graph._node_out_of_scope(state)
        assert result.next_node == "respond"
        assert "can't help" in result.final_response.lower()

    @pytest.mark.asyncio
    async def test_ticket_write_requests_approval(self, graph, container):
        state = OrchestratorState(
            user_id="alice",
            tenant_id="acme",
            message="Create a ticket",
            access_context=AccessContext.from_user_tenant("alice", "acme"),
            idempotency_key="key-1",
        )
        with pytest.raises(ApprovalRequiredError):
            await graph._node_ticket_write(state)

    @pytest.mark.asyncio
    async def test_route_after_classify(self, graph):
        state = OrchestratorState(
            user_id="alice",
            tenant_id="acme",
            message="hi",
            classification="sql",
        )
        route = graph._route_after_classify(state)
        assert route == "sql"

    @pytest.mark.asyncio
    async def test_route_defaults_to_out_of_scope(self, graph):
        state = OrchestratorState(
            user_id="alice",
            tenant_id="acme",
            message="hi",
            classification=None,
        )
        route = graph._route_after_classify(state)
        assert route == "out_of_scope"
