#!/usr/bin/env python3
"""Timeout audit script for AtlasRAG reliability hardening.

Audits all outbound network calls, database queries, and external service
calls to ensure they have appropriate timeout configurations.

Exit codes:
  0 - All calls have timeouts
  1 - Calls missing timeouts found
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

# Patterns that indicate outbound calls without timeout
NETWORK_CALL_PATTERNS = [
    r"requests\.(get|post|put|delete|patch|head)\s*\(",
    r"httpx\.(get|post|put|delete|patch|head|request)\s*\(",
    r"aiohttp\.(ClientSession|request)\s*\(",
    r"urllib\.request\.urlopen\s*\(",
    r"http\.client\.(HTTPConnection|HTTPSConnection)\s*\(",
    r"boto3\.client\s*\(",
    r"botocore\.client\s*\(",
    r"psycopg\.(connect|async_connect)\s*\(",
    r"asyncpg\.connect\s*\(",
    r"sqlalchemy\.create_engine\s*\(",
    r"openai\.(ChatCompletion|completions|embeddings)\.create\s*\(",
    r"anthropic\.(Messages|Completions)\.create\s*\(",
    r"\.ainvoke\s*\(",  # LangChain/LangGraph invoke
    r"\.invoke\s*\(",
]

# Timeout-related keywords
TIMEOUT_KEYWORDS = [
    r"timeout",
    r"timeouts",
    r"connect_timeout",
    r"read_timeout",
    r"pool_timeout",
    r"statement_timeout",
]


def scan_file(path: Path) -> list[dict[str, str]]:
    """Scan a single file for network calls without timeouts."""
    findings: list[dict[str, str]] = []
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return findings

    lines = content.splitlines()

    for i, line in enumerate(lines):
        line_num = i + 1

        # Check if this line contains a network call
        is_network_call = any(re.search(p, line) for p in NETWORK_CALL_PATTERNS)
        if not is_network_call:
            continue

        # Check surrounding context (5 lines before and after) for timeout
        start = max(0, i - 5)
        end = min(len(lines), i + 6)
        context = "\n".join(lines[start:end])

        has_timeout = any(re.search(p, context, re.IGNORECASE) for p in TIMEOUT_KEYWORDS)

        if not has_timeout:
            # Determine call type
            call_type = "unknown"
            for p in NETWORK_CALL_PATTERNS:
                m = re.search(p, line)
                if m:
                    call_type = m.group(0).split("(")[0]
                    break

            findings.append(
                {
                    "file": str(path),
                    "line": str(line_num),
                    "call": call_type,
                    "snippet": line.strip()[:140],
                }
            )

    return findings


def scan_directory(paths: list[str]) -> list[dict[str, str]]:
    """Scan all Python files in the given directories."""
    all_findings: list[dict[str, str]] = []

    for path_str in paths:
        root = Path(path_str)
        if not root.exists():
            print(f"WARNING: {path_str} does not exist, skipping")
            continue

        for file_path in root.rglob("*.py"):
            if any(part in {".git", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", ".venv", "venv"} for part in file_path.parts):
                continue

            findings = scan_file(file_path)
            all_findings.extend(findings)

    return all_findings


def main() -> None:
    scan_paths = sys.argv[1:] if len(sys.argv) > 1 else ["src", "scripts"]

    print("=" * 60)
    print("ATLASRAG TIMEOUT AUDIT")
    print("=" * 60)
    print(f"Scanning: {', '.join(scan_paths)}")
    print()

    findings = scan_directory(scan_paths)

    if findings:
        print(f"⚠️  Found {len(findings)} network call(s) without explicit timeout:\n")
        for f in findings:
            print(f"  [{f['call']}] {f['file']}:{f['line']}")
            print(f"         {f['snippet']}")
        print()
        print("RECOMMENDATIONS:")
        print("  1. Add timeout= parameter to all requests/httpx/aiohttp calls")
        print("  2. Set connect_timeout and read_timeout for database connections")
        print("  3. Configure botocore Config(read_timeout=..., connect_timeout=...)")
        print("  4. Use asyncio.wait_for() for LangChain/LangGraph invoke calls")
        print("  5. Default timeouts: connect=5s, read=30s (configurable per environment)")
        print()
        raise SystemExit(1)

    print("✅ All network calls have explicit timeout configuration.")
    raise SystemExit(0)


if __name__ == "__main__":
    main()
