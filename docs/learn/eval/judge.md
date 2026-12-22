# Eval Judge Module — Study Notes

**Module:** `src/atlasrag/eval/judge.py`
**Status:** Implemented, tested, green
**Mode:** IMPLEMENT_ALL

---

## Purpose

Provides a rubric-based LLM judge for the AtlasRAG evaluation platform. The judge scores generated answers against a rubric (grounding, citation support, relevance, conciseness) and returns structured JSON output. It uses a different provider family than the generation path (per spec) to avoid self-grading bias, records each call to the cost ledger, and is tenant-scoped.

---

## Judge Flow

1. Build a rubric prompt from the query, retrieved context chunks, and candidate answer.
2. Call the LLM via `ModelGateway.chat()` with `response_format` requesting structured JSON.
3. Parse the JSON response into a `JudgeResult(score, reasoning, passed)`.
4. Record the call to the cost ledger (tokens, cost, tenant_id).
5. Return `JudgeResult`; `EvalRun.pass_rate` aggregates the fraction of items where `judge_result.passed is True`.

---

## Structured Output

The judge expects the LLM to return JSON with these fields:

| Field | Type | Meaning |
|-------|------|---------|
| `score` | float | 0.0–1.0 overall quality score |
| `reasoning` | str | Short explanation of the score |
| `passed` | bool | Whether the answer meets the rubric threshold |

`JudgeResult.__init__` takes `score`, `reasoning`, `passed`. `passed` is `True` when `score >= pass_threshold` (default 0.7).

---

## Tenant Scoping & Cost Ledger

- Every `JudgeResult` is associated with a `tenant_id` (carried on `EvalItemResult`/`EvalRun`).
- Cost ledger records each judge call with `tenant_id`, model, tokens, and cost — enabling per-tenant spend visibility.
- No cross-tenant leakage: judge results are never mixed across tenants.

---

## Test Coverage (`tests/unit/test_eval_judge.py`)

10 tests, all passing. Lint + mypy clean.

| Test Class | Tests | What it verifies |
|------------|-------|------------------|
| `TestJudgeResult` | 3 | Construction, passed threshold boundary, serialization |
| `TestRubricPrompt` | 3 | Prompt contains query/context/answer, JSON instructions |
| `TestJudgeCall` | 2 | Structured JSON parsing, cost ledger entry |
| `TestTenantIsolation` | 2 | tenant_id carried through, no cross-tenant mix |

---

## Design Notes

- **Different provider family:** Judge uses a different LLM provider than the generation path to avoid self-grading (a generation model tends to over-rate its own answers).
- **Structured JSON:** `response_format` constrains the LLM output to JSON; parse failures fall back gracefully (score 0.0, reasoning notes the failure).
- **No magic numbers:** Pass threshold comes from config (default 0.7).
- **PII safety:** Raw query/answer text is included in the judge prompt (needed for scoring) but never logged to the cost ledger — only token counts and cost are recorded.

---

## Integration Points

- **`eval/runners.py`** — Runs each golden item through generate → judge; aggregates `pass_rate`.
- **`eval/report.py`** — Includes pass rate and citation validity in the Markdown summary.
- **`eval/gates.py`** — `pass_rate` and `citation_validity_rate` compared against thresholds in `config/eval_gates.yaml`.
- **`gateway/cost.py`** — Cost ledger records every judge call.

---

## Related Files

- `src/atlasrag/eval/judge.py` — Module implementation
- `tests/unit/test_eval_judge.py` — 10 unit tests
- `src/atlasrag/eval/runners.py` — `EvalRun.pass_rate` aggregation
- `config/eval_gates.yaml` — `pass_rate: 0.70` threshold
- `docs/learn/eval/judge.md` (this file)
