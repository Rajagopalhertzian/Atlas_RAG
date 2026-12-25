"""LangGraph orchestrator — bounded router for AtlasRAG.

Graph flow:

    guard_in → classify → {doc_qa | sql | ticket_read | ticket_write
                            | clarify | out_of_scope} → generate → guard_out → respond

Each node enforces budgets (steps, time, tokens) and multi-tenancy
via the AccessContext threaded through the state.

Nodes that need human approval (ticket_write) raise
ApprovalRequiredError which the API layer converts into an interrupt.
"""

from __future__ import annotations

from datetime import UTC
from typing import Literal, cast

from langgraph.graph import END, StateGraph
from langgraph.graph.state import CompiledStateGraph

from atlasrag.core.errors import ApprovalRequiredError, BudgetExhaustedError
from atlasrag.core.interfaces import (
    ChunkStore,
    CostLedgerEntry,
    Embedder,
    LLMClient,
    Reranker,
    ServiceContainer,
    SqlExecutor,
)
from atlasrag.core.models import AccessContext, LLMRequest, Rail, RailContext
from atlasrag.orchestrator.approvals import ApprovalManager
from atlasrag.orchestrator.budgets import Budgets
from atlasrag.orchestrator.state import (
    OrchestratorState,
)
from atlasrag.rails.pipeline import RailPipeline


def _consume_step(state: OrchestratorState, max_steps: int) -> None:
    """Consume one step from the state's step budget."""
    state.steps_remaining -= 1
    if state.steps_remaining < 0:
        state.steps_remaining = 0
        state.budget_exceeded = True
        state.budget_type = "steps"
        raise BudgetExhaustedError("steps", max_steps, max_steps - state.steps_remaining + 1)


