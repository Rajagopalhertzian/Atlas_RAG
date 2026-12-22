"""Tests for eval/metrics.py - retrieval evaluation metrics.

TDD: tests written first, then implementation.
All expected values are hand-computed.
"""

from __future__ import annotations

import math

from atlasrag.eval.metrics import (
    hit_rate,
    mean_hit_rate,
    mean_mrr,
    mean_ndcg_at_k,
    mean_precision_at_k,
    mean_recall_at_k,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)


class TestRecallAtK:
    """Test recall@k for a single query."""

    def test_partial_match(self):
        """Some relevant items in top-k."""
        retrieved = ["c1", "c2", "c3", "c4", "c5"]
        relevant = {"c2", "d4", "f6"}
        # top-3: c1, c2, c3 -> 1 relevant (c2)
        assert recall_at_k(retrieved, relevant, 3) == 1.0 / 3.0
        # top-5: c1..c5 -> 2 relevant (c2, d4... wait d4 is not in retrieved)
        # Actually relevant = {c2, d4, f6}, retrieved top-5 = {c1,c2,c3,c4,c5}
        # Intersection = {c2} = 1
        assert recall_at_k(retrieved, relevant, 5) == 1.0 / 3.0

    def test_all_relevant_in_top_k(self):
        """All relevant items are in top-k."""
        retrieved = ["c1", "c2", "c3"]
        relevant = {"c2", "c3"}
        assert recall_at_k(retrieved, relevant, 3) == 1.0

    def test_no_relevant(self):
        """No relevant items retrieved."""
        retrieved = ["c1", "c2", "c3"]
        relevant = {"x9", "y9"}
        assert recall_at_k(retrieved, relevant, 3) == 0.0

    def test_k_larger_than_retrieved(self):
        """k exceeds number of retrieved items."""
        retrieved = ["c1", "c2"]
        relevant = {"c2"}
        assert recall_at_k(retrieved, relevant, 10) == 1.0

    def test_empty_retrieved(self):
        """Empty retrieved list."""
        assert recall_at_k([], {"c1"}, 5) == 0.0

    def test_empty_relevant(self):
        """Empty relevant set."""
        assert recall_at_k(["c1", "c2"], set(), 5) == 0.0


class TestPrecisionAtK:
    """Test precision@k for a single query."""

    def test_partial_match(self):
        """Some retrieved items are relevant."""
        retrieved = ["c1", "c2", "c3", "c4", "c5"]
        relevant = {"c2", "c4"}
        # top-3: c1, c2, c3 -> 1 relevant out of 3
        assert precision_at_k(retrieved, relevant, 3) == 1.0 / 3.0
        # top-5: c1..c5 -> 2 relevant out of 5
        assert precision_at_k(retrieved, relevant, 5) == 2.0 / 5.0

    def test_all_relevant(self):
        """All retrieved items are relevant."""
        retrieved = ["c1", "c2"]
        relevant = {"c1", "c2", "c3"}
        assert precision_at_k(retrieved, relevant, 2) == 1.0

    def test_no_relevant(self):
        """No retrieved items are relevant."""
        retrieved = ["c1", "c2", "c3"]
        relevant = {"x9"}
        assert precision_at_k(retrieved, relevant, 3) == 0.0

    def test_k_zero(self):
        """k=0 returns 0.0."""
        assert precision_at_k(["c1"], {"c1"}, 0) == 0.0


class TestHitRate:
    """Test hit rate@k for a single query."""

    def test_hit_in_top_k(self):
        """At least one relevant item in top-k."""
        retrieved = ["c1", "c2", "c3"]
        relevant = {"c2", "x9"}
        assert hit_rate(retrieved, relevant, 3) == 1.0

    def test_no_hit(self):
        """No relevant items in top-k."""
        retrieved = ["c1", "c2", "c3"]
        relevant = {"x9", "y9"}
        assert hit_rate(retrieved, relevant, 3) == 0.0

    def test_hit_at_first(self):
        """Relevant item at rank 1."""
        retrieved = ["c1", "c2"]
        relevant = {"c1"}
        assert hit_rate(retrieved, relevant, 1) == 1.0


class TestReciprocalRank:
    """Test reciprocal rank for a single query."""

    def test_relevant_at_rank_1(self):
        """First item is relevant."""
        retrieved = ["c1", "c2", "c3"]
        relevant = {"c1"}
        assert reciprocal_rank(retrieved, relevant) == 1.0

    def test_relevant_at_rank_2(self):
        """First relevant item at rank 2."""
        retrieved = ["c1", "c2", "c3"]
        relevant = {"c2"}
        assert reciprocal_rank(retrieved, relevant) == 1.0 / 2.0

    def test_relevant_at_rank_3(self):
        """First relevant item at rank 3."""
        retrieved = ["c1", "c2", "c3"]
        relevant = {"c3"}
        assert reciprocal_rank(retrieved, relevant) == 1.0 / 3.0

    def test_not_found(self):
        """No relevant items retrieved."""
        retrieved = ["c1", "c2"]
        relevant = {"x9"}
        assert reciprocal_rank(retrieved, relevant) == 0.0

    def test_empty(self):
        """Empty retrieved list."""
        assert reciprocal_rank([], {"c1"}) == 0.0


