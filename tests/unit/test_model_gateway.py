"""Tests for gateway/model_gateway.py - role-based model selection with retries, breaker, fallback."""

from __future__ import annotations

import asyncio
from uuid import uuid4

import pytest

from atlasrag.core.errors import LLMProviderError
from atlasrag.core.interfaces import CostLedger, CostLedgerEntry, LLMClient, LLMRequest, LLMResponse
from atlasrag.gateway.model_gateway import CircuitBreaker, ModelGateway


class FakeProvider(LLMClient):
    """Fake LLM provider for gateway tests."""

    def __init__(self, name: str, response_text: str = "ok", fail: bool = False, fail_after: int | None = None):
        self.name = name
        self._response_text = response_text
        self.fail = fail
        self.fail_after = fail_after
        self.call_count = 0
        self.stream_called = False

    @property
    def provider_name(self) -> str:
        return self.name

    @property
    def model_id(self) -> str:
        return "fake-model"

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.call_count += 1
        if self.fail:
            raise RuntimeError(f"{self.name} failure")
        if self.fail_after is not None and self.call_count >= self.fail_after:
            raise RuntimeError(f"{self.name} failure after {self.fail_after} calls")
        return LLMResponse(
            text=self._response_text,
            model="fake-model",
            latency_ms=5,
            usage={"input_tokens": 10, "output_tokens": 5},
        )

    async def stream(self, request: LLMRequest):  # type: ignore[override]
        self.stream_called = True
        if self.fail:
            raise RuntimeError(f"{self.name} stream failure")
        for word in self._response_text.split():
            yield word + " "


class FakeCostLedger(CostLedger):
    """Fake cost ledger for gateway tests."""

    def __init__(self):
        self.entries: list[CostLedgerEntry] = []

    async def record(self, entry: CostLedgerEntry) -> None:
        self.entries.append(entry)

    async def get_tenant_costs(self, tenant_id, start, end):  # type: ignore[override]
        return [e for e in self.entries if e.tenant_id == tenant_id]

    async def get_user_costs(self, tenant_id, user_id, start, end):  # type: ignore[override]
        return [e for e in self.entries if e.tenant_id == tenant_id and e.user_id == user_id]


@pytest.fixture
def cost_ledger():
    return FakeCostLedger()


@pytest.fixture
def providers():
    return {
        "fake": FakeProvider("fake", response_text="fake response"),
        "groq": FakeProvider("groq", response_text="groq response"),
        "openai": FakeProvider("openai", response_text="openai response"),
        "failing": FakeProvider("failing", fail=True, response_text="never"),
    }


@pytest.fixture
def fallback_chains():
    return {
        "generator": ["groq", "openai", "fake"],
        "router": ["fake"],
        "judge": ["openai"],
    }


@pytest.fixture
def gateway(providers, fallback_chains, cost_ledger):
    return ModelGateway(
        providers=providers,
        fallback_chains=fallback_chains,
        cost_ledger=cost_ledger,
        max_retries=2,
        base_delay_s=0.01,
    )


