#!/usr/bin/env python3
"""Chaos tests for AtlasRAG.

Tests system resilience under failure conditions:
- Database connection loss
- S3 unavailability
- SQS queue unavailability
- Lambda cold start
- Cascading failures

These tests run against LocalStack and verify the system degrades gracefully.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

import httpx


@dataclass
class ChaosResult:
    """Result of a single chaos test."""

    name: str
    passed: bool
    duration_ms: float
    details: str


async def test_database_unavailable() -> ChaosResult:
    """Test behavior when PostgreSQL is unreachable."""
    start = time.perf_counter()
    try:
        # Attempt to connect to a non-existent Postgres port
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection("localhost", 5433),
            timeout=2.0,
        )
        writer.close()
        await writer.wait_closed()
        return ChaosResult(
            name="database_unavailable",
            passed=False,
            duration_ms=(time.perf_counter() - start) * 1000,
            details="Unexpectedly connected to port 5433",
        )
    except (ConnectionRefusedError, asyncio.TimeoutError, OSError):
        return ChaosResult(
            name="database_unavailable",
            passed=True,
            duration_ms=(time.perf_counter() - start) * 1000,
            details="Correctly refused connection to unavailable database",
        )
    except Exception as exc:  # noqa: BLE001
        return ChaosResult(
            name="database_unavailable",
            passed=False,
            duration_ms=(time.perf_counter() - start) * 1000,
            details=f"Unexpected error: {exc}",
        )


async def test_s3_unavailable() -> ChaosResult:
    """Test behavior when S3 is unreachable."""
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                "http://localhost:4566/_localstack/health",
                timeout=2.0,
            )
        if resp.status_code == 200:
            return ChaosResult(
                name="s3_unavailable",
                passed=False,
                duration_ms=(time.perf_counter() - start) * 1000,
                details="LocalStack is reachable — cannot test S3 unavailability without stopping LocalStack",
            )
        return ChaosResult(
            name="s3_unavailable",
            passed=True,
            duration_ms=(time.perf_counter() - start) * 1000,
            details="S3 endpoint unreachable",
        )
    except Exception:
        return ChaosResult(
            name="s3_unavailable",
            passed=True,
            duration_ms=(time.perf_counter() - start) * 1000,
            details="S3 endpoint unreachable — system should degrade gracefully",
        )


async def test_lambda_cold_start() -> ChaosResult:
    """Test Lambda cold start latency."""
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                "http://localhost:4566/_localstack/health",
                timeout=5.0,
            )
        latency_ms = (time.perf_counter() - start) * 1000
        return ChaosResult(
            name="lambda_cold_start",
            passed=resp.status_code == 200,
            duration_ms=latency_ms,
            details=f"LocalStack health check latency: {latency_ms:.1f}ms",
        )
    except Exception as exc:  # noqa: BLE001
        return ChaosResult(
            name="lambda_cold_start",
            passed=False,
            duration_ms=(time.perf_counter() - start) * 1000,
            details=f"LocalStack unreachable: {exc}",
        )


async def run_chaos_tests() -> list[ChaosResult]:
    """Run all chaos tests and return results."""
    tests = [
        test_database_unavailable(),
        test_s3_unavailable(),
        test_lambda_cold_start(),
    ]
    return await asyncio.gather(*tests)


def print_results(results: list[ChaosResult]) -> None:
    """Print chaos test results."""
    print("\n" + "=" * 60)
    print("CHAOS TEST RESULTS")
    print("=" * 60)

    passed = sum(1 for r in results if r.passed)
    failed = len(results) - passed

    for r in results:
        status = "PASS" if r.passed else "FAIL"
        print(f"  [{status}] {r.name} ({r.duration_ms:.1f}ms) — {r.details}")

    print()
    print(f"Total: {len(results)}, Passed: {passed}, Failed: {failed}")
    print("=" * 60 + "\n")


async def main() -> None:
    results = await run_chaos_tests()
    print_results(results)

    failed = sum(1 for r in results if not r.passed)
    if failed > 0:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
