#!/usr/bin/env python3
"""Secret scan script for AtlasRAG security hardening.

Scans source code for hardcoded secrets, API keys, tokens, passwords,
and other sensitive credentials that should not be committed to git.

Exit codes:
  0 - No secrets found
  1 - Secrets found (review required)
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

# Patterns that indicate potential secrets
SECRET_PATTERNS: list[tuple[str, str]] = [
    (r"(?i)(api[_-]?key|apikey)\s*[:=]\s*['\"][^'\"]{8,}['\"]", "API key"),
    (r"(?i)(secret[_-]?key|secretkey)\s*[:=]\s*['\"][^'\"]{8,}['\"]", "Secret key"),
    (r"(?i)(password|passwd|pwd)\s*[:=]\s*['\"][^'\"]{6,}['\"]", "Password"),
    (r"(?i)(token|access[_-]?token)\s*[:=]\s*['\"][^'\"]{10,}['\"]", "Token"),
    (r"(?i)(private[_-]?key|privatekey)\s*[:=]\s*['\"][^'\"]{10,}['\"]", "Private key"),
    (r"sk-[a-zA-Z0-9]{20,}", "OpenAI-style API key"),
    (r"AKIA[0-9A-Z]{16}", "AWS access key ID"),
    (r"(?i)(github[_-]?token|ghp_[a-zA-Z0-9]{36})", "GitHub token"),
    (r"(?i)(slack[_-]?token|xox[bap]-[a-zA-Z0-9-]{10,})", "Slack token"),
    (r"(?i)(database[_-]?url|db[_-]?url|connection[_-]?string)\s*[:=]\s*['\"].+['\"]", "Database connection string"),
    (r"(?i)(jwt[_-]?secret|jwt[_-]?signing[_-]?key)\s*[:=]\s*['\"][^'\"]{8,}['\"]", "JWT secret"),
]

# File extensions to scan
SCAN_EXTENSIONS = {".py", ".yaml", ".yml", ".json", ".toml", ".env", ".tf", ".tfvars", ".cfg", ".ini"}

# Directories to skip
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", "node_modules", ".venv", "venv"}

# Known safe patterns (false positive allowlist)
SAFE_PATTERNS = [
    r"example\.com",
    r"your-[a-z-]+-here",
    r"changeme",
    r"placeholder",
    r"TODO",
    r"FIXME",
    r"sk_test_[0-9a-zA-Z]{20,}",  # Stripe test keys are safe in tests
]


def is_safe(line: str) -> bool:
    """Check if a line matches a known safe (false-positive) pattern."""
    return any(re.search(p, line, re.IGNORECASE) for p in SAFE_PATTERNS)


def scan_file(path: Path) -> list[dict[str, str]]:
    """Scan a single file for hardcoded secrets."""
    findings: list[dict[str, str]] = []
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return findings

    for line_num, line in enumerate(content.splitlines(), 1):
        # Skip comments-only lines for some patterns but still check
        for pattern, secret_type in SECRET_PATTERNS:
            if re.search(pattern, line):
                if is_safe(line):
                    continue
                findings.append(
                    {
                        "file": str(path),
                        "line": str(line_num),
                        "type": secret_type,
                        "snippet": line.strip()[:120],
                    }
                )

    return findings


def scan_directory(paths: list[str]) -> list[dict[str, str]]:
    """Scan all files in the given directories for secrets."""
    all_findings: list[dict[str, str]] = []

    for path_str in paths:
        root = Path(path_str)
        if not root.exists():
            print(f"WARNING: {path_str} does not exist, skipping")
            continue

        for file_path in root.rglob("*"):
            if not file_path.is_file():
                continue
            # Skip directories
            if any(part in SKIP_DIRS for part in file_path.parts):
                continue
            # Skip by extension
            if file_path.suffix.lower() not in SCAN_EXTENSIONS:
                continue
            # Skip .env.example and similar template files
            if ".example" in file_path.name or file_path.name.endswith(".sample"):
                continue

            findings = scan_file(file_path)
            all_findings.extend(findings)

    return all_findings


def main() -> None:
    scan_paths = sys.argv[1:] if len(sys.argv) > 1 else ["src", "scripts", "config"]

    print("=" * 60)
    print("ATLASRAG SECRET SCAN")
    print("=" * 60)
    print(f"Scanning: {', '.join(scan_paths)}")
    print()

    findings = scan_directory(scan_paths)

    if findings:
        print(f"⚠️  Found {len(findings)} potential secret(s):\n")
        for f in findings:
            print(f"  [{f['type']}] {f['file']}:{f['line']}")
            print(f"         {f['snippet']}")
        print()
        print("RECOMMENDATIONS:")
        print("  1. Move secrets to environment variables or a secrets manager")
        print("  2. Use .env files (gitignored) for local development")
        print("  3. Use AWS Secrets Manager / HashiCorp Vault in production")
        print("  4. Add false positives to SAFE_PATTERNS in this script")
        print()
        raise SystemExit(1)
    print("✅ No hardcoded secrets found.")
    raise SystemExit(0)


if __name__ == "__main__":
    main()
