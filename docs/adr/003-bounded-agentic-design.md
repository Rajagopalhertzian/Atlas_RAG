# ADR 003: Bounded Agentic Design with LangGraph Router

## Status
Accepted

## Context
The system needs a query router that can handle deterministic knowledge-base QA as well as agentic paths (SQL queries, ticket operations, diagnostics). Unbounded agentic loops risk runaway cost, latency, and safety issues. Every LLM call is logged to the cost ledger and traced.

## Decision
Use a **deterministic core path for QA**, wrapped by a **bounded LangGraph router**:

- **Router state**: Typed LangGraph state with step, time, and token budgets.
- **Nodes**: `guard_in` → `classify` → {`doc_qa` | `sql` | `ticket_read` | `ticket_write` | `clarify` | `out_of_scope`} → `generate` → `guard_out` → `respond`.
- **Budgets**: `orchestrator/budgets.py` enforces step count, wall-clock time, and token limits; exhaustion routes to `clarify` or `out_of_scope`.
- **Write actions**: Require human approval (interrupt + approve/reject) and idempotency keys.
- **Deterministic core**: The `doc_qa` path uses hybrid retrieval (dense + keyword + RRF + cross-encoder rerank) with ACL filtering at every stage, then grounded generation with citations.
- **SQL path**: Read-only validated SQL via `sql/validator.py` (H) and `sql/executor.py` with RLS enforcement.
- **Tool rails**: Per-role allow-list; schema validation; approval required for write tools.

## Alternatives Considered
- **Pure ReAct agent**: Rejected — unbounded loops, no budget enforcement, difficult to make deterministic.
- **Custom state machine (no LangGraph)**: Rejected — LangGraph provides checkpointing, interrupts, and a mature ecosystem while still allowing bounded design.

## Consequences
- **Positive**: Predictable cost and latency; human-in-the-loop for writes; deterministic QA path with full auditability.
- **Negative**: More complex than a single-chain RAG; LangGraph version pinning required.

## Related
- ADR 001: Ports and Adapters
- `orchestrator/budgets.py` (H)
- `orchestrator/graph.py`
