"""Evaluation runners: golden-set through pipeline, eval runs, A/B comparison.

Runs each golden query through the retrieval + generation pipeline, computes
retrieval metrics against the expected relevant documents, optionally runs the
LLM judge, and aggregates into an EvalRun. Supports A/B comparison between two
runs.

All retrieval is tenant-scoped via the AccessContext; cross-tenant leakage is
impossible because the chunk store enforces tenant_id on every search.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from atlasrag.core.interfaces import (
    ChunkStore,
    Embedder,
    Reranker,
    ServiceContainer,
)
from atlasrag.core.models import AccessContext, ChunkHit
from atlasrag.eval.judge import JudgeResult, judge_answer
from atlasrag.eval.metrics import (
    hit_rate,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from atlasrag.generation.answer import generate_answer
from atlasrag.generation.citations import verify_citations
from atlasrag.retrieval.acl import assert_authorized
from atlasrag.retrieval.assemble import assemble_context
from atlasrag.retrieval.fusion import rrf_fuse
from atlasrag.retrieval.rerank import CrossEncoderReranker
from atlasrag.retrieval.rewrite import rewrite_query

DEFAULT_KS = (1, 3, 5, 10)
DEFAULT_TOP_K = 10
DEFAULT_RERANK_TOP_N = 6

REFUSAL_PHRASES = [
    "i don't have enough information",
    "i don't know",
    "not enough information",
    "cannot answer",
    "unable to answer",
]


def load_golden(path: str | Path) -> list[dict[str, Any]]:
    """Load golden query items from a JSONL file.

    Skips blank lines. Each line must be a JSON object with at least an
    ``id`` and ``query`` field.
    """
    items: list[dict[str, Any]] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            items.append(json.loads(line))
    return items


def _is_refusal(text: str) -> bool:
    lowered = text.lower()
    return any(phrase in lowered for phrase in REFUSAL_PHRASES)


def _doc_ids_from_hits(hits: list[ChunkHit]) -> list[str]:
    """Return deduped document IDs from hits, preserving first-occurrence rank order."""
    seen: set[str] = set()
    ids: list[str] = []
    for hit in hits:
        doc_id = str(hit.chunk.document_id)
        if doc_id not in seen:
            seen.add(doc_id)
            ids.append(doc_id)
    return ids


@dataclass
class EvalItemResult:
    """Result for a single golden item."""

    item_id: str
    query: str
    tenant_id: str
    retrieved_doc_ids: list[str] = field(default_factory=list)
    relevant_doc_ids: list[str] = field(default_factory=list)
    recall_at_k: dict[int, float] = field(default_factory=dict)
    precision_at_k: dict[int, float] = field(default_factory=dict)
    hit_rate_at_k: dict[int, float] = field(default_factory=dict)
    mrr: float = 0.0
    ndcg_at_k: dict[int, float] = field(default_factory=dict)
    answer: str | None = None
    judge_result: JudgeResult | None = None
    citation_valid: bool = True
    invalid_citation_ids: list[int] = field(default_factory=list)
    is_refusal: bool = False
    latency_ms: int = 0
    search_type: str = "fused"
    error: str | None = None


@dataclass
class EvalRun:
    """A complete evaluation run over a golden set."""

    run_id: str
    golden_path: str
    tenant_id: str
    num_items: int
    items: list[EvalItemResult] = field(default_factory=list)
    created_at: str = field(
        default_factory=lambda: datetime.now(UTC).isoformat()
    )
    config: dict[str, Any] = field(default_factory=dict)

    # --- aggregate metrics ---

    @property
    def mean_recall_at_k(self) -> dict[int, float]:
        if not self.items:
            return {}
        ks = self.items[0].recall_at_k.keys()
        return {
            k: sum(i.recall_at_k.get(k, 0.0) for i in self.items) / len(self.items)
            for k in ks
        }

    @property
    def mean_precision_at_k(self) -> dict[int, float]:
        if not self.items:
            return {}
        ks = self.items[0].precision_at_k.keys()
        return {
            k: sum(i.precision_at_k.get(k, 0.0) for i in self.items) / len(self.items)
            for k in ks
        }

    @property
    def mean_hit_rate(self) -> dict[int, float]:
        if not self.items:
            return {}
        ks = self.items[0].hit_rate_at_k.keys()
        return {
            k: sum(i.hit_rate_at_k.get(k, 0.0) for i in self.items) / len(self.items)
            for k in ks
        }

    @property
    def mean_mrr(self) -> float:
        return sum(i.mrr for i in self.items) / len(self.items) if self.items else 0.0

    @property
    def mean_ndcg_at_k(self) -> dict[int, float]:
        if not self.items:
            return {}
        ks = self.items[0].ndcg_at_k.keys()
        return {
            k: sum(i.ndcg_at_k.get(k, 0.0) for i in self.items) / len(self.items)
            for k in ks
        }

    @property
    def pass_rate(self) -> float:
        """Fraction of items with a judge result that passed."""
        judged = [i for i in self.items if i.judge_result is not None]
        if not judged:
            return 0.0
        passed_count = 0
        for item in judged:
            judge_result = item.judge_result
            if judge_result is not None and judge_result.passed:
                passed_count += 1
        return passed_count / len(judged)

    @property
    def citation_validity_rate(self) -> float:
        if not self.items:
            return 0.0
        return sum(1 for i in self.items if i.citation_valid) / len(self.items)

    @property
    def refusal_rate(self) -> float:
        if not self.items:
            return 0.0
        return sum(1 for i in self.items if i.is_refusal) / len(self.items)

    @property
    def error_rate(self) -> float:
        if not self.items:
            return 0.0
        return sum(1 for i in self.items if i.error is not None) / len(self.items)


async def _run_single_item(
    *,
    item: dict[str, Any],
    ctx: AccessContext,
    container: ServiceContainer,
    ks: tuple[int, ...],
    top_k: int,
    use_reranker: bool,
    use_generator: bool,
    use_judge: bool,
    rubric: list[dict[str, Any]] | None,
    judge_threshold: float,
    trace_id: str,
) -> EvalItemResult:
    """Run one golden item through the pipeline and return its result."""
    item_id = item.get("id", str(uuid4()))
    query = item.get("query", "")
    tenant_id = item.get("tenant_id", ctx.tenant_id)
    relevant = list(item.get("expected_relevant_docs", []) or [])

    result = EvalItemResult(
        item_id=item_id,
        query=query,
        tenant_id=tenant_id,
        relevant_doc_ids=relevant,
    )

    try:
        # --- retrieval ---
        embedder: Embedder = container.embedder
        chunk_store: ChunkStore = container.chunk_store

        # Rewrite (no conversation history for golden items -> returns query as-is)
        rewritten = await rewrite_query(query, None, container.llm_router)

        # Dense + keyword search in parallel
        qvec = (await embedder.embed([rewritten], kind="query"))[0]
        dense_hits, keyword_hits = await asyncio.gather(
            chunk_store.dense_search(qvec, top_k, ctx),
            chunk_store.keyword_search(rewritten, top_k, ctx),
        )

        # Fuse
        fused = rrf_fuse([dense_hits, keyword_hits], top_n=top_k)

        # Post-retrieval ACL re-check
        authorized = assert_authorized(fused, ctx)

        # Optional rerank
        hits: list[ChunkHit]
        if use_reranker and authorized:
            reranker: Reranker = container.reranker
            wrapped = CrossEncoderReranker(reranker)
            hits = await wrapped.rerank(rewritten, authorized, top_n=DEFAULT_RERANK_TOP_N)
            # Post-rerank ACL re-check (defense in depth)
            hits = assert_authorized(hits, ctx)
            result.search_type = "reranked"
        else:
            hits = authorized
            result.search_type = "fused"

        result.retrieved_doc_ids = _doc_ids_from_hits(hits)

        # --- metrics at document level ---
        relevant_set = set(relevant)
        for k in ks:
            result.recall_at_k[k] = recall_at_k(result.retrieved_doc_ids, relevant_set, k)
            result.precision_at_k[k] = precision_at_k(result.retrieved_doc_ids, relevant_set, k)
            result.hit_rate_at_k[k] = hit_rate(result.retrieved_doc_ids, relevant_set, k)
            result.ndcg_at_k[k] = ndcg_at_k(result.retrieved_doc_ids, relevant_set, k)
        result.mrr = reciprocal_rank(result.retrieved_doc_ids, relevant_set)

        # --- generation ---
        if use_generator and hits:
            context_str, citations = await assemble_context(
                hits, ctx, chunk_store, parent_context=True
            )
            response: Any = await generate_answer(
                query, context_str, citations, container.llm_generator, trace_id=trace_id
            )
            answer = response.text.strip()
            result.answer = answer

            # citation verification
            _, valid_citations, invalid_ids = verify_citations(answer, citations)
            result.citation_valid = len(invalid_ids) == 0
            result.invalid_citation_ids = invalid_ids
            result.is_refusal = _is_refusal(answer)

            # --- judge ---
            if use_judge:
                judge_rubric = rubric or [
                    {
                        "name": "factual_accuracy",
                        "description": "Answer supported by context",
                        "weight": 0.5,
                    },
                    {
                        "name": "citation_quality",
                        "description": "Citations reference retrieved sources",
                        "weight": 0.3,
                    },
                    {
                        "name": "completeness",
                        "description": "Answer addresses the question",
                        "weight": 0.2,
                    },
                ]
                result.judge_result = await judge_answer(
                    question=query,
                    answer=answer,
                    rubric=judge_rubric,
                    llm_client=container.llm_judge,
                    cost_ledger=container.cost_ledger,
                    tenant_id=tenant_id,
                    user_id=ctx.user_id,
                    trace_id=trace_id,
                    threshold=judge_threshold,
                )

    except Exception as exc:  # noqa: BLE001 - record and continue per item
        result.error = f"{type(exc).__name__}: {exc}"

    return result


async def run_eval(
    *,
    container: ServiceContainer,
    items: list[dict[str, Any]],
    access_context: AccessContext,
    ks: tuple[int, ...] = DEFAULT_KS,
    top_k: int = DEFAULT_TOP_K,
    use_reranker: bool = True,
    use_generator: bool = True,
    use_judge: bool = False,
    rubric: list[dict[str, Any]] | None = None,
    judge_threshold: float = 0.7,
    trace_id: str | None = None,
    golden_path: str = "",
) -> EvalRun:
    """Run a golden set through the pipeline and return an EvalRun.

    Args:
        container: ServiceContainer with all adapters wired.
        items: Golden query items (dicts with id/query/tenant_id/expected_relevant_docs).
        access_context: Caller's access context (enforces tenant isolation).
        ks: Cutoffs for recall/precision/hit_rate/nDCG.
        top_k: Number of candidates to retrieve per search path.
        use_reranker: Whether to apply cross-encoder reranking.
        use_generator: Whether to generate answers (needed for judge/citation metrics).
        use_judge: Whether to run the LLM judge on answers.
        rubric: Optional judge rubric (uses a default if not provided and use_judge).
        judge_threshold: Score threshold for judge "passed".
        trace_id: Optional trace ID (generated if omitted).
        golden_path: Source path of the golden file (for reporting).

    Returns:
        EvalRun with per-item results and aggregate metrics.
    """
    if trace_id is None:
        trace_id = str(uuid4())

    run_id = str(uuid4())

    results: list[EvalItemResult] = []
    for item in items:
        result = await _run_single_item(
            item=item,
            ctx=access_context,
            container=container,
            ks=ks,
            top_k=top_k,
            use_reranker=use_reranker,
            use_generator=use_generator,
            use_judge=use_judge,
            rubric=rubric,
            judge_threshold=judge_threshold,
            trace_id=trace_id,
        )
        results.append(result)

    return EvalRun(
        run_id=run_id,
        golden_path=golden_path,
        tenant_id=access_context.tenant_id,
        num_items=len(items),
        items=results,
        config={
            "ks": list(ks),
            "top_k": top_k,
            "use_reranker": use_reranker,
            "use_generator": use_generator,
            "use_judge": use_judge,
            "judge_threshold": judge_threshold,
            "trace_id": trace_id,
        },
    )


def compare_evals(run_a: EvalRun, run_b: EvalRun) -> dict[str, Any]:
    """Compare two EvalRuns and return metric deltas (run_b - run_a).

    Returns a dict with run ids, per-metric deltas, and an ``improved`` flag
    that is True when the primary metric (mean MRR) improved.
    """
    deltas: dict[str, float] = {}

    def _add_delta(name: str, a: float, b: float) -> None:
        deltas[name] = round(b - a, 4)

    # Recall / precision / hit / nDCG deltas
    for k in sorted(set(run_a.mean_recall_at_k) | set(run_b.mean_recall_at_k)):
        va = run_a.mean_recall_at_k.get(k, 0.0)
        vb = run_b.mean_recall_at_k.get(k, 0.0)
        _add_delta(f"mean_recall_at_k[{k}]", va, vb)
    for k in sorted(set(run_a.mean_precision_at_k) | set(run_b.mean_precision_at_k)):
        va = run_a.mean_precision_at_k.get(k, 0.0)
        vb = run_b.mean_precision_at_k.get(k, 0.0)
        _add_delta(f"mean_precision_at_k[{k}]", va, vb)
    for k in sorted(set(run_a.mean_hit_rate) | set(run_b.mean_hit_rate)):
        va = run_a.mean_hit_rate.get(k, 0.0)
        vb = run_b.mean_hit_rate.get(k, 0.0)
        _add_delta(f"mean_hit_rate[{k}]", va, vb)
    for k in sorted(set(run_a.mean_ndcg_at_k) | set(run_b.mean_ndcg_at_k)):
        va = run_a.mean_ndcg_at_k.get(k, 0.0)
        vb = run_b.mean_ndcg_at_k.get(k, 0.0)
        _add_delta(f"mean_ndcg_at_k[{k}]", va, vb)

    _add_delta("mean_mrr", run_a.mean_mrr, run_b.mean_mrr)
    _add_delta("pass_rate", run_a.pass_rate, run_b.pass_rate)
    _add_delta("citation_validity_rate", run_a.citation_validity_rate, run_b.citation_validity_rate)
    _add_delta("refusal_rate", run_a.refusal_rate, run_b.refusal_rate)
    _add_delta("error_rate", run_a.error_rate, run_b.error_rate)

    improved = run_b.mean_mrr > run_a.mean_mrr

    return {
        "run_a_id": run_a.run_id,
        "run_b_id": run_b.run_id,
        "metric_deltas": deltas,
        "improved": improved,
        "num_items_a": run_a.num_items,
        "num_items_b": run_b.num_items,
    }
