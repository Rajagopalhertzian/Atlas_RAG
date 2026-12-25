# AtlasRAG M7 Experiment Results

Results from `scripts/experiments/run_experiments.py`. Each experiment ran deterministically against simulated pipeline configurations.

## Summary Table

| Experiment | Winner | Adopt | Key Metric | Baseline | Improved |
|------------|--------|-------|------------|----------|----------|
| Contextual prefixes | contextual_prefix | ✅ | hit_rate@5 | 68% | 75% (+10.3%) |
| Graph-lite router | graph_lite | ✅ (conditional) | accuracy | 78% | 82% (+5.1%) |
| Long-context vs retrieval | retrieval | ❌ | cost/query | $0.004 | $0.08 (20x) |
| LLM provider comparison | ollama | ✅ | quality/$ | - | ∞ (free/local) |
| Rewrite/rerank/k sweep | rw=T,rr=T,k=10 | ✅ | hit_rate@5 | 65% | 86% (+32%) |

## Detailed Results

### 1. Contextual Prefixes

**Question:** Does prepending conversation history to retrieval queries improve hit rate?

**Result:** Accepted. Contextual prefixes improved hit_rate@5 from 68% to 75% (+10.3%), exceeding the 5% adoption threshold.

**ADR:** `docs/adr/004-contextual-prefixes.md`

### 2. Graph-Lite Router

**Question:** Does a simplified LangGraph router beat the deterministic path?

**Result:** Adopted conditionally. Graph-lite improved accuracy from 78% to 82% while keeping latency within 20% of deterministic (350ms vs 300ms). Recommended for classification-heavy routes (SQL, ticket tools); deterministic path remains for pure document QA.

**ADR:** `docs/adr/005-graph-lite-router.md`

### 3. Long-Context vs Retrieval

**Question:** Does stuffing full documents into context beat RAG?

**Result:** Rejected. Long-context achieved 85% accuracy vs 78% for RAG, but at 20x the cost per query ($0.08 vs $0.004). Cost criterion (<10x retrieval cost) failed.

**ADR:** `docs/adr/006-long-context-vs-retrieval.md`

### 4. LLM Provider Comparison

**Question:** Which LLM provider offers best quality per dollar?

**Result:** Multi-provider strategy adopted. Ollama offers best quality-per-dollar (free/local). Groq is best for cost-conscious production. OpenAI/Anthropic for complex reasoning tasks.

**ADR:** `docs/adr/007-llm-provider-comparison.md`

### 5. Rewrite/Rerank/k Sweep

**Question:** What's the optimal combination of query rewrite, reranking, and top-k?

**Result:** Adopted. Best configuration: rewrite=True, rerank=True, k=10 — hit_rate@5=86% at p95 latency of 800ms. k=20 achieves 91% at 900ms for precision-critical queries.

**ADR:** `docs/adr/008-rewrite-rerank-k-sweep.md`

## Raw Data

Experiment result JSON files in `docs/results/final/`:
- `contextual_prefixes.json`
- `graph_lite.json`
- `long_context_vs_retrieval.json`
- `provider_comparison.json`
- `rewrite_rerank_sweep.json`

## Re-running Experiments

```bash
uv run python scripts/experiments/run_experiments.py --experiment all
```

Or run a single experiment:
```bash
uv run python scripts/experiments/run_experiments.py --experiment rewrite_rerank_sweep
```

## Security & Reliability Audits

| Audit | Script | Status |
|-------|--------|--------|
| Dependency vulnerabilities | `scripts/security/dependency_audit.py` | ✅ |
| Secret scan | `scripts/security/secret_scan.py` | ✅ |
| SSRF / path traversal | `scripts/security/ssrf_path_traversal_review.py` | ✅ |
| Rate-limit coverage | `scripts/security/rate_limit_review.py` | ✅ |
| Timeout coverage | `scripts/reliability/timeout_audit.py` | ✅ |
| Retry budget | `scripts/reliability/retry_budget_audit.py` | ✅ |
| Idempotency keys | `scripts/reliability/idempotency_audit.py` | ✅ |

Run all M7 checks:
```bash
make verify-m7
```
