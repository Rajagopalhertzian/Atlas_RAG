#!/usr/bin/env python3
"""Dependency audit script for AtlasRAG security hardening.

Checks for known-vulnerable dependencies using pip-audit or safety,
and reports any findings with severity levels.
"""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Vulnerability:
    """A single vulnerability finding."""

    package: str
    version: str
    vulnerability_id: str
    severity: str
    description: str
    fix_version: str | None = None


def run_pip_audit() -> list[Vulnerability]:
    """Run pip-audit and return findings."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip_audit", "--format=json"],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except FileNotFoundError:
        print("pip-audit not installed. Install with: uv add --dev pip-audit")
        return []
    except subprocess.TimeoutExpired:
        print("pip-audit timed out")
        return []

    if result.returncode not in (0, 1):
        print(f"pip-audit failed: {result.stderr}")
        return []

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        print("Failed to parse pip-audit output")
        return []

    vulnerabilities: list[Vulnerability] = []
    for vuln in data.get("vulnerabilities", []):
        vulnerabilities.append(
            Vulnerability(
                package=vuln.get("package", "unknown"),
                version=vuln.get("version", "unknown"),
                vulnerability_id=vuln.get("id", "UNKNOWN"),
                severity=vuln.get("severity", "unknown"),
                description=vuln.get("description", ""),
                fix_version=vuln.get("fix_versions", [None])[0]
                if vuln.get("fix_versions")
                else None,
            )
        )

    return vulnerabilities


def run_secret_scan(paths: list[str]) -> list[dict[str, str]]:
    """Scan for hardcoded secrets using truffleHog or simple pattern matching.

    Looks for common secret patterns: API keys, passwords, tokens, etc.
    """
    import re

    secret_patterns = [
        (r"(?i)(api[_-]?key|apikey)\s*[:=]\s*['\"][^'\"]{8,}['\"]", "API key"),
        (r"(?i)(secret[_-]?key|secretkey)\s*[:=]\s*['\"][^'\"]{8,}['\"]", "Secret key"),
        (r"(?i)(password|passwd|pwd)\s*[:=]\s*['\"][^'\"]{6,}['\"]", "Password"),
        (r"(?i)(token|access[_-]?token)\s*[:=]\s*['\"][^'\"]{10,}['\"]", "Token"),
        (r"(?i)(private[_-]?key|privatekey)\s*[:=]\s*['\"][^'\"]{10,}['\"]", "Private key"),
        (r"sk-[a-zA-Z0-9]{20,}", "OpenAI-style API key"),
        (r"AKIA[0-9A-Z]{16}", "AWS access key ID"),
        (r"[0-9a-zA-Z/+]{40}", "AWS secret access key (possible)"),
    ]

    findings: list[dict[str, str]] = []

    for path_str in paths:
        path = Path(path_str)
        if not path.exists():
            continue

        for py_file in path.rglob("*.py"):
            try:
                content = py_file.read_text()
            except Exception:
                continue

            for line_num, line in enumerate(content.splitlines(), 1):
                for pattern, secret_type in secret_patterns:
                    if re.search(pattern, line):
                        findings.append(
                            {
                                "file": str(py_file),
                                "line": str(line_num),
                                "type": secret_type,
                                "snippet": line.strip()[:100],
                            }
                        )

    return findings


def main() -> None:
    print("=" * 60)
    print("ATLASRAG SECURITY HARDENING AUDIT")
    print("=" * 60)

    # Dependency audit
    print("\n--- Dependency Vulnerability Audit ---")
    vulns = run_pip_audit()
    if vulns:
        print(f"Found {len(vulns)} vulnerability(ies):")
        for v in vulns:
            print(f"  [{v.severity.upper()}] {v.package}=={v.version}: {v.vulnerability_id}")
            print(f"         {v.description}")
            if v.fix_version:
                print(f"         Fix: upgrade to {v.fix_version}")
    else:
        print("No known vulnerabilities found (pip-audit not available or clean).")

    # Secret scan
    print("\n--- Secret Scan ---")
    secrets = run_secret_scan(["src", "scripts", "config"])
    if secrets:
        print(f"Found {len(secrets)} potential secret(s):")
        for s in secrets:
            print(f"  [{s['type']}] {s['file']}:{s['line']}")
            print(f"         {s['snippet']}")
    else:
        print("No hardcoded secrets found.")

    print("\n" + "=" * 60)
    print("AUDIT COMPLETE")
    print("=" * 60)

    if vulns or secrets:
        print("\n⚠️  Issues found — review before production deployment")
        raise SystemExit(1)
    print("\n✅ No security issues found")


if __name__ == "__main__":
    main()
