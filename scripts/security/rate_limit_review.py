#!/usr/bin/env python3
"""Rate-limit review script for AtlasRAG security hardening.

Reviews the API layer and middleware for rate-limiting coverage,
identifying endpoints that may be missing rate limits or have
insufficient configuration.

Exit codes:
  0 - All endpoints have rate limiting
  1 - Endpoints missing rate limiting found
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

# Patterns that indicate route/endpoint definitions
ROUTE_PATTERNS = [
    r"@(?:app|router)\.(get|post|put|delete|patch|head)\s*\(\s*['\"]([^'\"]+)['\"]",
    r"@(?:app|router)\.(get|post|put|delete|patch|head)\s*\(\s*['\"]([^'\"]+)['\"].*",
    r"def\s+(\w+)\s*\(.*request.*\):",
]

# Patterns that indicate rate limiting is present
RATE_LIMIT_PATTERNS = [
    r"rate.?limit",
    r"RATE_LIMIT",
    r"limiter",
    r"slowapi",
    r"limiting",
    r"throttle",
    r"Depends\(.*rate.*\)",
    r"Depends\(.*limit.*\)",
]

# Endpoints that typically should NOT be rate-limited (health checks, etc.)
EXEMPT_ENDPOINTS = {"/healthz", "/readyz", "/metrics", "/docs", "/openapi.json"}


def find_endpoints(path: Path) -> list[dict[str, str]]:
    """Find all route definitions in a Python file."""
    endpoints: list[dict[str, str]] = []
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return endpoints

    lines = content.splitlines()

    for i, line in enumerate(lines):
        for pattern in ROUTE_PATTERNS:
            match = re.search(pattern, line)
            if match:
                method = match.group(1).upper()
                path_str = match.group(2) if len(match.groups()) >= 2 else match.group(1)
                endpoints.append(
                    {
                        "file": str(path),
                        "line": str(i + 1),
                        "method": method,
                        "path": path_str,
                    }
                )

    return endpoints


def has_rate_limit(path: Path, endpoint_line: int) -> bool:
    """Check if rate limiting is present near the endpoint definition."""
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return False

    lines = content.splitlines()
    start = max(0, endpoint_line - 5)
    end = min(len(lines), endpoint_line + 10)
    context = "\n".join(lines[start:end])

    return any(re.search(p, context, re.IGNORECASE) for p in RATE_LIMIT_PATTERNS)


def scan_directory(paths: list[str]) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Scan all Python files for endpoints and rate-limit coverage."""
    all_endpoints: list[dict[str, str]] = []
    unprotected: list[dict[str, str]] = []

    for path_str in paths:
        root = Path(path_str)
        if not root.exists():
            print(f"WARNING: {path_str} does not exist, skipping")
            continue

        for file_path in root.rglob("*.py"):
            if any(part in {".git", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", ".venv", "venv"} for part in file_path.parts):
                continue

            endpoints = find_endpoints(file_path)
            for ep in endpoints:
                all_endpoints.append(ep)
                if ep["path"] in EXEMPT_ENDPOINTS:
                    continue
                if not has_rate_limit(file_path, int(ep["line"])):
                    unprotected.append(ep)

    return all_endpoints, unprotected


def main() -> None:
    scan_paths = sys.argv[1:] if len(sys.argv) > 1 else ["src/atlasrag/api"]

    print("=" * 60)
    print("ATLASRAG RATE-LIMIT REVIEW")
    print("=" * 60)
    print(f"Scanning: {', '.join(scan_paths)}")
    print()

    all_endpoints, unprotected = scan_directory(scan_paths)

    print(f"Total endpoints found: {len(all_endpoints)}")
    print(f"Endpoints without rate limiting: {len(unprotected)}")
    print()

    if unprotected:
        print("⚠️  Endpoints missing rate limiting:\n")
        for ep in unprotected:
            print(f"  {ep['method']} {ep['path']}  ({ep['file']}:{ep['line']})")
        print()
        print("RECOMMENDATIONS:")
        print("  1. Add rate limiting middleware (e.g., slowapi, flask-limiter)")
        print("  2. Apply per-endpoint rate limits based on sensitivity:")
        print("     - Read endpoints: 100 req/min per tenant")
        print("     - Write endpoints: 30 req/min per tenant")
        print("     - Auth endpoints: 10 req/min per IP")
        print("  3. Use tenant_id from JWT for rate-limit keying (multi-tenant aware)")
        print("  4. Return 429 Too Many Requests with Retry-After header")
        print()
        raise SystemExit(1)

    print("✅ All endpoints have rate limiting coverage.")
    raise SystemExit(0)


if __name__ == "__main__":
    main()
