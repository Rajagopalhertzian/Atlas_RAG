"""Tests for eval/gates.py - evaluation thresholds / CI gate.

TDD: tests written first, then implementation.
"""

from __future__ import annotations

from atlasrag.eval.gates import GateResult, check_gates, load_gates
from atlasrag.eval.judge import JudgeResult
from atlasrag.eval.runners import EvalItemResult, EvalRun


def _make_good_run() -> EvalRun:
    """A run that meets every threshold in _gates()."""
    run = EvalRun(
        run_id="run_1",
        golden_path="data/golden/golden_v1.jsonl",
        tenant_id="acme",
        num_items=2,
    )
    # mean recall@1 = 0.75, @3 = 1.0, @5 = 1.0
    # mean precision@1 = 1.0, @3 = 0.835, @5 = 0.7
    # mean mrr = 0.75
    run.items = [
        EvalItemResult(
            item_id="q_001",
            query="remote work policy",
            tenant_id="acme",
            retrieved_doc_ids=["doc_a", "doc_b"],
            relevant_doc_ids=["doc_a", "doc_b"],
            recall_at_k={1: 1.0, 3: 1.0, 5: 1.0},
            precision_at_k={1: 1.0, 3: 1.0, 5: 1.0},
            hit_rate_at_k={1: 1.0, 3: 1.0, 5: 1.0},
            ndcg_at_k={1: 1.0, 3: 1.0, 5: 1.0},
            mrr=1.0,
            citation_valid=True,
            is_refusal=False,
            judge_result=JudgeResult(score=0.85, reasoning="ok", passed=True),
        ),
        EvalItemResult(
            item_id="q_002",
            query="pto days",
            tenant_id="acme",
            retrieved_doc_ids=["doc_c"],
            relevant_doc_ids=["doc_c", "doc_d"],
            recall_at_k={1: 0.5, 3: 1.0, 5: 1.0},
            precision_at_k={1: 1.0, 3: 0.67, 5: 0.4},
            hit_rate_at_k={1: 1.0, 3: 1.0, 5: 1.0},
            ndcg_at_k={1: 1.0, 3: 1.0, 5: 1.0},
            mrr=0.5,
            citation_valid=True,
            is_refusal=False,
            judge_result=JudgeResult(score=0.8, reasoning="ok", passed=True),
        ),
    ]
    return run


def _gates() -> dict:
    return {
        "thresholds": {
            "mean_recall_at_k": {1: 0.4, 3: 0.6, 5: 0.75},
            "mean_precision_at_k": {1: 0.5, 3: 0.4, 5: 0.35},
            "mean_hit_rate_at_k": {1: 0.6, 3: 0.8, 5: 0.85},
            "mean_ndcg_at_k": {1: 0.6, 3: 0.75, 5: 0.8},
            "mean_mrr": 0.55,
            "pass_rate": 0.7,
            "citation_validity_rate": 0.85,
            "max_refusal_rate": 0.3,
            "max_error_rate": 0.05,
        }
    }


class TestLoadGates:
    def test_loads_yaml(self, tmp_path):
        p = tmp_path / "eval_gates.yaml"
        p.write_text("thresholds:\n  mean_mrr: 0.5\n", encoding="utf-8")
        data = load_gates(p)
        assert data["thresholds"]["mean_mrr"] == 0.5


class TestCheckGates:
    def test_passes_when_all_met(self):
        run = _make_good_run()
        result = check_gates(run, _gates()["thresholds"])
        assert isinstance(result, GateResult)
        assert result.passed is True
        assert len(result.failures) == 0

    def test_fails_when_metric_below_threshold(self):
        run = _make_good_run()
        # mean recall@5 = 1.0; threshold 1.01 always fails (recall max is 1.0)
        thresholds = {"mean_recall_at_k": {5: 1.01}}
        result = check_gates(run, thresholds)
        assert result.passed is False
        assert any(f.metric == "mean_recall_at_k[5]" for f in result.failures)

    def test_handles_max_operator(self):
        run = _make_good_run()
        run.items[0].is_refusal = True
        run.items[1].is_refusal = True
        # refusal_rate = 1.0 > max 0.3 -> fail
        thresholds = {"max_refusal_rate": 0.3}
        result = check_gates(run, thresholds)
        assert result.passed is False
        assert any(f.metric == "max_refusal_rate" for f in result.failures)

    def test_error_rate_max(self):
        run = _make_good_run()
        run.items[0].error = "boom"
        # error_rate = 0.5 > max 0.05 -> fail
        thresholds = {"max_error_rate": 0.05}
        result = check_gates(run, thresholds)
        assert result.passed is False

    def test_pass_rate(self):
        # no judge results -> pass_rate = 0.0 < 0.7 -> fail
        run = EvalRun(
            run_id="run_nj",
            golden_path="data/golden/golden_v1.jsonl",
            tenant_id="acme",
            num_items=1,
        )
        run.items = [
            EvalItemResult(
                item_id="q_nj",
                query="no judge",
                tenant_id="acme",
                retrieved_doc_ids=["doc_a"],
                relevant_doc_ids=["doc_a"],
                recall_at_k={1: 1.0},
                precision_at_k={1: 1.0},
                hit_rate_at_k={1: 1.0},
                ndcg_at_k={1: 1.0},
                mrr=1.0,
                citation_valid=True,
                is_refusal=False,
            ),
        ]
        thresholds = {"pass_rate": 0.7}
        result = check_gates(run, thresholds)
        assert result.passed is False

    def test_empty_run(self):
        run = EvalRun(run_id="x", golden_path="g.jsonl", tenant_id="acme", num_items=0)
        thresholds = {"mean_mrr": 0.5}
        result = check_gates(run, thresholds)
        # mean_mrr of empty run is 0.0 < 0.5 -> fail
        assert result.passed is False
