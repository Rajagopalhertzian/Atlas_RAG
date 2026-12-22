# RRF Fusion Module — Study Notes

**Module:** `src/atlasrag/retrieval/fusion.py` (H — handwritten)
**Status:** Implemented, tested, green
**Mode:** IMPLEMENT_ALL

---

## Purpose

Reciprocal Rank Fusion (RRF) combines multiple ranked result lists (e.g. dense search + keyword search) into a single fused ranking without requiring score normalization across different retrieval methods.

---

## RRF Formula

```
score(d) = Σ 1/(k + rank_i(d))
```

Where:
- `d` is a document/chunk
- `rank_i(d)` is the rank (1-based) of `d` in result list `i`
- `k` is a constant (default 60) controlling rank emphasis — higher `k` means rank matters less

A chunk appearing in multiple lists accumulates scores from each, so documents ranked highly by both dense and keyword search rise to the top.

---

## `rrf_fuse(result_lists, k=60, top_n=None) -> list[ChunkHit]`

### Parameters

| Parameter | Type | Default | Description |
|---|---|---|---|
| `result_lists` | `list[list[ChunkHit]]` | — | Ranked hit lists (e.g. `[dense_hits, keyword_hits]`) |
| `k` | `int` | 60 | RRF constant; higher = flatter rank distribution |
| `top_n` | `int \| None` | None | Maximum results to return |

### Returns

Fused `list[ChunkHit]` with:
- `search_type="fused"`
- Re-computed `rank` (1-based in fused order)
- `score` = sum of RRF contributions

Sorted by descending RRF score; ties broken by first appearance in input lists (stable ordering).

### Example

```python
fused = rrf_fuse([dense_hits, keyword_hits], k=60, top_n=10)
# doc A: rank 1 in dense (1/61) + rank 2 in keyword (1/62) = 0.0326
# doc B: rank 1 in keyword (1/61) = 0.0164
# doc A outranks doc B
```

### Algorithm

1. Iterate all result lists, accumulating `1/(k + rank)` per chunk ID.
2. Track `first_seen` order for stable tie-breaking.
3. Sort by `(-score, first_seen)`.
4. Re-rank from 1, set `search_type="fused"`.
5. Apply `top_n` limit if specified.

---

## Stable Ordering

When two chunks have identical RRF scores, the one first seen in the input lists (iterating lists in order, hits within each list in rank order) comes first. This makes fusion deterministic — important for reproducible evaluation and debugging.

---

## Test Coverage (`tests/unit/test_retrieval_fusion.py`)

TDD: tests written first, implementation second. All examples are hand-computed.

| Test | What it verifies |
|---|---|
| `test_single_list` | Single list: score = 1/(60+1) = 1/61 |
| `test_two_lists_no_overlap` | Two lists, no shared docs: both score 1/61 |
| `test_two_lists_with_overlap` | Same doc rank 1 in both: score = 2/61 |
| `test_different_ranks` | Doc A (rank 1+2) outranks doc B (rank 1 only) |
| `test_k_parameter` | Custom k=10: score = 1/11 |
| `test_stable_ordering_ties` | Equal scores: first-seen order preserved |
| `test_empty_lists` | Empty input returns empty output |
| `test_top_n_limit` | `top_n=3` returns exactly 3 results |
| `test_search_type_set_to_fused` | All output hits have `search_type="fused"` |
| `test_ranks_are_updated` | Fused ranks are 1, 2, ... in order |

---

## Design Notes

- **No score normalization needed:** RRF works on ranks, not raw scores, so dense cosine similarity and keyword BM25 can be combined directly.
- **Parameter `k=60`** is the standard value from the RRF paper (Cormack et al., 2009). Configurable via config (no magic numbers).
- **Chunk identity** is by `str(chunk.id)` — same chunk across lists is recognized by UUID.
- **Empty `rank` handling:** If `hit.rank` is None or <= 0, defaults to rank 1.

---

## Integration Points

- **`retrieval/assemble.py`** — Fused results flow into context assembly with citation IDs.
- **`retrieval/acl.py`** — `assert_authorized()` is called on fused hits before assembly.
- **`retrieval/rerank.py`** — Cross-encoder rerank typically runs *after* RRF fusion.

---

## Related Files

- `src/atlasrag/core/models.py` — `ChunkHit`
- `src/atlasrag/retrieval/acl.py` — ACL predicate + post-retrieval check
- `src/atlasrag/retrieval/assemble.py` — Context assembly
- `src/atlasrag/retrieval/rerank.py` — Cross-encoder rerank
- `tests/unit/test_retrieval_fusion.py` — Unit tests
