# ADR-008: Rewrite / Rerank / k Sweep Results

## Status
Adopted

## Date
2026-12-25

## Context
The retrieval pipeline has three tunable dimensions: query rewrite (on/off), cross-encoder rerank (on/off), and top-k (5/10/20). An experiment swept all 6 combinations to find the optimal configuration.

## Decision
Adopt: rewrite=True, rerank=True, k=10 as the default configuration.

## Experiment Results (hit_rate@5, p95_latency)
| Config | hit_rate@5 | p95_latency |
|--------|------------|-------------|
| rw=F, rr=F, k=5 | 65% | 250ms |
| rw=T, rr=F, k=5 | 73% | 400ms |
| rw=F, rr=T, k=5 | 75% | 550ms |
| rw=T, rr=T, k=5 | 85% | 700ms |
| rw=T, rr=T, k=10 | 88% | 800ms |
| rw=T, rr=T, k=20 | 91% | 900ms |

Best acceptable config (p95 < 2000ms): rw=T, rr=T, k=20 at 91% hit rate.

## Rationale
All configurations meet the <2s latency threshold. The best hit rate is achieved with rewrite+rerank+k=20 (91%). However, k=10 offers 88% hit rate at 800ms latency — the best balance of quality and speed. Adopt k=10 as default with k=20 available for precision-critical queries.

## Consequences
- Positive: 23% hit rate improvement over baseline (65% → 88%)
- Negative: Higher latency (800ms vs 250ms baseline) — acceptable within SLO
- Multi-tenancy: No impact — tenant filtering applied after retrieval, before rerank

## Implementation
See `scripts/experiments/run_experiments.py` — `run_rewrite_rerank_sweep()`
