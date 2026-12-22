"""Retrieval evaluation metrics.

Implements recall@k, precision@k, hit rate, reciprocal rank, nDCG@k,
and multi-query aggregation functions. All metrics use binary relevance
(a document is either relevant or not).
"""

from __future__ import annotations

import math
from collections.abc import Iterable


def recall_at_k(retrieved: Iterable[str], relevant: set[str], k: int) -> float:
    """Recall@k for a single query.

    Fraction of relevant items that appear in the top-k retrieved results.

    Args:
        retrieved: Ranked list of retrieved chunk IDs.
        relevant: Set of relevant chunk IDs.
        k: Cutoff rank.

    Returns:
        Recall@k in [0, 1]. Returns 0.0 if relevant is empty.
    """
    if k <= 0 or not relevant:
        return 0.0
    top_k = list(retrieved)[:k]
    if not top_k:
        return 0.0
    relevant_retrieved = len(set(top_k) & relevant)
    return relevant_retrieved / len(relevant)


def precision_at_k(retrieved: Iterable[str], relevant: set[str], k: int) -> float:
    """Precision@k for a single query.

    Fraction of top-k retrieved items that are relevant.

    Args:
        retrieved: Ranked list of retrieved chunk IDs.
        relevant: Set of relevant chunk IDs.
        k: Cutoff rank.

    Returns:
        Precision@k in [0, 1]. Returns 0.0 if k <= 0.
    """
    if k <= 0:
        return 0.0
    top_k = list(retrieved)[:k]
    if not top_k:
        return 0.0
    relevant_retrieved = len(set(top_k) & relevant)
    return relevant_retrieved / len(top_k)


def hit_rate(retrieved: Iterable[str], relevant: set[str], k: int) -> float:
    """Hit rate@k for a single query.

    Returns 1.0 if at least one relevant item appears in top-k, else 0.0.

    Args:
        retrieved: Ranked list of retrieved chunk IDs.
        relevant: Set of relevant chunk IDs.
        k: Cutoff rank.

    Returns:
        1.0 or 0.0.
    """
    if k <= 0 or not relevant:
        return 0.0
    top_k = set(list(retrieved)[:k])
    return 1.0 if top_k & relevant else 0.0


def reciprocal_rank(retrieved: Iterable[str], relevant: set[str]) -> float:
    """Reciprocal rank for a single query.

    1 / rank of the first relevant item, or 0.0 if none found.

    Args:
        retrieved: Ranked list of retrieved chunk IDs.
        relevant: Set of relevant chunk IDs.

    Returns:
        Reciprocal rank in (0, 1], or 0.0.
    """
    for rank, item in enumerate(list(retrieved), start=1):
        if item in relevant:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(retrieved: Iterable[str], relevant: set[str], k: int) -> float:
    """Normalized Discounted Cumulative Gain at k (binary relevance).

    Args:
        retrieved: Ranked list of retrieved chunk IDs.
        relevant: Set of relevant chunk IDs.
        k: Cutoff rank.

    Returns:
        nDCG@k in [0, 1]. Returns 0.0 if no relevant items exist.
    """
    if k <= 0 or not relevant:
        return 0.0

    top_k = list(retrieved)[:k]

    # DCG: sum of 1/log2(i+1) for relevant items at position i (1-indexed)
    dcg = 0.0
    for i, item in enumerate(top_k, start=1):
        if item in relevant:
            dcg += 1.0 / math.log2(i + 1)

    # IDCG: ideal DCG with all relevant items at top positions
    num_relevant = min(len(relevant), k)
    idcg = 0.0
    for i in range(1, num_relevant + 1):
        idcg += 1.0 / math.log2(i + 1)

    if idcg == 0.0:
        return 0.0
    return dcg / idcg


def mean_recall_at_k(
    retrieved_list: list[Iterable[str]], relevant_list: list[set[str]], k: int
) -> float:
    """Mean recall@k across multiple queries."""
    if not retrieved_list or not relevant_list:
        return 0.0
    if len(retrieved_list) != len(relevant_list):
        raise ValueError(
            f"retrieved_list ({len(retrieved_list)}) and "
            f"relevant_list ({len(relevant_list)}) must have same length"
        )
    scores = [
        recall_at_k(ret, rel, k) for ret, rel in zip(retrieved_list, relevant_list)
    ]
    return sum(scores) / len(scores)


def mean_precision_at_k(
    retrieved_list: list[Iterable[str]], relevant_list: list[set[str]], k: int
) -> float:
    """Mean precision@k across multiple queries."""
    if not retrieved_list or not relevant_list:
        return 0.0
    if len(retrieved_list) != len(relevant_list):
        raise ValueError(
            f"retrieved_list ({len(retrieved_list)}) and "
            f"relevant_list ({len(relevant_list)}) must have same length"
        )
    scores = [
        precision_at_k(ret, rel, k) for ret, rel in zip(retrieved_list, relevant_list)
    ]
    return sum(scores) / len(scores)


def mean_hit_rate(
    retrieved_list: list[Iterable[str]], relevant_list: list[set[str]], k: int
) -> float:
    """Mean hit rate@k across multiple queries."""
    if not retrieved_list or not relevant_list:
        return 0.0
    if len(retrieved_list) != len(relevant_list):
        raise ValueError(
            f"retrieved_list ({len(retrieved_list)}) and "
            f"relevant_list ({len(relevant_list)}) must have same length"
        )
    scores = [
        hit_rate(ret, rel, k) for ret, rel in zip(retrieved_list, relevant_list)
    ]
    return sum(scores) / len(scores)


def mean_mrr(
    retrieved_list: list[Iterable[str]], relevant_list: list[set[str]]
) -> float:
    """Mean Reciprocal Rank across multiple queries."""
    if not retrieved_list or not relevant_list:
        return 0.0
    if len(retrieved_list) != len(relevant_list):
        raise ValueError(
            f"retrieved_list ({len(retrieved_list)}) and "
            f"relevant_list ({len(relevant_list)}) must have same length"
        )
    scores = [
        reciprocal_rank(ret, rel) for ret, rel in zip(retrieved_list, relevant_list)
    ]
    return sum(scores) / len(scores)


def mean_ndcg_at_k(
    retrieved_list: list[Iterable[str]], relevant_list: list[set[str]], k: int
) -> float:
    """Mean nDCG@k across multiple queries."""
    if not retrieved_list or not relevant_list:
        return 0.0
    if len(retrieved_list) != len(relevant_list):
        raise ValueError(
            f"retrieved_list ({len(retrieved_list)}) and "
            f"relevant_list ({len(relevant_list)}) must have same length"
        )
    scores = [
        ndcg_at_k(ret, rel, k) for ret, rel in zip(retrieved_list, relevant_list)
    ]
    return sum(scores) / len(scores)
