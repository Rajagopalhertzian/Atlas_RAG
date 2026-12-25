"""Parser router with quality thresholds for multimodal ingestion.

Routes documents to the appropriate parser based on MIME type and content,
with quality threshold checks to ensure parse results meet minimum standards.
Supports multi-tenant isolation by carrying tenant_id through the parse context.
"""

from __future__ import annotations

from typing import Any

from atlasrag.core.interfaces import DocumentParser
from atlasrag.core.models import ParsedDocument


class ParseQualityResult:
    """Result of parse quality assessment."""

    def __init__(
        self,
        passed: bool,
        confidence: float,
        issues: list[str],
        recommended_parser: str | None = None,
        tenant_id: str | None = None,
    ) -> None:
        self.passed = passed
        self.confidence = confidence
        self.issues = list(issues)
        self.recommended_parser = recommended_parser
        self.tenant_id = tenant_id

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dict for logging/reporting."""
        return {
            "passed": self.passed,
            "confidence": self.confidence,
            "issues": self.issues,
            "recommended_parser": self.recommended_parser,
            "tenant_id": self.tenant_id,
        }


class ParserRouter:
    """Routes documents to parsers with quality threshold enforcement.

    Evaluates parser support by MIME type, parses the document, then assesses
    the quality of the parse result against configured thresholds.

    Multi-tenancy: tenant_id is carried through for audit logging and
    quarantine decisions but does not affect parser selection logic.
    """

    def __init__(
        self,
        parsers: list[DocumentParser],
        min_confidence: float = 0.5,
        min_text_length: int = 10,
    ) -> None:
        self.parsers = list(parsers)
        self.min_confidence = min_confidence
        self.min_text_length = min_text_length

    def select_parser(self, mime: str, meta: dict[str, Any]) -> DocumentParser | None:
        """Select the first parser that supports the given MIME type.

        Args:
            mime: MIME type of the document.
            meta: Additional metadata (may include tenant_id).

        Returns:
            A matching DocumentParser, or None if none supports the MIME.
        """
        for parser in self.parsers:
            if parser.supports(mime, meta):
                return parser
        return None

    def assess_quality(
        self,
        parsed: ParsedDocument,
        mime: str,
        tenant_id: str | None = None,
    ) -> ParseQualityResult:
        """Assess the quality of a parse result.

        Checks:
        - Parse confidence meets minimum threshold
        - Total text content meets minimum length
        - No empty blocks (unless they are structural like tables/images)

        Args:
            parsed: The ParsedDocument to assess.
            mime: MIME type of the source document.
            tenant_id: Optional tenant ID for audit context.

        Returns:
            ParseQualityResult with pass/fail and issues.
        """
        issues: list[str] = []

        if parsed.parse_confidence < self.min_confidence:
            issues.append(
                f"Parse confidence {parsed.parse_confidence:.2f} "
                f"below minimum {self.min_confidence}"
            )

        total_text = sum(len(b.text) for b in parsed.blocks)
        if total_text < self.min_text_length:
            issues.append(
                f"Total text length {total_text} below minimum {self.min_text_length}"
            )

        empty_blocks = [b for b in parsed.blocks if not b.text.strip()]
        if empty_blocks:
            issues.append(f"{len(empty_blocks)} empty blocks detected")

        passed = len(issues) == 0
        recommended_parser = None

        if not passed:
            # Suggest an alternative parser if available
            for parser in self.parsers:
                if parser is not None and parser.supports(mime, {}):
                    recommended_parser = parser.__class__.__name__
                    break

        return ParseQualityResult(
            passed=passed,
            confidence=parsed.parse_confidence,
            issues=issues,
            recommended_parser=recommended_parser,
            tenant_id=tenant_id,
        )

    async def route_and_parse(
        self,
        blob: bytes,
        mime: str,
        meta: dict[str, Any] | None = None,
        tenant_id: str | None = None,
    ) -> tuple[ParsedDocument | None, ParseQualityResult | None, DocumentParser | None]:
        """Select parser, parse, and assess quality.

        Args:
            blob: Raw document bytes.
            mime: MIME type of the document.
            meta: Additional metadata (may include tenant_id).
            tenant_id: Tenant ID for multi-tenant isolation and audit logging.

        Returns:
            Tuple of (parsed_document, quality_result, parser_used).
            If no parser supports the MIME type, returns (None, quality_result, None)
            with quality_result.passed = False.
        """
        meta = meta or {}
        if tenant_id:
            meta["tenant_id"] = tenant_id

        parser = self.select_parser(mime, meta)
        if parser is None:
            return None, ParseQualityResult(
                passed=False,
                confidence=0.0,
                issues=[f"No parser supports MIME type: {mime}"],
                tenant_id=tenant_id,
            ), None

        try:
            parsed = await parser.parse(blob, meta)
        except Exception as exc:  # noqa: BLE001
            return None, ParseQualityResult(
                passed=False,
                confidence=0.0,
                issues=[f"Parser {parser.__class__.__name__} failed: {exc}"],
                tenant_id=tenant_id,
            ), parser

        quality = self.assess_quality(parsed, mime, tenant_id=tenant_id)
        return parsed, quality, parser
