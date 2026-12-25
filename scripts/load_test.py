#!/usr/bin/env python3
"""Load test script for AtlasRAG API.

Simulates concurrent users hitting the /v1/chat and /v1/documents endpoints
to measure throughput, latency, and error rates under load.

Usage:
    uv run python scripts/load_test.py --url http://localhost:8000 --users 10 --duration 60
"""

from __future__ import annotations

import argparse
import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

import httpx


@dataclass
class RequestResult:
    """Result of a single load test request."""

    method: str
    path: str
    status_code: int
    latency_ms: float
    success: bool
    error: str | None = None


@dataclass
class LoadTestReport:
    """Aggregated load test results."""

    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    latencies_ms: list[float] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    start_time: float = 0.0
    end_time: float = 0.0

    @property
    def duration_seconds(self) -> float:
        return self.end_time - self.start_time

    @property
    def requests_per_second(self) -> float:
        if self.duration_seconds <= 0:
            return 0.0
        return self.total_requests / self.duration_seconds

    @property
    def error_rate(self) -> float:
        if self.total_requests == 0:
            return 0.0
        return self.failed_requests / self.total_requests

    @property
    def p50_latency_ms(self) -> float:
        return self._percentile(50)

    @property
    def p95_latency_ms(self) -> float:
        return self._percentile(95)

    @property
    def p99_latency_ms(self) -> float:
        return self._percentile(99)

    def _percentile(self, p: int) -> float:
        if not self.latencies_ms:
            return 0.0
        sorted_latencies = sorted(self.latencies_ms)
        k = (len(sorted_latencies) - 1) * (p / 100.0)
        f = int(k)
        c = k - f
        if f + 1 < len(sorted_latencies):
            return sorted_latencies[f] + c * (sorted_latencies[f + 1] - sorted_latencies[f])
        return sorted_latencies[f]

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "error_rate": self.error_rate,
            "requests_per_second": self.requests_per_second,
            "duration_seconds": self.duration_seconds,
            "latencies_ms": {
                "p50": self.p50_latency_ms,
                "p95": self.p95_latency_ms,
                "p99": self.p99_latency_ms,
                "min": min(self.latencies_ms) if self.latencies_ms else 0,
                "max": max(self.latencies_ms) if self.latencies_ms else 0,
            },
        }


async def make_request(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    token: str | None = None,
) -> RequestResult:
    """Make a single HTTP request and record the result."""
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    start = time.perf_counter()
    try:
        if method == "GET":
            resp = await client.get(path, headers=headers, timeout=30.0)
        elif method == "POST":
            resp = await client.post(path, json=payload, headers=headers, timeout=30.0)
        else:
            raise ValueError(f"Unsupported method: {method}")
        latency_ms = (time.perf_counter() - start) * 1000
        return RequestResult(
            method=method,
            path=path,
            status_code=resp.status_code,
            latency_ms=latency_ms,
            success=resp.is_success,
        )
    except Exception as exc:  # noqa: BLE001
        latency_ms = (time.perf_counter() - start) * 1000
        return RequestResult(
            method=method,
            path=path,
            status_code=0,
            latency_ms=latency_ms,
            success=False,
            error=str(exc),
        )


async def simulate_user(
    client: httpx.AsyncClient,
    base_url: str,
    token: str | None,
    stop_event: asyncio.Event,
    results: list[RequestResult],
) -> None:
    """Simulate a single user making requests until stop_event is set."""
    while not stop_event.is_set():
        # Mix of GET /v1/healthz and POST /v1/chat requests
        import random

        choice = random.random()

        if choice < 0.3:
            # Health check (lightweight)
            result = await make_request(client, "GET", f"{base_url}/v1/healthz", token=token)
        elif choice < 0.7:
            # Document query
            result = await make_request(
                client,
                "POST",
                f"{base_url}/v1/chat",
                payload={"message": "What is the company's remote work policy?", "stream": False},
                token=token,
            )
        else:
            # Document list
            result = await make_request(client, "GET", f"{base_url}/v1/documents", token=token)

        results.append(result)

        # Think time between requests
        await asyncio.sleep(random.uniform(0.5, 2.0))


async def run_load_test(
    base_url: str,
    num_users: int,
    duration_seconds: int,
    token: str | None = None,
) -> LoadTestReport:
    """Run a load test with the specified number of concurrent users."""
    report = LoadTestReport()
    report.start_time = time.perf_counter()

    stop_event = asyncio.Event()
    results: list[RequestResult] = []

    async with httpx.AsyncClient(base_url=base_url) as client:
        tasks = [
            asyncio.create_task(simulate_user(client, base_url, token, stop_event, results))
            for _ in range(num_users)
        ]

        # Run for the specified duration
        await asyncio.sleep(duration_seconds)
        stop_event.set()

        # Wait for all user tasks to complete
        await asyncio.gather(*tasks, return_exceptions=True)

    report.end_time = time.perf_counter()
    report.total_requests = len(results)
    report.successful_requests = sum(1 for r in results if r.success)
    report.failed_requests = sum(1 for r in results if not r.success)
    report.latencies_ms = [r.latency_ms for r in results if r.success]
    report.errors = [r.error for r in results if r.error]

    return report


def print_report(report: LoadTestReport) -> None:
    """Print a formatted load test report."""
    print("\n" + "=" * 60)
    print("LOAD TEST REPORT")
    print("=" * 60)
    print(f"Total requests:     {report.total_requests}")
    print(f"Successful:         {report.successful_requests}")
    print(f"Failed:             {report.failed_requests}")
    print(f"Error rate:         {report.error_rate:.2%}")
    print(f"Duration:           {report.duration_seconds:.1f}s")
    print(f"Requests/sec:       {report.requests_per_second:.2f}")
    print()
    print("Latency (ms):")
    print(f"  p50:  {report.p50_latency_ms:.1f}")
    print(f"  p95:  {report.p95_latency_ms:.1f}")
    print(f"  p99:  {report.p99_latency_ms:.1f}")
    print(f"  min:  {min(report.latencies_ms) if report.latencies_ms else 0:.1f}")
    print(f"  max:  {max(report.latencies_ms) if report.latencies_ms else 0:.1f}")
    print("=" * 60 + "\n")


async def main() -> None:
    parser = argparse.ArgumentParser(description="AtlasRAG load test")
    parser.add_argument("--url", default="http://localhost:8000", help="Base URL of the API")
    parser.add_argument("--users", type=int, default=10, help="Number of concurrent users")
    parser.add_argument("--duration", type=int, default=60, help="Test duration in seconds")
    parser.add_argument("--token", default=None, help="Bearer token for authentication")
    parser.add_argument("--output", default=None, help="Write JSON report to file")
    args = parser.parse_args()

    print(f"Starting load test: {args.users} users for {args.duration}s against {args.url}")

    report = await run_load_test(args.url, args.users, args.duration, args.token)
    print_report(report)

    if args.output:
        with open(args.output, "w") as f:
            json.dump(report.to_dict(), f, indent=2)
        print(f"Report written to {args.output}")


if __name__ == "__main__":
    asyncio.run(main())
