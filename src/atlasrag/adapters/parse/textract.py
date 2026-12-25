"""Amazon Textract parser adapter (stub).

Provides an async Textract flow: StartDocumentAnalysis -> poll for completion
-> parse results into ParsedDocument blocks.

This is a stub implementation: it does not call AWS Textract (no real AWS).
In production, wire this to the real boto3 Textract client behind an async
wrapper, with polling and exponential backoff.

Supported MIME types: application/pdf, image/png, image/jpeg, image/tiff.
"""

from __future__ import annotations

import asyncio
from typing import Any, Literal

from atlasrag.core.interfaces import DocumentParser
from atlasrag.core.models import ParsedBlock, ParsedDocument


class TextractParser(DocumentParser):
    """Parse documents via Amazon Textract (async analysis flow).

    Supported MIME types: application/pdf, image/png, image/jpeg, image/tiff.

    The parse method starts a Textract analysis job, polls for completion,
    and converts the Textract blocks (lines, tables, forms) into ParsedBlock
    entries.

    Multi-tenancy: tenant_id is carried through meta for audit logging but
    does not affect Textract API calls.
    """

    def __init__(
        self,
        textract_client: Any | None = None,  # noqa: ANN401
        supported_mimes: list[str] | None = None,
        poll_interval: float = 1.0,
        max_poll_attempts: int = 60,
    ) -> None:
        self._textract_client = textract_client
        self._supported_mimes = supported_mimes or [
            "application/pdf",
            "image/png",
            "image/jpeg",
            "image/tiff",
        ]
        self.poll_interval = poll_interval
        self.max_poll_attempts = max_poll_attempts

    @property
    def supported_mimes(self) -> list[str]:
        return list(self._supported_mimes)

    def supports(self, mime: str, meta: dict[str, Any]) -> bool:
        return mime in self._supported_mimes

    async def parse(self, blob: bytes, meta: dict[str, Any]) -> ParsedDocument:
        """Parse a document via Textract async analysis.

        Args:
            blob: Raw document bytes (PDF or image).
            meta: Metadata dict. May include 'textract_blocks' override for
                  testing, 'feature_types' list, 'tenant_id'.

        Returns:
            ParsedDocument with blocks for lines, tables, and forms.
        """
        # Allow injection of canned Textract blocks for testing
        canned_blocks = meta.get("textract_blocks")
        if canned_blocks is not None:
            blocks = self._convert_textract_blocks(canned_blocks)
        else:
            blocks = await self._run_textract_flow(blob, meta)

        confidence = sum(b.confidence for b in blocks) / len(blocks) if blocks else 0.0

        return ParsedDocument(
            blocks=blocks,
            metadata=meta,
            parser_used="textract",
            parse_confidence=confidence,
        )

    async def _run_textract_flow(
        self, blob: bytes, meta: dict[str, Any]
    ) -> list[ParsedBlock]:
        """Run the async Textract analysis flow (stub).

        In production this would:
        1. Upload document to S3
        2. Call StartDocumentAnalysis
        3. Poll GetDocumentAnalysis until SUCCEEDED/FAILED
        4. Convert Textract blocks to ParsedBlock entries

        Here we return a deterministic placeholder block.
        """
        filename = meta.get("filename", "document")
        mime = meta.get("mime", "application/pdf")

        # Simulate async polling delay
        await asyncio.sleep(0.01)

        text = f"Textract analysis: {filename} [{mime}] - extracted text placeholder."

        return [
            ParsedBlock(
                type="paragraph",
                text=text,
                confidence=0.9,
                metadata={
                    "mime": mime,
                    "filename": filename,
                    "textract_job_id": meta.get("textract_job_id", "stub-job"),
                },
            )
        ]

    def _convert_textract_blocks(
        self, textract_blocks: list[dict[str, Any]]
    ) -> list[ParsedBlock]:
        """Convert raw Textract blocks into ParsedBlock entries.

        Handles LINE, TABLE, and FOUND_TABLE_TITLE block types.
        """
        blocks: list[ParsedBlock] = []
        for block in textract_blocks:
            block_type = block.get("BlockType", "LINE")
            text = block.get("Text", "")
            confidence = float(block.get("Confidence", 0.9)) / 100.0

            parsed_type: Literal["paragraph", "table"] = "paragraph"
            if block_type == "TABLE":
                parsed_type = "table"
            elif block_type == "WORD":
                continue  # Words are part of lines

            blocks.append(
                ParsedBlock(
                    type=parsed_type,
                    text=text,
                    confidence=confidence,
                    metadata={
                        "textract_block_type": block_type,
                        "block_id": block.get("Id", ""),
                    },
                )
            )
        return blocks

