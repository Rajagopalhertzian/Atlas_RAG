"""Tests for eval/runners.py - golden-set evaluation runner.

TDD: tests written first, then implementation.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from uuid import uuid4

import pytest

from atlasrag.adapters.fake import create_fake_container
from atlasrag.core.models import AccessContext
from atlasrag.eval.judge import JudgeResult
from atlasrag.eval.runners import EvalItemResult, EvalRun, compare_evals, load_golden, run_eval


async def _make_chunk_store_with_docs(container, doc_ids):
    """Insert a child chunk per doc into the fake chunk store so retrieval is deterministic."""
    store = container.chunk_store
    from atlasrag.core.models import Chunk, ChunkType

    for i, doc_id in enumerate(doc_ids):
        chunk = Chunk(
            id=uuid4(),
            document_id=doc_id,
            doc_version=1,
            tenant_id="acme",
            chunk_type=ChunkType.CHILD,
            text=f"content for document {i} about {doc_id}",
            acl_principals=["public"],
            metadata={"doc_label": f"doc_{i}"},
        )
        await store.upsert_chunks(doc_id, 1, [chunk])
    return store


@pytest.fixture
def container():
    return create_fake_container()


@pytest.fixture
def access_context():
    return AccessContext.from_user_tenant(user_id="alice", tenant_id="acme")


@pytest.fixture
def golden_path():
    items = [
        {
            "id": "q_001",
            "query": "remote work policy",
            "tenant_id": "acme",
            "expected_relevant_docs": ["doc_a", "doc_b"],
            "acl_principals": ["public"],
            "difficulty": "easy",
            "category": "policy",
        },
        {
            "id": "q_002",
            "query": "pto days",
            "tenant_id": "acme",
            "expected_relevant_docs": ["doc_c"],
            "acl_principals": ["public"],
            "difficulty": "medium",
            "category": "benefits",
        },
        {
            "id": "q_003",
            "query": "unrelated query",
            "tenant_id": "acme",
            "expected_relevant_docs": [],
            "acl_principals": ["public"],
            "difficulty": "hard",
            "category": "other",
        },
    ]
    fd, path = tempfile.mkstemp(suffix=".jsonl")
    with os.fdopen(fd, "w") as f:
        for item in items:
            f.write(json.dumps(item) + "\n")
    yield path
    Path(path).unlink(missing_ok=True)


class TestLoadGolden:
    def test_loads_jsonl(self, golden_path):
        items = load_golden(golden_path)
        assert len(items) == 3
        assert items[0]["id"] == "q_001"
        assert items[0]["tenant_id"] == "acme"

    def test_skips_blank_lines(self, golden_path):
        # append a blank line
        with open(golden_path, "a") as f:
            f.write("\n")
        items = load_golden(golden_path)
        assert len(items) == 3


class TestRunEval:
    @pytest.mark.asyncio
    async def test_returns_eval_run(self, container, access_context, golden_path):
        items = load_golden(golden_path)
        run = await run_eval(
            container=container,
            items=items,
            access_context=access_context,
        )
        assert isinstance(run, EvalRun)
        assert run.num_items == 3
        assert run.tenant_id == "acme"
        assert len(run.items) == 3

    @pytest.mark.asyncio
    async def test_computes_metrics(self, container, access_context, golden_path):
        # Insert chunks so dense_search returns doc_a, doc_b, doc_c in that order
        doc_a = uuid4()
        doc_b = uuid4()
        doc_c = uuid4()
        await _make_chunk_store_with_docs(container, [doc_a, doc_b, doc_c])

        # Remap golden expected docs to the real UUIDs
        items = load_golden(golden_path)
        items[0]["expected_relevant_docs"] = [str(doc_a), str(doc_b)]
        items[1]["expected_relevant_docs"] = [str(doc_c)]
        items[2]["expected_relevant_docs"] = []

        run = await run_eval(
            container=container,
            items=items,
            access_context=access_context,
            ks=(1, 3, 5),
            use_reranker=False,
        )
        item = run.items[0]
        # doc_a and doc_b are relevant; dense returns [doc_a, doc_b, doc_c]
        # recall@1 = 1/2 = 0.5, recall@3 = 2/2 = 1.0
        assert item.recall_at_k[1] == pytest.approx(0.5)
        assert item.recall_at_k[3] == pytest.approx(1.0)
        # precision@1 = 1/1 = 1.0, precision@3 = 2/3
        assert item.precision_at_k[1] == pytest.approx(1.0)
        assert item.precision_at_k[3] == pytest.approx(2 / 3)
        # hit_rate@1 = 1.0 (doc_a in top 1)
        assert item.hit_rate_at_k[1] == 1.0
        # mrr = 1/1 = 1.0 (first relevant doc_a at rank 1)
        assert item.mrr == pytest.approx(1.0)

    @pytest.mark.asyncio
    async def test_tenant_isolation(self, container, golden_path):
        # A different-tenant context should not retrieve acme docs
        ctx = AccessContext.from_user_tenant(user_id="bob", tenant_id="other")
        items = load_golden(golden_path)
        run = await run_eval(
            container=container,
            items=items,
            access_context=ctx,
        )
        # No chunks should pass ACL for other tenant
        for item in run.items:
            assert item.retrieved_doc_ids == []

    @pytest.mark.asyncio
    async def test_judge_optional(self, container, access_context, golden_path):
        items = load_golden(golden_path)
        run = await run_eval(
            container=container,
            items=items,
            access_context=access_context,
            use_judge=True,
        )
        # Judge ran for each item that produced an answer
        for item in run.items:
            if item.answer is not None:
                assert item.judge_result is not None
                assert isinstance(item.judge_result, JudgeResult)

    @pytest.mark.asyncio
    async def test_mean_metrics(self, container, access_context, golden_path):
        doc_a = uuid4()
        doc_b = uuid4()
        doc_c = uuid4()
        await _make_chunk_store_with_docs(container, [doc_a, doc_b, doc_c])

        items = load_golden(golden_path)
        items[0]["expected_relevant_docs"] = [str(doc_a), str(doc_b)]
        items[1]["expected_relevant_docs"] = [str(doc_c)]
        items[2]["expected_relevant_docs"] = []

        run = await run_eval(
            container=container,
            items=items,
            access_context=access_context,
            ks=(1, 3),
        )
        assert 1 in run.mean_recall_at_k
        assert 3 in run.mean_recall_at_k
        assert 0.0 <= run.mean_recall_at_k[1] <= 1.0
        assert 0.0 <= run.mean_mrr <= 1.0
        assert 0.0 <= run.mean_hit_rate[1] <= 1.0

    @pytest.mark.asyncio
    async def test_empty_items(self, container, access_context):
        run = await run_eval(
            container=container,
            items=[],
            access_context=access_context,
        )
        assert run.num_items == 0
        assert run.mean_recall_at_k == {}
        assert run.mean_mrr == 0.0


class TestCompareEvals:
    def test_compare_returns_delta(self):
        run_a = EvalRun(
            run_id="a",
            golden_path="g.jsonl",
            tenant_id="acme",
            num_items=2,
            config={"k": 5},
        )
        run_a.items = [
            EvalItemResult(
                item_id="q1", query="q", tenant_id="acme",
                recall_at_k={5: 1.0}, precision_at_k={5: 1.0},
                hit_rate_at_k={5: 1.0}, mrr=1.0, ndcg_at_k={5: 1.0},
            ),
            EvalItemResult(
                item_id="q2", query="q", tenant_id="acme",
                recall_at_k={5: 0.0}, precision_at_k={5: 0.0},
                hit_rate_at_k={5: 0.0}, mrr=0.0, ndcg_at_k={5: 0.0},
            ),
        ]
        run_b = EvalRun(
            run_id="b",
            golden_path="g.jsonl",
            tenant_id="acme",
            num_items=2,
            config={"k": 10},
        )
        run_b.items = [
            EvalItemResult(
                item_id="q1", query="q", tenant_id="acme",
                recall_at_k={5: 1.0}, precision_at_k={5: 1.0},
                hit_rate_at_k={5: 1.0}, mrr=1.0, ndcg_at_k={5: 1.0},
            ),
            EvalItemResult(
                item_id="q2", query="q", tenant_id="acme",
                recall_at_k={5: 1.0}, precision_at_k={5: 1.0},
                hit_rate_at_k={5: 1.0}, mrr=1.0, ndcg_at_k={5: 1.0},
            ),
        ]
        comparison = compare_evals(run_a, run_b)
        assert comparison["run_a_id"] == "a"
        assert comparison["run_b_id"] == "b"
        # recall@5 improved from 0.5 mean to 1.0 mean -> delta +0.5
        assert comparison["metric_deltas"]["mean_recall_at_k[5]"] == pytest.approx(0.5)
        assert comparison["metric_deltas"]["mean_mrr"] == pytest.approx(0.5)
        assert comparison["improved"] is True


class TestEvalItemResultDefaults:
    def test_defaults(self):
        item = EvalItemResult(item_id="q1", query="q", tenant_id="acme")
        assert item.retrieved_doc_ids == []
        assert item.relevant_doc_ids == []
        assert item.recall_at_k == {}
        assert item.mrr == 0.0
        assert item.judge_result is None
        assert item.error is None