class TestNDCGAtK:
    """Test nDCG@k for a single query (binary relevance)."""

    def test_all_relevant_top_k(self):
        """All relevant items at top positions."""
        retrieved = ["c1", "c2", "c3"]
        relevant = {"c1", "c2"}
        # DCG = 1/log2(2) + 1/log2(3) = 1 + 0.6309 = 1.6309
        # IDCG = same = 1.6309
        # nDCG = 1.0
        result = ndcg_at_k(retrieved, relevant, 3)
        assert abs(result - 1.0) < 1e-9

    def test_no_relevant(self):
        """No relevant items."""
        retrieved = ["c1", "c2", "c3"]
        relevant = {"x9"}
        assert ndcg_at_k(retrieved, relevant, 3) == 0.0

    def test_mixed_positions(self):
        """Relevant items at mixed positions."""
        retrieved = ["c1", "c2", "c3"]
        relevant = {"c2", "c3"}
        # DCG = 0/log2(2) + 1/log2(3) + 1/log2(4)
        #     = 0 + 0.6309 + 0.5 = 1.1309
        dcg = 0.0 + 1.0 / math.log2(3) + 1.0 / math.log2(4)
        # IDCG: [c2, c3, c1] -> 1/log2(2) + 1/log2(3) + 0
        idcg = 1.0 / math.log2(2) + 1.0 / math.log2(3) + 0.0
        expected = dcg / idcg
        result = ndcg_at_k(retrieved, relevant, 3)
        assert abs(result - expected) < 1e-9

    def test_k_truncation(self):
        """k cuts off relevant items."""
        retrieved = ["c1", "c2", "c3"]
        relevant = {"c2", "c3"}
        # k=2: only c2 is in top-2
        dcg = 0.0 + 1.0 / math.log2(3)
        idcg = 1.0 / math.log2(2) + 1.0 / math.log2(3)
        expected = dcg / idcg
        result = ndcg_at_k(retrieved, relevant, 2)
        assert abs(result - expected) < 1e-9


class TestMeanMetrics:
    """Test multi-query aggregation functions."""

    def test_mean_recall_at_k(self):
        """Mean recall across queries."""
        retrieved_list = [
            ["c1", "c2", "c3"],
            ["x1", "x2"],
        ]
        relevant_list = [
            {"c2", "c4"},
            {"x1"},
        ]
        # Query 1: top-3 = {c1,c2,c3}, relevant={c2} -> 1/2 = 0.5
        # Query 2: top-2 = {x1,x2}, relevant={x1} -> 1/1 = 1.0
        # Mean = (0.5 + 1.0) / 2 = 0.75
        assert mean_recall_at_k(retrieved_list, relevant_list, 3) == 0.75

    def test_mean_precision_at_k(self):
        """Mean precision across queries."""
        retrieved_list = [
            ["c1", "c2"],
            ["x1", "x2", "x3"],
        ]
        relevant_list = [
            {"c1"},
            {"x3"},
        ]
        # Query 1: top-2 = {c1,c2}, relevant={c1} -> 1/2 = 0.5
        # Query 2: top-3 = {x1,x2,x3}, relevant={x3} -> 1/3 = 0.333...
        # Mean = (0.5 + 1/3) / 2 = 0.4166...
        expected = (0.5 + 1.0 / 3.0) / 2.0
        assert abs(mean_precision_at_k(retrieved_list, relevant_list, 3) - expected) < 1e-9

    def test_mean_mrr(self):
        """Mean reciprocal rank across queries."""
        retrieved_list = [
            ["c1", "c2", "c3"],
            ["x1", "x2"],
            ["p1"],
        ]
        relevant_list = [
            {"c2"},   # RR = 1/2
            {"x2"},   # RR = 1/2
            {"q9"},   # RR = 0
        ]
        # MRR = (0.5 + 0.5 + 0) / 3 = 1/3
        assert abs(mean_mrr(retrieved_list, relevant_list) - 1.0 / 3.0) < 1e-9

    def test_mean_ndcg_at_k(self):
        """Mean nDCG across queries."""
        retrieved_list = [
            ["c1", "c2"],
            ["x1", "x2"],
        ]
        relevant_list = [
            {"c1", "c2"},   # nDCG = 1.0
            {"x2"},         # nDCG = (0 + 1/log2(3)) / (1 + 0) = 1/log2(3)
        ]
        expected = (1.0 + 1.0 / math.log2(3)) / 2.0
        result = mean_ndcg_at_k(retrieved_list, relevant_list, 2)
        assert abs(result - expected) < 1e-9

    def test_mean_hit_rate(self):
        """Mean hit rate across queries."""
        retrieved_list = [
            ["c1", "c2"],
            ["x1", "x2"],
        ]
        relevant_list = [
            {"c2"},   # hit
            {"y9"},   # no hit
        ]
        # Mean = (1.0 + 0.0) / 2 = 0.5
        assert mean_hit_rate(retrieved_list, relevant_list, 2) == 0.5

    def test_empty_lists(self):
        """Empty query lists return 0.0."""
        assert mean_recall_at_k([], [], 5) == 0.0
        assert mean_mrr([], []) == 0.0

    def test_mismatched_lengths(self):
        """Mismatched list lengths raise ValueError."""
        try:
            mean_recall_at_k([["c1"]], [{"c1"}, {"c2"}], 5)
            assert False, "Should have raised ValueError"
        except ValueError:
            pass
