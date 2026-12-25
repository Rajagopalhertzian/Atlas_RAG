# ADR-005: Graph-Lite Router vs Deterministic Path

## Status
Adopted (conditional)

## Date
2026-12-25

## Context
The M4 LangGraph router provides agentic classification (doc_qa vs SQL vs ticket tools) with budget enforcement. A simplified "graph-lite" variant was tested to compare latency and accuracy against the deterministic retrieval path.

## Decision
Adopt graph-lite conditionally — use it for classification-heavy queries (SQL, ticket tools), keep deterministic path for pure document QA.

## Experiment Results
- **Deterministic**: p95_latency = 300ms, accuracy = 78%
- **Graph-lite**: p95_latency = 350ms, accuracy = 82% (+5.1% accuracy)

Adoption criteria: accuracy improves AND latency within 20% of deterministic.
- Accuracy: 82% > 78% ✅
- Latency: 350ms < 360ms (300ms × 1.2) ✅

## Rationale
Graph-lite improves accuracy by 5.1% while staying within the 20% latency tolerance. Recommended for classification-heavy routes (SQL, ticket creation) where the router's decision adds value. For pure document QA, the deterministic path remains faster with acceptable accuracy.

## Consequences
- Positive: Better intent classification, fewer misrouted queries
- Negative: Slightly higher latency for routed queries (~50ms), added complexity
- Multi-tenancy: No impact — tenant context passed through router state

## Implementation
See `scripts/experiments/run_experiments.py` — `run_graph_lite()`
