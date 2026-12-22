"""MIME sniffing and text-layer PDF detection for ingestion.

Uses libmagic (via python-magic) for MIME detection and PyMuPDF for
PDF text-layer detection (page-level: has text vs image-only).
"""

from __future__ import annotations

from typing import Any

from atlasrag.core.errors import IngestionError


def sniff_mime(blob: bytes) -> str:
    """Detect MIME type from raw bytes using libmagic.

    Falls back to content-based detection when libmagic is unavailable
    (e.g. Windows without the magic DLL).

    Args:
        blob: Raw document bytes.

    Returns:
        Detected MIME type string (e.g. 'application/pdf', 'text/markdown').

    Raises:
        IngestionError: If MIME detection fails.
    """
    try:
        import magic  # type: ignore[import-not-found]

        return str(magic.from_buffer(blob, mime=True))
    except Exception:
        pass

    # Fallback: content-based detection for common text types
    try:
        text = blob.decode("utf-8")
    except UnicodeDecodeError:
        return "application/octet-stream"

    stripped = text.lstrip()
    if stripped.startswith("#") or stripped.startswith("```"):
        return "text/markdown"
    if (
        stripped.startswith("<!DOCTYPE")
        or stripped.startswith("<html")
        or stripped.startswith("<body")
    ):
        return "text/html"
    if stripped.startswith("<?xml"):
        return "application/xml"
    return "text/plain"


def pdf_has_text_layer(blob: bytes, page: int | None = None) -> dict[int, bool]:
    """Check which pages of a PDF have a text layer.

    Uses PyMuPDF to determine, per page, whether there is extractable text.
    Pages with no text are image-only (scanned) and need OCR.

    Args:
        blob: Raw PDF bytes.
        page: Optional specific page number (0-indexed) to check.

    Returns:
        Mapping of page number -> has_text_layer bool.

    Raises:
        DetectionError: If the blob is not a valid PDF or inspection fails.
    """
    import fitz  # type: ignore[import-untyped]

    try:
        doc = fitz.open(stream=blob, filetype="pdf")
    except Exception as exc:
        raise IngestionError(f"Invalid PDF: {exc}", stage="detect") from exc

    results: dict[int, bool] = {}
    pages_to_check = [page] if page is not None else range(len(doc))

    try:
        for pno in pages_to_check:
            page_obj = doc[pno]
            text = page_obj.get_text().strip()
            # Also check for drawings/images on the page
            has_images = len(page_obj.get_images()) > 0
            has_text = len(text) > 0
            # A page is "text layer" if it has meaningful text
            results[pno] = has_text and not (has_images and not has_text)
    finally:
        doc.close()

    return results


def pdf_page_count(blob: bytes) -> int:
    """Return the number of pages in a PDF document.

    Args:
        blob: Raw PDF bytes.

    Returns:
        Number of pages.

    Raises:
        DetectionError: If the blob is not a valid PDF.
    """
    import fitz

    try:
        doc = fitz.open(stream=blob, filetype="pdf")
    except Exception as exc:
        raise IngestionError(f"Invalid PDF: {exc}", stage="detect") from exc

    try:
        return len(doc)
    finally:
        doc.close()


def detect_pdf_pages(blob: bytes) -> list[dict[str, Any]]:
    """Detect per-page properties of a PDF.

    Returns a list of dicts with keys: page (1-indexed), has_text_layer,
    text_length, image_count.

    Args:
        blob: Raw PDF bytes.

    Raises:
        DetectionError: If the blob is not a valid PDF.
    """
    import fitz

    try:
        doc = fitz.open(stream=blob, filetype="pdf")
    except Exception as exc:
        raise IngestionError(f"Invalid PDF: {exc}", stage="detect") from exc

    pages: list[dict[str, Any]] = []
    try:
        for pno in range(len(doc)):
            page_obj = doc[pno]
            text = page_obj.get_text().strip()
            pages.append({
                "page": pno + 1,
                "has_text_layer": len(text) > 0,
                "text_length": len(text),
                "image_count": len(page_obj.get_images()),
            })
    finally:
        doc.close()

    return pages