class TestModelGateway:
    """Test model gateway role-based selection and fallback."""

    @pytest.mark.asyncio
    async def test_generate_uses_first_provider_in_chain(self, gateway, providers, cost_ledger):
        request = LLMRequest(role="generator", messages=[{"role": "user", "content": "hello"}])
        response = await gateway.generate("generator", request, "acme", "alice", str(uuid4()))

        assert response.text == "groq response"
        assert providers["groq"].call_count == 1
        assert providers["openai"].call_count == 0
        assert len(cost_ledger.entries) == 1

    @pytest.mark.asyncio
    async def test_fallback_on_provider_failure(self, gateway, providers, cost_ledger):
        # Make groq fail, openai should be used
        providers["groq"].fail = True
        request = LLMRequest(role="generator", messages=[{"role": "user", "content": "hello"}])
        response = await gateway.generate("generator", request, "acme", "alice", str(uuid4()))

        assert response.text == "openai response"
        assert providers["groq"].call_count >= 1
        assert providers["openai"].call_count >= 1

    @pytest.mark.asyncio
    async def test_all_providers_fail_raises(self, gateway, providers):
        providers["groq"].fail = True
        providers["openai"].fail = True
        providers["fake"].fail = True

        request = LLMRequest(role="generator", messages=[{"role": "user", "content": "hello"}])
        with pytest.raises(LLMProviderError):
            await gateway.generate("generator", request, "acme", "alice", str(uuid4()))

    @pytest.mark.asyncio
    async def test_role_set_on_request(self, gateway, providers):
        request = LLMRequest(role="router", messages=[{"role": "user", "content": "route this"}])
        await gateway.generate("router", request, "acme", "alice", str(uuid4()))

        assert request.role == "router"

    @pytest.mark.asyncio
    async def test_cost_ledger_recorded(self, gateway, cost_ledger):
        request = LLMRequest(role="generator", messages=[{"role": "user", "content": "hello"}])
        await gateway.generate("generator", request, "tenant-1", "user-1", str(uuid4()))

        assert len(cost_ledger.entries) == 1
        assert cost_ledger.entries[0].tenant_id == "tenant-1"
        assert cost_ledger.entries[0].user_id == "user-1"
        assert cost_ledger.entries[0].model_role == "generator"

    @pytest.mark.asyncio
    async def test_unknown_role_uses_default_chain(self, gateway, providers):
        request = LLMRequest(role="generator", messages=[{"role": "user", "content": "hello"}])
        response = await gateway.generate("guard", request, "acme", "alice", str(uuid4()))

        # Default chain is ["fake"]
        assert response.text == "fake response"

    @pytest.mark.asyncio
    async def test_stream_yields_tokens(self, gateway, providers):
        request = LLMRequest(role="generator", messages=[{"role": "user", "content": "stream this"}])
        tokens = []
        async for token in gateway.stream("generator", request, "acme", "alice", str(uuid4())):
            tokens.append(token)

        assert "".join(tokens).strip() == "groq response"
        assert providers["groq"].stream_called

    @pytest.mark.asyncio
    async def test_stream_fallback_on_failure(self, gateway, providers):
        providers["groq"].fail = True
        request = LLMRequest(role="generator", messages=[{"role": "user", "content": "stream"}])
        tokens = []
        async for token in gateway.stream("generator", request, "acme", "alice", str(uuid4())):
            tokens.append(token)

        assert "".join(tokens).strip() == "openai response"

    @pytest.mark.asyncio
    async def test_stream_all_fail_raises(self, gateway, providers):
        providers["groq"].fail = True
        providers["openai"].fail = True
        providers["fake"].fail = True

        request = LLMRequest(role="generator", messages=[{"role": "user", "content": "stream"}])
        with pytest.raises(LLMProviderError):
            async for _ in gateway.stream("generator", request, "acme", "alice", str(uuid4())):
                pass


class TestCircuitBreaker:
    """Test circuit breaker behavior."""

    def test_breaker_closes_after_success(self):
        breaker = CircuitBreaker(failure_threshold=3, reset_s=30)
        assert not breaker.is_open()

        breaker.record_failure()
        breaker.record_failure()
        assert not breaker.is_open()  # 2 < 3

        breaker.record_failure()
        assert breaker.is_open()  # 3 >= 3

        breaker.record_success()
        assert not breaker.is_open()

    def test_breaker_opens_after_threshold(self):
        breaker = CircuitBreaker(failure_threshold=2, reset_s=30)
        breaker.record_failure()
        assert not breaker.is_open()
        breaker.record_failure()
        assert breaker.is_open()

    def test_breaker_resets_after_timeout(self):
        breaker = CircuitBreaker(failure_threshold=1, reset_s=0.001)
        breaker.record_failure()
        assert breaker.is_open()

        # reset_s=0.001 means reset after 1ms
        import time

        time.sleep(0.01)
        assert not breaker.is_open()

    def test_record_success_resets_failures(self):
        breaker = CircuitBreaker(failure_threshold=2, reset_s=30)
        breaker.record_failure()
        breaker.record_success()
        breaker.record_failure()
        assert not breaker.is_open()  # failures reset to 0 after success

    def test_gateway_uses_breaker_per_provider(self, gateway, providers):
        """Breaker is per-provider, one failing provider doesn't block others."""
        providers["groq"].fail = True
        # Trip groq's breaker
        for _ in range(5):
            try:
                request = LLMRequest(role="generator", messages=[{"role": "user", "content": "x"}])
                asyncio.run(gateway.generate("generator", request, "acme", "alice", str(uuid4())))
            except Exception:
                pass

        # groq's breaker should be open now
        assert gateway._breaker_for("groq").is_open()
