"""Tests for eval/report.py - Markdown/CSV/SVG report generation."""

from __future__ import annotations

from atlasrag.eval.report import generate_csv_report, generate_markdown_report, render_recall_chart
from atlasrag.eval.runners import EvalItemResult, EvalRun


def _make_run() -> EvalRun:
    run = EvalRun(
        run_id="run_123",
        golden_path="data/golden/golden_v1.jsonl",
        tenant_id="acme",
        num_items=2,
        config={"ks": [1, 3, 5], "top_k": 10},
    )
    run.items = [
        EvalItemResult(
            item_id="q_001",
            query="remote work policy",
            tenant_id="acme",
            retrieved_doc_ids=["doc_a", "doc_b"],
            relevant_doc_ids=["doc_a", "doc_b"],
            recall_at_k={1: 1.0, 3: 1.0, 5: 1.0},
            precision_at_k={1: 1.0, 3: 0.67, 5: 0.4},
            hit_rate_at_k={1: 1.0, 3: 1.0, 5: 1.0},
            ndcg_at_k={1: 1.0, 3: 1.0, 5: 1.0},
            mrr=1.0,
            answer="Employees can work remotely [1].",
            citation_valid=True,
            is_refusal=False,
        ),
        EvalItemResult(
            item_id="q_002",
            query="pto days",
            tenant_id="acme",
            retrieved_doc_ids=["doc_c"],
            relevant_doc_ids=["doc_c", "doc_d"],
            recall_at_k={1: 0.5, 3: 0.5, 5: 0.5},
            precision_at_k={1: 1.0, 3: 0.33, 5: 0.2},
            hit_rate_at_k={1: 1.0, 3: 1.0, 5: 1.0},
            ndcg_at_k={1: 1.0, 3: 1.0, 5: 1.0},
            mrr=1.0,
            answer="15 days [2].",
            citation_valid=True,
            is_refusal=False,
        ),
    ]
    return run


class TestRenderRecallChart:
    def test_returns_svg(self):
        run = _make_run()
        svg = render_recall_chart(run)
        assert svg.startswith("<svg")
        assert svg.endswith("</svg>")
        assert "Mean Recall@k" in svg
        # bars present for each k
        assert '@1' in svg
        assert '@3' in svg
        assert '@5' in svg

    def test_empty_run(self):
        run = EvalRun(run_id="x", golden_path="g.jsonl", tenant_id="acme", num_items=0)
        svg = render_recall_chart(run)
        assert svg.startswith("<svg")
        assert svg.endswith("</svg>")


class TestGenerateMarkdownReport:
    def test_contains_run_metadata(self):
        run = _make_run()
        md = generate_markdown_report(run)
        assert "Eval Report" in md
        assert "run_123" in md
        assert "acme" in md
        assert "2" in md  # num items

    def test_contains_summary_metrics(self):
        run = _make_run()
        md = generate_markdown_report(run)
        assert "Mean MRR" in md
        assert "Mean recall@1" in md
        assert "Mean recall@3" in md
        assert "Pass rate" in md
        assert "Citation validity" in md

    def test_contains_per_item_table(self):
        run = _make_run()
        md = generate_markdown_report(run)
        assert "q_001" in md
        assert "q_002" in md
        assert "remote work policy" in md
        assert "15 days" not in md  # query, not answer

    def test_chart_embedded(self):
        run = _make_run()
        md = generate_markdown_report(run)
        assert "<svg" in md
        assert "</svg>" in md


class TestGenerateCSVReport:
    def test_headers_and_rows(self):
        run = _make_run()
        csv_text = generate_csv_report(run)
        lines = csv_text.strip().splitlines()
        assert len(lines) == 3  # header + 2 items
        header = lines[0]
        assert "item_id" in header
        assert "mrr" in header
        assert "recall_at_1" in header
        assert "q_001" in lines[1]
        assert "q_002" in lines[2]
