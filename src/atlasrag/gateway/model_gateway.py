"""Model gateway: role-based model selection with retries, breaker, fallback.

Selects the appropriate LLM provider/model based on request role (generator,
router, judge, guard, vision). Implements retry with exponential backoff
and jitter, circuit breaker, fallback chain, and cost ledger writes.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator
from typing import Literal, cast

from atlasrag.core.errors import LLMProviderError
from atlasrag.core.interfaces import CostLedger, CostLedgerEntry, LLMClient
from atlasrag.core.models import LLMRequest, LLMResponse

# Role literal types
_GeneratorRole = Literal["generator", "router", "judge", "guard", "vision"]
_CostModelRole = Literal["generator", "router", "judge", "guard", "vision", "embedder", "reranker"]


class ModelGateway:
    """Routes LLM requests to the appropriate provider by role.

    Implements:
      - Role-based model selection (generator, router, judge, guard, vision)
      - Fallback chain on provider failure
      - Retry with exponential backoff and jitter
      - Circuit breaker per provider
      - Cost ledger recording
    """

    def __init__(
        self,
        providers: dict[str, LLMClient],
        fallback_chains: dict[str, list[str]],
        cost_ledger: CostLedger,
        max_retries: int = 3,
        base_delay_s: float = 0.5,
    ) -> None:
        self.providers = providers
        self.fallback_chains = fallback_chains
        self.cost_ledger = cost_ledger
        self.max_retries = max_retries
        self.base_delay_s = base_delay_s
        self._breakers: dict[str, CircuitBreaker] = {}

    def _breaker_for(self, provider_name: str) -> CircuitBreaker:
        if provider_name not in self._breakers:
            self._breakers[provider_name] = CircuitBreaker(
                failure_threshold=5,
                reset_s=30,
            )
        return self._breakers[provider_name]

    async def generate(
        self,
        role: str,
        request: LLMRequest,
        tenant_id: str,
        user_id: str,
        trace_id: str,
    ) -> LLMResponse:
        """Generate with role-based selection, retries, breaker, fallback.

        Args:
            role: LLM role (generator, router, judge, guard, vision).
            request: LLM request.
            tenant_id: Tenant for cost ledger.
            user_id: User for cost ledger.
            trace_id: Trace ID for cost ledger.

        Returns:
            LLMResponse.

        Raises:
            LLMProviderError: If all providers in the chain fail.
        """
        request.role = cast(_GeneratorRole, role)

        # Determine provider chain for this role
        chain = self.fallback_chains.get(role, ["fake"])

        last_error: Exception | None = None

        for provider_name in chain:
            provider = self.providers.get(provider_name)
            if provider is None:
                continue

            breaker = self._breaker_for(provider_name)
            if breaker.is_open():
                continue

            try:
                start = time.perf_counter()
                response = await self._retry_generate(provider, request)
            except Exception as exc:
                last_error = exc
                breaker.record_failure()
                continue
            else:
                latency_ms = int((time.perf_counter() - start) * 1000)
                response.latency_ms = latency_ms

                # Record cost
                await self._record_cost(
                    role, provider_name, response, tenant_id, user_id, trace_id
                )

                breaker.record_success()
                return response

        raise LLMProviderError(
            f"All providers failed for role {role}: {last_error}",
            role=role,
        )

    async def stream(
        self,
        role: str,
        request: LLMRequest,
        tenant_id: str,
        user_id: str,
        trace_id: str,
    ) -> AsyncIterator[str]:
        """Stream with role-based selection and fallback."""
        request.role = cast(_GeneratorRole, role)

        chain = self.fallback_chains.get(role, ["fake"])
        last_error: Exception | None = None

        for provider_name in chain:
            provider = self.providers.get(provider_name)
            if provider is None:
                continue

            breaker = self._breaker_for(provider_name)
            if breaker.is_open():
                continue

            try:
                async for token in provider.stream(request):  # type: ignore[attr-defined]
                    yield token
            except Exception as exc:
                last_error = exc
                breaker.record_failure()
                continue
            else:
                breaker.record_success()
                return

        raise LLMProviderError(
            f"All providers failed for streaming role {role}: {last_error}",
            role=role,
        )

    async def _retry_generate(
        self,
        provider: LLMClient,
        request: LLMRequest,
    ) -> LLMResponse:
        """Generate with exponential backoff and jitter retries."""
        import random

        last_error: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                return await provider.generate(request)
            except Exception as exc:
                last_error = exc
                if attempt < self.max_retries - 1:
                    delay = self.base_delay_s * (2 ** attempt)
                    jitter = random.uniform(0, delay * 0.3)
                    await _sleep(delay + jitter)
        raise last_error  # type: ignore[misc]

    async def _record_cost(
        self,
        role: str,
        provider_name: str,
        response: LLMResponse,
        tenant_id: str,
        user_id: str,
        trace_id: str,
    ) -> None:
        """Record cost entry to ledger."""
        usage = response.usage or {}
        entry = CostLedgerEntry(
            tenant_id=tenant_id,
            user_id=user_id,
            trace_id=trace_id,
            model_role=cast(_CostModelRole, role),
            provider=provider_name,
            model=response.model,
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
            estimated_cost_usd=0.0,  # Would be calculated from pricing table
        )
        await self.cost_ledger.record(entry)


class CircuitBreaker:
    """Simple circuit breaker with failure threshold and reset timeout."""

    def __init__(self, failure_threshold: int = 5, reset_s: int = 30) -> None:
        self.failure_threshold = failure_threshold
        self.reset_s = reset_s
        self._failures = 0
        self._opened_at: float | None = None

    def is_open(self) -> bool:
        if self._opened_at is None:
            return False
        if time.time() - self._opened_at >= self.reset_s:
            self._opened_at = None
            self._failures = 0
            return False
        return True

    def record_success(self) -> None:
        self._failures = 0
        self._opened_at = None

    def record_failure(self) -> None:
        self._failures += 1
        if self._failures >= self.failure_threshold:
            self._opened_at = time.time()


async def _sleep(seconds: float) -> None:
    import asyncio

    await asyncio.sleep(seconds)
