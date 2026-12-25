"""Typed LangGraph state for the AtlasRAG orchestrator.

This module defines the shared state object that flows through every node
of the LangGraph router.  All fields are typed so that the graph's type
checker can catch bugs at authoring time.

Multi-tenancy: every request carries ``tenant_id`` (and principals) inside
``access_context``, which is threaded through every node so that RLS,
ACL filtering, audit logging and cost ledger entries are all tenant-scoped.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from atlasrag.core.models import AccessContext, ChunkHit, RailResult, SqlResult


class OrchestratorState(BaseModel):
    """State shared across all LangGraph nodes.

    Nodes read from and write to this object.  The graph transitions
    between nodes based on ``next_node``; ``budget_exceeded`` and
    ``approval_pending`` cause early termination with an error response.
    """

    # ---- Request context ----
    user_id: str
    tenant_id: str
    message: str
    session_id: str | None = None

    # Tenant context derived from the authenticated JWT
    access_context: AccessContext | None = None

    # ---- Graph routing ----
    next_node: Literal[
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
    ] = "guard_in"

    # ---- Classification result ----
    classification: str | None = None
    classification_confidence: float = 0.0
    classification_reason: str = ""

    # ---- Retrieved chunks (doc_qa path) ----
    retrieved_chunks: list[ChunkHit] = Field(default_factory=list)
    retrieval_score: float = 0.0

    # ---- SQL results (sql path) ----
    sql_query: str | None = None
    sql_result: SqlResult | None = None

    # ---- Tool results (ticket_* / run_diagnostic paths) ----
    tool_name: str | None = None
    tool_result: dict[str, Any] | None = None
    tool_error: str | None = None

    # ---- Approval (write tools only) ----
    idempotency_key: str | None = None
    approval_required: bool = False
    approval_granted: bool = False
    approval_decision: str | None = None  # "approved" | "rejected" | None

    # ---- Generated answer ----
    answer: str | None = None
    citations: list[dict[str, Any]] = Field(default_factory=list)

    # ---- Budgets ----
    steps_remaining: int = 10
    time_remaining_ms: int = 30000
    tokens_remaining: int = 4000
    budget_exceeded: bool = False
    budget_type: str | None = None  # "steps" | "time" | "tokens"

    # ---- Output ----
    final_response: str | None = None
    trace_id: str | None = None
    error: str | None = None

    # ---- Guardrail results ----
    guard_in_result: RailResult | None = None
    guard_out_result: RailResult | None = None

    class Config:
        arbitrary_types_allowed = True


def initial_state(
    *,
    user_id: str,
    tenant_id: str,
    message: str,
    session_id: str | None = None,
    access_context: AccessContext | None = None,
    trace_id: str | None = None,
) -> OrchestratorState:
    """Create an initial :class:`OrchestratorState` for a new request."""
    return OrchestratorState(
        user_id=user_id,
        tenant_id=tenant_id,
        message=message,
        session_id=session_id,
        access_context=access_context,
        trace_id=trace_id,
        next_node="guard_in",
    )
