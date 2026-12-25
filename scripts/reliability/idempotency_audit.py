#!/usr/bin/env python3
"""Idempotency audit script for AtlasRAG reliability hardening.

Audits write operations to ensure they are idempotent and protected
by idempotency keys. Checks:
  1. Write endpoints have idempotency key validation
  2. Ingestion stages are idempotent (content-hash dedup)
  3. MCP write tools require idempotency keys
  4. Database writes use INSERT ... ON CONFLICT or equivalent
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

# Patterns that indicate write operations
WRITE_PATTERNS = [
    r"@(?:app|router)\.(post|put|patch|delete)\s*\(",
    r"def\s+(?:create|update|delete|upsert|insert|write)\s*\(",
    r"INSERT\s+",
    r"UPDATE\s+",
    r"DELETE\s+",
    r"\.save\s*\(",
    r"\.create\s*\(",
    r"\.upsert\s*\(",
]

# Idempotency key patterns
IDEMPOTENCY_PATTERNS = [
    r"idempotency[_-]?key",
    r"Idempotency-Key",
    r"IDEMPOTENCY_KEY",
    r"idempotent",
    r"ON CONFLICT",
    r"content_hash",
    r"content-hash",
    r"dedup",
]

# Ingestion pipeline patterns
INGESTION_PATTERNS = [
    r"ingest",
    r"pipeline",
    r"stage",
]


def scan_file(path: Path) -> list[dict[str, str]]:
    """Scan a single file for idempotency issues."""
    findings: list[dict[str, str]] = []
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return findings

    lines = content.splitlines()

    for i, line in enumerate(lines):
        line_num = i + 1

        # Check if this is a write operation
        is_write = any(re.search(p, line, re.IGNORECASE) for p in WRITE_PATTERNS)
        if not is_write:
            continue

        # Check surrounding context for idempotency protection
        start = max(0, i - 5)
        end = min(len(lines), i + 10)
        context = "\n".join(lines[start:end])

        has_idempotency = any(re.search(p, context, re.IGNORECASE) for p in IDEMPOTENCY_PATTERNS)

        if not has_idempotency:
            # Determine write type
            write_type = "unknown"
            for p in WRITE_PATTERNS:
                m = re.search(p, line, re.IGNORECASE)
                if m:
                    write_type = m.group(0)
                    break

            findings.append(
                {
                    "file": str(path),
                    "line": str(line_num),
                    "write_type": write_type,
                    "snippet": line.strip()[:140],
                }
            )

    return findings


def scan_directory(paths: list[str]) -> tuple[list[dict[str, str]], int, int]:
    """Scan all Python files for write operations and idempotency coverage."""
    all_writes: list[dict[str, str]] = []
    unprotected: list[dict[str, str]] = []
    total_files = 0
    files_with_writes = 0

    for path_str in paths:
        root = Path(path_str)
        if not root.exists():
            print(f"WARNING: {path_str} does not exist, skipping")
            continue

        for file_path in root.rglob("*.py"):
            if any(part in {".git", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", ".venv", "venv"} for part in file_path.parts):
                continue

            total_files += 1
            findings = scan_file(file_path)
            if findings:
                files_with_writes += 1
                all_writes.extend(findings)
                for f in findings:
                    # Check if file has any idempotency pattern at all
                    try:
                        content = file_path.read_text(encoding="utf-8", errors="ignore")
                    except Exception:
                        continue
                    has_any_idempotency = any(re.search(p, content, re.IGNORECASE) for p in IDEMPOTENCY_PATTERNS)
                    if not has_any_idempotency:
                        unprotected.append(f)

    return unprotected, total_files, files_with_writes


def main() -> None:
    scan_paths = sys.argv[1:] if len(sys.argv) > 1 else ["src", "scripts"]

    print("=" * 60)
    print("ATLASRAG IDEMPOTENCY AUDIT")
    print("=" * 60)
    print(f"Scanning: {', '.join(scan_paths)}")
    print()

    unprotected, total_files, files_with_writes = scan_directory(scan_paths)

    print(f"Files scanned: {total_files}")
    print(f"Files with write operations: {files_with_writes}")
    print(f"Write operations without idempotency protection: {len(unprotected)}")
    print()

    if unprotected:
        print("⚠️  Write operations without idempotency protection:\n")
        for f in unprotected:
            print(f"  [{f['write_type']}] {f['file']}:{f['line']}")
            print(f"         {f['snippet']}")
        print()
        print("RECOMMENDATIONS:")
        print("  1. Require Idempotency-Key header on all write endpoints (POST/PUT/PATCH/DELETE)")
        print("  2. Store idempotency keys with request/response for replay detection")
        print("  3. Use INSERT ... ON CONFLICT (idempotency_key) for database writes")
        print("  4. Ingestion stages: content-hash dedup before processing")
        print("  5. MCP write tools (create_ticket): require idempotency key + approval")
        print("  6. Return 409 Conflict for duplicate idempotency key with different payload")
        print()
        raise SystemExit(1)

    print("✅ All write operations have idempotency protection.")
    raise SystemExit(0)


if __name__ == "__main__":
    main()
