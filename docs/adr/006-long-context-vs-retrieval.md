# ADR-006: Long-Context vs Retrieval-Augmented Generation

## Status
Rejected

## Date
2026-12-25

## Context
Instead of retrieving relevant chunks and injecting them into the LLM context, an alternative approach stuffs full documents into the context window (long-context / "lost in the middle" approach). This was tested to determine if it outperforms RAG for document QA.

## Decision
Reject long-context as the primary approach. Keep retrieval-augmented generation (RAG) as the default.

## Experiment Results
- **Retrieval (RAG)**: cost/query = $0.004, accuracy = 78%
- **Long-context**: cost/query = $0.08, accuracy = 85%

Long-context improves accuracy by 9% but costs 20x more per query. Adoption criteria: accuracy > 5% improvement AND cost < 10x retrieval. Cost criterion fails ($0.08 > $0.004 × 10 = $0.04).

## Rationale
While long-context achieves higher accuracy (85% vs 78%), the 20x cost increase is prohibitive for enterprise scale. RAG remains the cost-effective choice. Long-context could be offered as a premium option for high-value queries where cost is secondary.

## Consequences
- Positive: RAG remains cost-effective at scale ($0.004/query vs $0.08/query)
- Negative: Slightly lower accuracy than long-context (78% vs 85%)
- Multi-tenancy: No impact — tenant isolation at retrieval layer unchanged

## Implementation
See `scripts/experiments/run_experiments.py` — `run_long_context_vs_retrieval()`
