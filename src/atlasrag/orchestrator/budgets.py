"""Step, time, and token budgets for the LangGraph orchestrator.

Budgets bound how far a request can travel through the graph so that no
query can loop forever or consume unbounded LLM tokens / wall-clock time.

When any budget is exhausted, :class:`BudgetExhaustedError` is raised and
the router terminates the request with an error response.
"""

from __future__ import annotations

import time

from atlasrag.core.errors import BudgetExhaustedError


class Budgets:
    """Track step, time, and token consumption for a single request.

    Parameters
    ----------
    max_steps:
        Maximum number of graph nodes the request may visit.
    max_time_ms:
        Maximum wall-clock time (ms) the request may take.
    max_tokens:
        Maximum LLM tokens the request may consume.
    """

    def __init__(
        self,
        max_steps: int = 10,
        max_time_ms: int = 30000,
        max_tokens: int = 4000,
    ) -> None:
        self.max_steps = max_steps
        self.max_time_ms = max_time_ms
        self.max_tokens = max_tokens

        self.steps_consumed: int = 0
        self.tokens_consumed: int = 0
        self.time_consumed_ms: int = 0
        self._start_time: float | None = None

        self.budget_exceeded: bool = False
        self.budget_type: str | None = None

    # ---- steps ----

    def consume_step(self) -> None:
        """Record one graph-node step. Raises if the step budget is exceeded."""
        self.steps_consumed += 1
        if self.steps_consumed > self.max_steps:
            self.budget_exceeded = True
            self.budget_type = "steps"
            raise BudgetExhaustedError(
                "steps",
                self.max_steps,
                self.steps_consumed,
            )

    @property
    def steps_remaining(self) -> int:
        return max(0, self.max_steps - self.steps_consumed)

    # ---- tokens ----

    def consume_tokens(self, count: int) -> None:
        """Record ``count`` LLM tokens. Raises if the token budget is exceeded."""
        if count < 0:
            raise ValueError("token count must be non-negative")
        self.tokens_consumed += count
        if self.tokens_consumed > self.max_tokens:
            self.budget_exceeded = True
            self.budget_type = "tokens"
            raise BudgetExhaustedError(
                "tokens",
                self.max_tokens,
                self.tokens_consumed,
            )

    @property
    def tokens_remaining(self) -> int:
        return max(0, self.max_tokens - self.tokens_consumed)

    # ---- time ----

    def start_timer(self) -> None:
        """Mark the start of the request's time budget."""
        self._start_time = time.perf_counter()

    def check_time(self) -> None:
        """Raise :class:`BudgetExhaustedError` if elapsed time exceeds the budget."""
        if self._start_time is None:
            return  # timer not started; nothing to check
        elapsed_ms = int((time.perf_counter() - self._start_time) * 1000)
        self.time_consumed_ms = elapsed_ms
        if elapsed_ms > self.max_time_ms:
            self.budget_exceeded = True
            self.budget_type = "time"
            raise BudgetExhaustedError(
                "time",
                self.max_time_ms,
                elapsed_ms,
            )

    @property
    def time_remaining_ms(self) -> int:
        if self._start_time is None:
            return self.max_time_ms
        elapsed_ms = int((time.perf_counter() - self._start_time) * 1000)
        return max(0, self.max_time_ms - elapsed_ms)
