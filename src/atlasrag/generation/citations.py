"""Citation verification.

Parses [n] citation markers from generated answers, verifies each cited
ID exists in the context set, strips or flags invalid ones, and returns
structured citation objects.
"""

from __future__ import annotations

import re
from typing import Any

CITATION_PATTERN = re.compile(r"\[(\d+)\]")


def extract_citations(text: str) -> list[int]:
    """Extract citation IDs from answer text.

    Args:
        text: Generated answer text.

    Returns:
        List of citation IDs found (deduplicated, preserving order).
    """
    found: list[int] = []
    seen: set[int] = set()
    for match in CITATION_PATTERN.finditer(text):
        cid = int(match.group(1))
        if cid not in seen:
            seen.add(cid)
            found.append(cid)
    return found


def verify_citations(
    answer_text: str,
    available_citations: list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]], list[int]]:
    """Verify citations in answer text against available citations.

    Args:
        answer_text: Generated answer with [n] markers.
        available_citations: List of citation dicts with 'id' keys.

    Returns:
        (cleaned_text, valid_citations, invalid_ids)
        - cleaned_text: answer with invalid citations removed
        - valid_citations: citation dicts that were referenced and valid
        - invalid_ids: citation IDs referenced but not available
    """
    available_ids = {c["id"] for c in available_citations}
    referenced = extract_citations(answer_text)

    valid_ids: list[int] = []
    invalid_ids: list[int] = []

    for cid in referenced:
        if cid in available_ids:
            valid_ids.append(cid)
        else:
            invalid_ids.append(cid)

    # Remove invalid citation markers from text
    cleaned_text = answer_text
    for inv_id in invalid_ids:
        cleaned_text = cleaned_text.replace(f"[{inv_id}]", "")

    valid_citations = [c for c in available_citations if c["id"] in valid_ids]

    return cleaned_text, valid_citations, invalid_ids


def format_citations(citations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Format citations for API response.

    Args:
        citations: Citation dicts.

    Returns:
        Formatted citation list with consistent keys.
    """
    formatted = []
    for c in citations:
        formatted.append({
            "id": c["id"],
            "chunk_id": c.get("chunk_id"),
            "document_id": c.get("document_id"),
            "document_title": c.get("document_title"),
            "section_path": c.get("section_path"),
            "page": c.get("page"),
            "text_snippet": c.get("text_snippet", ""),
        })
    return formatted
