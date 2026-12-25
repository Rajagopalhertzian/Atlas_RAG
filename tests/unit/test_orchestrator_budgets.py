"""Tests for orchestrator/budgets.py — TDD first (H module).

Budgets enforce step, time, and token limits on the LangGraph router so
that no request can loop forever or consume unbounded resources.
"""

import time

import pytest

from atlasrag.core.errors import BudgetExhaustedError
from atlasrag.orchestrator.budgets import Budgets


class TestBudgetsStep:
    """Step budget: max number of graph nodes a request can visit."""

    def test_default_max_steps(self):
        b = Budgets()
        assert b.max_steps == 10

    def test_consume_steps_within_budget(self):
        b = Budgets(max_steps=5)
        for _ in range(5):
            b.consume_step()  # should not raise
        assert b.steps_consumed == 5
        assert b.steps_remaining == 0

    def test_consume_step_exceeds_budget(self):
        b = Budgets(max_steps=3)
        for _ in range(3):
            b.consume_step()
        with pytest.raises(BudgetExhaustedError) as exc:
            b.consume_step()
        assert exc.value.code == "BUDGET_EXHAUSTED"
        assert exc.value.details["budget_type"] == "steps"
        assert exc.value.details["limit"] == 3
        assert exc.value.details["consumed"] == 4

    def test_steps_remaining(self):
        b = Budgets(max_steps=10)
        b.consume_step()
        b.consume_step()
        assert b.steps_remaining == 8

    def test_custom_max_steps(self):
        b = Budgets(max_steps=1)
        b.consume_step()
        with pytest.raises(BudgetExhaustedError):
            b.consume_step()


class TestBudgetsTokens:
    """Token budget: max tokens consumed by LLM calls."""

    def test_consume_tokens_within_budget(self):
        b = Budgets(max_tokens=100)
        b.consume_tokens(30)
        b.consume_tokens(50)
        b.consume_tokens(20)
        assert b.tokens_consumed == 100
        assert b.tokens_remaining == 0

    def test_consume_tokens_exceeds_budget(self):
        b = Budgets(max_tokens=50)
        b.consume_tokens(30)
        with pytest.raises(BudgetExhaustedError) as exc:
            b.consume_tokens(30)
        assert exc.value.code == "BUDGET_EXHAUSTED"
        assert exc.value.details["budget_type"] == "tokens"
        assert exc.value.details["limit"] == 50
        assert exc.value.details["consumed"] == 60

    def test_tokens_remaining(self):
        b = Budgets(max_tokens=200)
        b.consume_tokens(70)
        assert b.tokens_remaining == 130


class TestBudgetsTime:
    """Time budget: max wall-clock time for a request."""

    def test_check_time_within_budget(self):
        b = Budgets(max_time_ms=10000)
        b.start_timer()
        # Small amount of work should not exceed 10 seconds
        b.check_time()
        assert b.time_consumed_ms >= 0

    def test_check_time_exceeds_budget(self):
        b = Budgets(max_time_ms=1)  # 1 ms — essentially instant expiry
        b.start_timer()
        time.sleep(0.02)  # 20 ms
        with pytest.raises(BudgetExhaustedError) as exc:
            b.check_time()
        assert exc.value.code == "BUDGET_EXHAUSTED"
        assert exc.value.details["budget_type"] == "time"

    def test_time_remaining(self):
        b = Budgets(max_time_ms=5000)
        b.start_timer()
        remaining = b.time_remaining_ms
        assert remaining <= 5000
        assert remaining >= 0


class TestBudgetsIntegration:
    """Budgets work together and expose remaining values."""

    def test_all_remaining(self):
        b = Budgets(max_steps=10, max_time_ms=30000, max_tokens=4000)
        b.consume_step()
        b.consume_tokens(100)
        b.start_timer()
        assert b.steps_remaining == 9
        assert b.tokens_remaining == 3900
        assert b.time_remaining_ms <= 30000

    def test_budget_exceeded_flag(self):
        b = Budgets(max_steps=2)
        b.consume_step()
        b.consume_step()
        assert not b.budget_exceeded
        try:
            b.consume_step()
        except BudgetExhaustedError:
            b.budget_exceeded = True
        assert b.budget_exceeded
        assert b.budget_type == "steps"
