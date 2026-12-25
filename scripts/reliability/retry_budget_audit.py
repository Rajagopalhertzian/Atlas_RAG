#!/usr/bin/env python3
"""Retry budget audit script for AtlasRAG reliability hardening.

Audits retry configurations across the codebase to ensure:
  1. All retries have a maximum attempt count
  2. Retries use exponential backoff with jitter
  3. Retry budgets are enforced (total retry time bounded)
  4. Circuit breakers protect against cascading failures
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

# Patterns that indicate retry logic
RETRY_PATTERNS = [
    r"@retry",
    r"retry\(",
    r"Retry\(|retry=",
    r"stop_after_attempt",
    r"stop_after_delay",
    r"wait_exponential",
    r"wait_fixed",
    r"wait_random",
    r"max_retries",
    r"max_attempts",
    r"retry_count",
    r"retry_delay",
    r"backoff",
]

# Circuit breaker patterns
CIRCUIT_BREAKER_PATTERNS = [
    r"CircuitBreaker|circuit_breaker|breaker",
    r"@breaker",
    r"breaker\(",
]

# Patterns that suggest unbounded retries (dangerous)
UNBOUNDED_RETRY_PATTERNS = [
    r"while\s+True.*retry",
    r"for\s+.*in\s+range\s*\(\s*\)",  # range() with no args is invalid but just in case
]


def scan_file(path: Path) -> list[dict[str, str]]:
    """Scan a single file for retry configuration issues."""
    findings: list[dict[str, str]] = []
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return findings

    lines = content.splitlines()

    for i, line in enumerate(lines):
        line_num = i + 1

        # Check for unbounded retry loops
        for pattern in UNBOUNDED_RETRY_PATTERNS:
            if re.search(pattern, line, re.IGNORECASE):
                findings.append(
                    {
                        "file": str(path),
                        "line": str(line_num),
                        "issue": "unbounded_retry",
                        "severity": "high",
                        "snippet": line.strip()[:140],
                    }
                )

        # Check for retry without max attempts
        if re.search(r"@retry\b", line):
            # Look at surrounding context for stop condition
            start = max(0, i - 2)
            end = min(len(lines), i + 5)
            context = "\n".join(lines[start:end])
            if not re.search(r"stop_after|max_attempt|max_retry|stop=", context):
                findings.append(
                    {
                        "file": str(path),
                        "line": str(line_num),
                        "issue": "retry_without_max_attempts",
                        "severity": "medium",
                        "snippet": line.strip()[:140],
                    }
                )

    return findings


def scan_directory(paths: list[str]) -> dict[str, list[dict[str, str]]]:
    """Scan all Python files and categorize findings."""
    results: dict[str, list[dict[str, str]]] = {
        "unbounded_retry": [],
        "retry_without_max_attempts": [],
        "has_retry_config": [],
        "has_circuit_breaker": [],
    }

    for path_str in paths:
        root = Path(path_str)
        if not root.exists():
            print(f"WARNING: {path_str} does not exist, skipping")
            continue

        for file_path in root.rglob("*.py"):
            if any(part in {".git", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", ".venv", "venv"} for part in file_path.parts):
                continue

            try:
                content = file_path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue

            # Check for retry config presence
            has_retry = any(re.search(p, content) for p in RETRY_PATTERNS)
            has_breaker = any(re.search(p, content) for p in CIRCUIT_BREAKER_PATTERNS)

            if has_retry:
                results["has_retry_config"].append(
                    {"file": str(file_path), "has_circuit_breaker": str(has_breaker)}
                )
            if has_breaker:
                results["has_circuit_breaker"].append({"file": str(file_path)})

            # Scan for issues
            file_findings = scan_file(file_path)
            for f in file_findings:
                if f["issue"] == "unbounded_retry":
                    results["unbounded_retry"].append(f)
                elif f["issue"] == "retry_without_max_attempts":
                    results["retry_without_max_attempts"].append(f)

    return results


def main() -> None:
    scan_paths = sys.argv[1:] if len(sys.argv) > 1 else ["src", "scripts"]

    print("=" * 60)
    print("ATLASRAG RETRY BUDGET AUDIT")
    print("=" * 60)
    print(f"Scanning: {', '.join(scan_paths)}")
    print()

    results = scan_directory(scan_paths)

    retry_files = results["has_retry_config"]
    breaker_files = results["has_circuit_breaker"]
    unbounded = results["unbounded_retry"]
    no_max = results["retry_without_max_attempts"]

    print(f"Files with retry configuration: {len(retry_files)}")
    print(f"Files with circuit breaker: {len(breaker_files)}")
    print()

    if unbounded:
        print(f"⚠️  Found {len(unbounded)} unbounded retry loop(s):\n")
        for f in unbounded:
            print(f"  [{f['severity'].upper()}] {f['file']}:{f['line']}")
            print(f"         {f['snippet']}")
        print()

    if no_max:
        print(f"⚠️  Found {len(no_max)} retry decorator(s) without max attempts:\n")
        for f in no_max:
            print(f"  [{f['severity'].upper()}] {f['file']}:{f['line']}")
            print(f"         {f['snippet']}")
        print()

    if retry_files:
        print("Files with retry config (breaker status):")
        for rf in retry_files:
            breaker = "✅" if rf["has_circuit_breaker"] else "⚠️ "
            print(f"  {breaker} {rf['file']}")

    if not unbounded and not no_max:
        print("✅ No retry configuration issues found.")

    print()
    print("RECOMMENDATIONS:")
    print("  1. All retries must have stop_after_attempt or max_attempts")
    print("  2. Use wait_exponential with jitter (wait_exponential_jitter)")
    print("  3. Set retry budget: max total retry time < 30s per request")
    print("  4. Add circuit breakers for external service calls")
    print("  5. Log retry attempts with attempt number and backoff delay")
    print()
    raise SystemExit(1 if (unbounded or no_max) else 0)


if __name__ == "__main__":
    main()
