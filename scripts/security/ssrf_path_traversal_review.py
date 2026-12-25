#!/usr/bin/env python3
"""SSRF and path traversal review script for AtlasRAG security hardening.

Reviews source code for potential SSRF (Server-Side Request Forgery)
and path traversal vulnerabilities. Identifies patterns where user-controlled
input could be used to make outbound network requests or access arbitrary
files on the filesystem.

Exit codes:
  0 - No issues found
  1 - Potential issues found (review required)
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

# SSRF patterns: user-controlled input reaching network calls
SSRF_PATTERNS: list[tuple[str, str]] = [
    (r"requests\.(get|post|put|delete|patch|head)\s*\(", "HTTP request via requests library"),
    (r"urllib\.(request|parse)\.(urlopen|quote)\s*\(", "HTTP request via urllib"),
    (r"httpx\.(get|post|put|delete|patch|head|request)\s*\(", "HTTP request via httpx"),
    (r"aiohttp\.(ClientSession|request)\s*\(", "HTTP request via aiohttp"),
    (r"http\.client\.(HTTPConnection|HTTPSConnection)\s*\(", "HTTP connection via http.client"),
    (r"(?i)url\s*[:=]\s*['\"].*\{.*\}.*['\"]", "URL constructed from string interpolation"),
    (r"(?i)endpoint\s*[:=]\s*['\"].*\{.*\}.*['\"]", "Endpoint constructed from string interpolation"),
    (r"(?i)base_url\s*[:=]\s*['\"].*\{.*\}.*['\"]", "Base URL constructed from string interpolation"),
]

# Path traversal patterns: user-controlled input reaching file operations
PATH_TRAVERSAL_PATTERNS: list[tuple[str, str]] = [
    (r"open\s*\(\s*.*\+.*\)", "File open with string concatenation"),
    (r"open\s*\(\s*.*\.format\s*\(", "File open with .format()"),
    (r"open\s*\(\s*.*f[\"'].*\{.*\}.*[\"']", "File open with f-string"),
    (r"Path\s*\(\s*.*\+.*\)", "Path construction with concatenation"),
    (r"os\.path\.join\s*\(\s*.*\+.*\)", "os.path.join with concatenation"),
    (r"(?i)file_path\s*[:=]\s*['\"].*\{.*\}.*['\"]", "File path from string interpolation"),
    (r"(?i)filename\s*[:=]\s*['\"].*\{.*\}.*['\"]", "Filename from string interpolation"),
    (r"\.\./", "Parent directory reference (.. /)"),
    (r"os\.environ\s*\[.*\]", "Environment variable used directly (could be path)"),
]

# Sanitization patterns that mitigate the risk
SANITIZATION_PATTERNS: list[str] = [
    r"urllib\.parse\.quote",
    r"urllib\.parse\.urlencode",
    r"os\.path\.basename",
    r"os\.path\.normpath",
    r"Path\(.*\)\.name",
    r"secure_filename",
    r"validate_",
    r"sanitize_",
    r"allowlist",
    r"allow_list",
    r"whitelist",
]


def is_sanitized(line: str, context_lines: list[str]) -> bool:
    """Check if surrounding lines contain sanitization logic."""
    all_text = "\n".join(context_lines + [line])
    return any(re.search(p, all_text) for p in SANITIZATION_PATTERNS)


def scan_file(path: Path) -> list[dict[str, str]]:
    """Scan a single file for SSRF and path traversal patterns."""
    findings: list[dict[str, str]] = []
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return findings

    lines = content.splitlines()

    for i, line in enumerate(lines):
        line_num = i + 1
        # Get surrounding context for sanitization check
        start = max(0, i - 3)
        end = min(len(lines), i + 4)
        context = lines[start:end]

        for pattern, description in SSRF_PATTERNS:
            if re.search(pattern, line):
                if is_sanitized(line, context):
                    continue
                findings.append(
                    {
                        "file": str(path),
                        "line": str(line_num),
                        "category": "SSRF",
                        "type": description,
                        "snippet": line.strip()[:140],
                    }
                )

        for pattern, description in PATH_TRAVERSAL_PATTERNS:
            if re.search(pattern, line):
                if is_sanitized(line, context):
                    continue
                findings.append(
                    {
                        "file": str(path),
                        "line": str(line_num),
                        "category": "PATH TRAVERSAL",
                        "type": description,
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
    print("ATLASRAG SSRF & PATH TRAVERSAL REVIEW")
    print("=" * 60)
    print(f"Scanning: {', '.join(scan_paths)}")
    print()

    findings = scan_directory(scan_paths)

    ssrf_findings = [f for f in findings if f["category"] == "SSRF"]
    traversal_findings = [f for f in findings if f["category"] == "PATH TRAVERSAL"]

    if ssrf_findings:
        print(f"⚠️  Found {len(ssrf_findings)} potential SSRF issue(s):\n")
        for f in ssrf_findings:
            print(f"  [{f['type']}] {f['file']}:{f['line']}")
            print(f"         {f['snippet']}")
        print()

    if traversal_findings:
        print(f"⚠️  Found {len(traversal_findings)} potential path traversal issue(s):\n")
        for f in traversal_findings:
            print(f"  [{f['type']}] {f['file']}:{f['line']}")
            print(f"         {f['snippet']}")
        print()

    if not findings:
        print("✅ No SSRF or path traversal issues found.")
        raise SystemExit(0)

    print("RECOMMENDATIONS:")
    print("  SSRF: Validate URLs against an allowlist of allowed hosts/domains")
    print("        Use urllib.parse.quote() for user-controlled URL components")
    print("        Block internal/private IP ranges (10.x, 172.16-31.x, 192.168.x, 127.x)")
    print("  Path Traversal: Use os.path.basename() on user-controlled filenames")
    print("                  Use Path.resolve() and check parent directory")
    print("                  Implement allowlist for allowed file paths")
    print()
    raise SystemExit(1)


if __name__ == "__main__":
    main()
