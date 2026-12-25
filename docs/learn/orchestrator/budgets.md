# Orchestrator Budgets — Study Notes

## Overview

The `Budgets` class (`src/atlasrag/orchestrator/budgets.py`) enforces step,
time, and token limits on requests flowing through the LangGraph orchestrator.
Without budgets, a misbehaving or adversarial request could loop forever
through the graph, consume unbounded LLM tokens, or take excessive wall-clock
time.

## Three Budget Types

### Step Budget

Limits how many graph nodes a single request may visit. Each node calls
`consume_step()`; when the counter exceeds `max_steps`,
`BudgetExhaustedError` is raised with `budget_type="steps"`.

**Default**: 10 steps per request.

### Time Budget

Limits wall-clock time. `start_timer()` records the start; `check_time()`
compares elapsed time against `max_time_ms`. Exceeded time raises
`BudgetExhaustedError` with `budget_type="time"`.

**Default**: 30 seconds per request.

### Token Budget

Limits LLM token consumption. Each `consume_tokens(n)` call adds `n` to the
counter. Exceeding `max_tokens` raises `BudgetExhaustedError` with
`budget_type="tokens"`.

**Default**: 4000 tokens per request.

## Usage in the Graph

The `AtlasRAGGraph.run()` method creates a `Budgets` instance and checks it
before every node. If any budget is exhausted, the graph terminates early
with an error response instead of continuing.

```python
budgets = Budgets(max_steps=10, max_time_ms=30000, max_tokens=4000)
budgets.start_timer()
# ... before each node:
budgets.consume_step()
budgets.check_time()
budgets.consume_tokens(llm_usage["total_tokens"])
```

## Error Handling

`BudgetExhaustedError` carries `budget_type`, `limit`, and `consumed` in
its `details` dict, enabling the API layer to surface precise error messages.

## Multi-Tenancy

Budgets are per-request, not per-tenant. However, each request carries a
`tenant_id` in its `OrchestratorState`, so a misbehaving tenant cannot
exhaust budgets for other tenants (each request gets its own `Budgets`
instance).

## Configuration

All defaults come from `config/*.yaml` — no magic numbers in code. The graph
constructor accepts `max_steps`, `max_time_ms`, and `max_tokens` parameters
that override the defaults.

## Testing

See `tests/unit/test_orchestrator_budgets.py` for TDD tests covering step,
time, and token exhaustion, remaining-value computation, and integration.