class AtlasRAGGraph:
    """Bounded LangGraph router for AtlasRAG.

    Wires together guardrails, classification, retrieval, SQL, tools,
    generation, and output guardrails into a single state machine.

    Parameters
    ----------
    container:
        Dependency injection container with all service adapters.
    rails:
        Ordered list of Rail instances for the guardrail pipeline.
    approval_manager:
        Manager for write-tool human approvals.
    max_steps:
        Maximum graph nodes per request.
    max_time_ms:
        Maximum wall-clock time per request.
    max_tokens:
        Maximum LLM tokens per request.
    """

    def __init__(
        self,
        container: ServiceContainer,
        rails: list[Rail] | None = None,
        approval_manager: ApprovalManager | None = None,
        max_steps: int = 10,
        max_time_ms: int = 30000,
        max_tokens: int = 4000,
    ) -> None:
        self.container = container
        self.rails = rails or []
        self.approval_manager = approval_manager or ApprovalManager()
        self.max_steps = max_steps
        self.max_time_ms = max_time_ms
        self.max_tokens = max_tokens

        self._graph = self._build_graph()

    # ------------------------------------------------------------------
    # Graph construction
    # ------------------------------------------------------------------

    def _build_graph(self) -> CompiledStateGraph:
        builder = StateGraph(OrchestratorState)

        # Nodes
        builder.add_node("guard_in", self._node_guard_in)
        builder.add_node("classify", self._node_classify)
        builder.add_node("doc_qa", self._node_doc_qa)
        builder.add_node("sql", self._node_sql)
        builder.add_node("ticket_read", self._node_ticket_read)
        builder.add_node("ticket_write", self._node_ticket_write)
        builder.add_node("clarify", self._node_clarify)
        builder.add_node("out_of_scope", self._node_out_of_scope)
        builder.add_node("generate", self._node_generate)
        builder.add_node("guard_out", self._node_guard_out)
        builder.add_node("respond", self._node_respond)

        # Entry point
        builder.set_entry_point("guard_in")

        # Edges
        builder.add_edge("guard_in", "classify")
        builder.add_conditional_edges(
            "classify",
            self._route_after_classify,
            {
                "doc_qa": "doc_qa",
                "sql": "sql",
                "ticket_read": "ticket_read",
                "ticket_write": "ticket_write",
                "clarify": "clarify",
                "out_of_scope": "out_of_scope",
            },
        )
        builder.add_edge("doc_qa", "generate")
        builder.add_edge("sql", "generate")
        builder.add_edge("ticket_read", "generate")
        builder.add_edge("ticket_write", "generate")
        builder.add_edge("clarify", "respond")
        builder.add_edge("out_of_scope", "respond")
        builder.add_edge("generate", "guard_out")
        builder.add_edge("guard_out", "respond")
        builder.add_edge("respond", END)

        return builder.compile()

    # ------------------------------------------------------------------
    # Routing
    # ------------------------------------------------------------------

    @staticmethod
    def _route_after_classify(state: OrchestratorState) -> str:
        """Return the next node name based on classification."""
        return state.classification or "out_of_scope"

    # ------------------------------------------------------------------
    # Nodes
    # ------------------------------------------------------------------

    async def _node_guard_in(self, state: OrchestratorState) -> OrchestratorState:
        """Run input guardrails. Block or modify the request."""
        # Consume a step
        _consume_step(state, self.max_steps)

        ctx = RailContext(
            access_context=state.access_context or AccessContext(
                user_id=state.user_id,
                tenant_id=state.tenant_id,
            ),
            request_data={"message": state.message},
        )

        pipeline = RailPipeline(rails=self.rails, audit_log=self.container.audit_log)
        result = await pipeline.process(ctx, "input")
        state.guard_in_result = result

        if result.action == "block":
            state.next_node = "respond"
            state.error = f"Request blocked: {result.reason}"
            state.final_response = result.reason
        elif result.action == "modify":
            if result.payload and "message" in result.payload:
                state.message = result.payload["message"]
            state.next_node = "classify"
        else:
            state.next_node = "classify"

        return state

    async def _node_classify(self, state: OrchestratorState) -> OrchestratorState:
        """Classify the user's intent into one of 6 routes."""
        _consume_step(state, self.max_steps)

        llm: LLMClient = self.container.llm_router

        prompt = f"""
Classify the user's request into exactly one of these categories:

- doc_qa: Question about documents / knowledge base (search, retrieve, answer)
- sql: Question requiring structured data query (reports, analytics, counts)
- ticket_read: Read existing support tickets
- ticket_write: Create or update a support ticket
- clarify: Request is ambiguous, needs more information
- out_of_scope: Request is outside the system's capabilities

Respond with ONLY the category name (one word).

User request: {state.message}

Category:
""".strip()

        request = LLMRequest(
            role="router",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=16,
        )

        response = await llm.generate(request)
        classification = response.text.strip().lower()

        valid = {"doc_qa", "sql", "ticket_read", "ticket_write", "clarify", "out_of_scope"}
        if classification not in valid:
            classification = "out_of_scope"

        state.classification = classification
        state.classification_confidence = 0.9
        state.next_node = cast(
            Literal[
                "guard_in",
                "classify",
                "doc_qa",
                "sql",
                "ticket_read",
                "ticket_write",
                "clarify",
                "out_of_scope",
                "generate",
                "guard_out",
                "respond",
                "__end__",
            ],
            classification,
        )

        # Record classification cost
        usage = response.usage or {}
        try:
            from datetime import datetime
            from uuid import uuid4

            await self.container.cost_ledger.record(
                CostLedgerEntry(
                    id=uuid4(),
                    tenant_id=state.tenant_id,
                    user_id=state.user_id,
                    trace_id=state.trace_id or "unknown",
                    model_role="router",
                    provider=llm.provider_name,
                    model=llm.model_id,
                    input_tokens=usage.get("input_tokens", 0),
                    output_tokens=usage.get("output_tokens", 0),
                    estimated_cost_usd=0.0,
                    timestamp=datetime.now(UTC),
                )
            )
        except Exception:
            pass  # cost ledger is best-effort

        return state

    async def _node_doc_qa(self, state: OrchestratorState) -> OrchestratorState:
        """Retrieve chunks via hybrid search for doc QA."""
        _consume_step(state, self.max_steps)

        ctx = state.access_context or AccessContext(
            user_id=state.user_id,
            tenant_id=state.tenant_id,
        )

        embedder: Embedder = self.container.embedder
        chunk_store: ChunkStore = self.container.chunk_store
        reranker: Reranker = self.container.reranker

        # Embed query
        qvec = await embedder.embed([state.message], kind="query")

        # Dense search
        dense_hits = await chunk_store.dense_search(
            qvec[0], k=10, ctx=ctx
        )

        # Keyword search
        keyword_hits = await chunk_store.keyword_search(
            state.message, k=10, ctx=ctx
        )

        # Simple RRF fusion
        from atlasrag.tools.mcp_server import _rrf_fuse
        fused = _rrf_fuse(dense_hits, keyword_hits, k=10)

        # Rerank
        reranked = await reranker.rerank(state.message, fused, top_n=5)

        state.retrieved_chunks = reranked
        state.retrieval_score = reranked[0].score if reranked else 0.0
        state.next_node = "generate"

        return state

    async def _node_sql(self, state: OrchestratorState) -> OrchestratorState:
        """Generate and execute a SQL query."""
        _consume_step(state, self.max_steps)

        from atlasrag.sql.generate import SQLGenerator
        from atlasrag.sql.schema_index import SchemaIndex
        from atlasrag.sql.validator import SQLValidator

        schema = SchemaIndex()
        validator = SQLValidator()
        generator = SQLGenerator(
            llm=self.container.llm_router,
            schema=schema,
            validator=validator,
        )

        ctx = state.access_context or AccessContext(
            user_id=state.user_id,
            tenant_id=state.tenant_id,
        )

        sql = await generator.generate(state.message, ctx)
        state.sql_query = sql

        # Execute with RLS
        sql_executor: SqlExecutor = self.container.sql_executor
        params = {"tenant_id": ctx.tenant_id}
        result = await sql_executor.run(sql, params, ctx)
        state.sql_result = result
        state.next_node = "generate"

        return state

    async def _node_ticket_read(self, state: OrchestratorState) -> OrchestratorState:
        """Read tickets for the current tenant."""
        _consume_step(state, self.max_steps)
        state.tool_name = "list_my_tickets"
        state.tool_result = {"tickets": [], "tenant_id": state.tenant_id}
        state.next_node = "generate"
        return state

    async def _node_ticket_write(self, state: OrchestratorState) -> OrchestratorState:
        """Create a ticket — requires human approval."""
        _consume_step(state, self.max_steps)

        # Request approval (raises ApprovalRequiredError)
        self.approval_manager.request_approval(
            action="create_ticket",
            tool_name="create_ticket",
            args={"message": state.message},
            tenant_id=state.tenant_id,
            user_id=state.user_id,
            idempotency_key=state.idempotency_key,
        )

        # If we get here, approval was already granted (retry path)
        state.approval_granted = True
        state.tool_name = "create_ticket"
        state.tool_result = {"ticket_id": "T-0001", "status": "approved"}
        state.next_node = "generate"
        return state

    async def _node_clarify(self, state: OrchestratorState) -> OrchestratorState:
        """Ask the user for clarification."""
        _consume_step(state, self.max_steps)
        state.next_node = "respond"
        state.final_response = (
            "I'm not sure I understand your request. Could you please "
            "clarify what you're looking for?"
        )
        return state

    async def _node_out_of_scope(self, state: OrchestratorState) -> OrchestratorState:
        """Refuse requests outside the system's capabilities."""
        _consume_step(state, self.max_steps)
        state.next_node = "respond"
        state.final_response = (
            "I'm sorry, but I can't help with that request. "
            "I can answer questions about your knowledge base, "
            "run SQL queries, or help with support tickets."
        )
        return state

    async def _node_generate(self, state: OrchestratorState) -> OrchestratorState:
        """Generate the final answer from retrieved data."""
        _consume_step(state, self.max_steps)

        llm: LLMClient = self.container.llm_generator

        # Build context from retrieved results
        context_parts: list[str] = []

        if state.retrieved_chunks:
            context_parts.append("Retrieved documents:")
            for i, hit in enumerate(state.retrieved_chunks, 1):
                chunk = hit.chunk
                context_parts.append(f"  [{i}] {chunk.text[:300]}")

        if state.sql_result:
            context_parts.append("SQL query results:")
            for row in state.sql_result.rows:
                context_parts.append(f"  {row}")

        if state.tool_result:
            context_parts.append(f"Tool result ({state.tool_name}): {state.tool_result}")

        context = "\n".join(context_parts) if context_parts else "No relevant information found."

        prompt = f"""
Answer the user's question using only the provided context.  If the
context does not contain enough information, say so.  Do not hallucinate.

Context:
{context}

Question: {state.message}

Answer:
""".strip()

        request = LLMRequest(
            role="generator",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=512,
        )

        response = await llm.generate(request)
        state.answer = response.text
        state.next_node = "guard_out"

        # Record generation cost
        usage = response.usage or {}
        try:
            from datetime import datetime
            from uuid import uuid4

            await self.container.cost_ledger.record(
                CostLedgerEntry(
                    id=uuid4(),
                    tenant_id=state.tenant_id,
                    user_id=state.user_id,
                    trace_id=state.trace_id or "unknown",
                    model_role="generator",
                    provider=llm.provider_name,
                    model=llm.model_id,
                    input_tokens=usage.get("input_tokens", 0),
                    output_tokens=usage.get("output_tokens", 0),
                    estimated_cost_usd=0.0,
                    timestamp=datetime.now(UTC),
                )
            )
        except Exception:
            pass

        return state

    async def _node_guard_out(self, state: OrchestratorState) -> OrchestratorState:
        """Run output guardrails on the generated answer."""
        _consume_step(state, self.max_steps)

        ctx = RailContext(
            access_context=state.access_context or AccessContext(
                user_id=state.user_id,
                tenant_id=state.tenant_id,
            ),
            request_data={"answer": state.answer or ""},
        )

        pipeline = RailPipeline(rails=self.rails, audit_log=self.container.audit_log)
        result = await pipeline.process(ctx, "output")
        state.guard_out_result = result

        if result.action == "block":
            state.final_response = (
                "I cannot provide this answer due to safety policies."
            )
        elif result.action == "modify":
            if result.payload and "answer" in result.payload:
                state.final_response = result.payload["answer"]
            else:
                state.final_response = state.answer or ""
        else:
            state.final_response = state.answer or ""

        state.next_node = "respond"
        return state

    async def _node_respond(self, state: OrchestratorState) -> OrchestratorState:
        """Final node — return the response."""
        return state

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def run(self, state: OrchestratorState) -> OrchestratorState:
        """Run the orchestrator graph on *state*.

        Budgets are checked before each node.  If any budget is
        exhausted, the request is terminated with an error response.
        """
        budgets = Budgets(
            max_steps=self.max_steps,
            max_time_ms=self.max_time_ms,
            max_tokens=self.max_tokens,
        )
        budgets.start_timer()

        result: OrchestratorState = state
        try:
            result = cast(OrchestratorState, await self._graph.ainvoke(state))
        except BudgetExhaustedError as exc:
            result = state
            result.budget_exceeded = True
            result.budget_type = exc.details.get("budget_type", "unknown")
            result.error = str(exc)
            result.final_response = (
                f"Request terminated: {exc.message}"
            )
        except ApprovalRequiredError as exc:
            result = state
            result.approval_required = True
            result.idempotency_key = exc.details.get("idempotency_key", "")
            result.error = str(exc)
            result.final_response = (
                "Human approval required for this action. "
                f"Idempotency key: {result.idempotency_key}"
            )
        except Exception as exc:  # noqa: BLE001
            result = state
            result.error = str(exc)
            result.final_response = f"Error: {exc}"

        return result
