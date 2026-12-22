# Eval Metrics Module — Study Notes

**Module:** `src/atlasrag/eval/metrics.py` (H — handwritten)
**Status:** Implemented, tested, green
**Mode:** IMPLEMENT_ALL

---

## Purpose

Provides retrieval evaluation metrics for the AtlasRAG evaluation platform. All metrics use binary relevance (a document is either relevant or not) and support both single-query and multi-query (mean) computation.

---

## Metrics

### Recall@k

```
recall@k = |relevant ∩ top_k(retrieved)| / |relevant|
```

Fraction of relevant items retrieved within the top-k positions.

**Edge cases:** Returns 0.0 if `k <= 0`, `relevant` is empty, or `retrieved` is empty.

### Precision@k

```
precision@k = |relevant ∩ top_k(retrieved)| / k
```

Fraction of top-k retrieved items that are relevant.

**Edge cases:** Returns 0.0 if `k <= 0` or `retrieved` is empty.

### Hit Rate@k

```
hit_rate@k = 1.0 if |relevant ∩ top_k(retrieved)| > 0 else 0.0
```

Binary indicator: 1.0 if at least one relevant item appears in top-k.

### Reciprocal Rank

```
RR = 1 / rank(first_relevant_item)
```

Reciprocal of the rank of the first relevant item. Returns 0.0 if no relevant item is retrieved.

### nDCG@k (Normalized Discounted Cumulative Gain)

Binary relevance (rel = 1 if relevant, 0 otherwise):

```
DCG@k = Σ_{i=1}^{k} (2^rel_i - 1) / log2(i + 1)
      = Σ_{i=1}^{k, item_i relevant} 1 / log2(i + 1)

IDCG@k = Σ_{i=1}^{min(|relevant|, k)} 1 / log2(i + 1)

nDCG@k = DCG@k / IDCG@k
```

Returns 0.0 if IDCG is 0 (no relevant items).

---

## Multi-Query Aggregation

Each metric has a `mean_*` variant that averages across multiple queries:

| Function | Signature |
|---|---|
| `mean_recall_at_k` | `(retrieved_list, relevant_list, k)` |
| `mean_precision_at_k` | `(retrieved_list, relevant_list, k)` |
| `mean_hit_rate` | `(retrieved_list, relevant_list, k)` |
| `mean_mrr` | `(retrieved_list, relevant_list)` |
| `mean_ndcg_at_k` | `(retrieved_list, relevant_list, k)` |

Each `retrieved_list[i]` corresponds to `relevant_list[i]`. Mismatched lengths raise `ValueError`. Empty lists return 0.0.

---

## Test Coverage (`tests/unit/test_eval_metrics.py`)

29 tests, all passing. Hand-computed expected values.

| Test Class | Tests | What it verifies |
|---|---|---|
| `TestRecallAtK` | 6 | Partial match, all relevant, no relevant, k > retrieved, empty cases |
| `TestPrecisionAtK` | 4 | Partial match, all relevant, no relevant, k=0 |
| `TestHitRate` | 3 | Hit in top-k, no hit, hit at rank 1 |
| `TestReciprocalRank` | 5 | Rank 1, rank 2, rank 3, not found, empty |
| `TestNDCGAtK` | 4 | All relevant top-k, no relevant, mixed positions, k truncation |
| `TestMeanMetrics` | 7 | Mean recall, precision, MRR, nDCG, hit rate, empty lists, mismatched lengths |

---

## Design Notes

- **Binary relevance:** Items are either relevant or not; no graded relevance levels.
- **1-indexed ranks:** Position 1 = first item, consistent with search rank conventions.
- **k truncation:** `list[:k]` safely handles k exceeding list length.
- **Division by zero:** All metrics guard against empty denominators (return 0.0).
- **Type hints:** Uses `collections.abc.Iterable` for flexible input types (lists, tuples, generators).

---

## Integration Points

- **`eval/runners.py`** — Runs golden queries through the pipeline and computes metrics.
- **`eval/report.py`** — Formats metric results into Markdown/CSV/JSON reports.
- **`eval/gates.py`** — Compares metrics against thresholds in `config/eval_gates.yaml`.
- **`data/golden/golden_v1.jsonl`** — Golden query set with expected relevant chunk IDs.

---

## Related Files

- `src/atlasrag/eval/__init__.py` — Package exports
- `tests/unit/test_eval_metrics.py` — 29 unit tests (hand-computed)
- `docs/learn/eval/metrics.md` (this file)
