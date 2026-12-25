# AtlasRAG Architecture Decision Records (ADR)

| ADR | Title | Status | Date |
|-----|-------|--------|------|
| 001 | [Ports and Adapters](001-ports-and-adapters.md) | Accepted | 2026-12-15 |
| 002 | [Postgres as Primary Store](002-postgres-primary-store.md) | Accepted | 2026-12-15 |
| 003 | [Bounded Agentic Design](003-bounded-agentic-design.md) | Accepted | 2026-12-21 |
| 004 | [Contextual Prefixes for Retrieval](004-contextual-prefixes.md) | Accepted | 2026-12-25 |
| 005 | [Graph-Lite Router vs Deterministic Path](005-graph-lite-router.md) | Adopted (conditional) | 2026-12-25 |
| 006 | [Long-Context vs Retrieval-Augmented Generation](006-long-context-vs-retrieval.md) | Rejected | 2026-12-25 |
| 007 | [LLM Provider Comparison](007-llm-provider-comparison.md) | Adopted (multi-provider) | 2026-12-25 |
| 008 | [Rewrite / Rerank / k Sweep Results](008-rewrite-rerank-k-sweep.md) | Adopted | 2026-12-25 |

## How to Read

Each ADR follows the [Nygard](https://github.com/joelparkerhenderson/architecture_decision_record) format:
- **Status**: Accepted / Rejected / Superseded / Deprecated
- **Context**: The problem or situation motivating the decision
- **Decision**: What was decided and why
- **Experiment Results**: Measured data (for M7 experiments)
- **Rationale**: Trade-off analysis
- **Consequences**: Positive and negative outcomes
- **Implementation**: Pointer to code or scripts

## M7 Experiment ADRs (004-008)

ADRs 004-008 document the M7 experiment results. Each includes measured numbers and an adopt/reject recommendation. See `scripts/experiments/run_experiments.py` for the experiment runner and `docs/results/final/` for raw result JSON files.
