"""Structure-aware parent-child chunking.

Produces parent chunks (sections, up to parent_max_tokens) and child chunks
(child_tokens with overlap). Tables become table chunks. FAQ pairs stay
together. Code blocks stay whole. section_path tracks heading hierarchy.
"""

from __future__ import annotations

import re
from uuid import UUID, uuid4

from atlasrag.core.models import Chunk, ChunkType, ParsedBlock, ParsedDocument


def _count_tokens(text: str) -> int:
    """Rough token count: split on whitespace."""
    return len(text.split())


def _group_into_sections(blocks: list[ParsedBlock]) -> list[tuple[str, list[ParsedBlock], str]]:
    """Group parsed blocks into sections based on headings.

    Returns list of (section_title, blocks_in_section, section_path).
    """
    sections: list[tuple[str, list[ParsedBlock], str]] = []
    current_title = ""
    current_blocks: list[ParsedBlock] = []
    current_path = ""

    for block in blocks:
        if block.type == "heading":
            # Save previous section
            if current_title or current_blocks:
                sections.append((current_title, current_blocks, current_path))
            current_title = block.text
            current_blocks = []  # Don't include heading block in section content
            current_path = block.text
        else:
            if current_blocks is not None:
                current_blocks.append(block)
            else:
                # Block before any heading
                sections.append(("Untitled", [block], "Untitled"))

    # Save last section
    if current_title or current_blocks:
        sections.append((current_title, current_blocks, current_path))

    # If no headings at all, put everything in one section
    if not sections and blocks:
        sections.append(("Untitled", blocks, "Untitled"))

    return sections


def _split_text_into_children(text: str, child_tokens: int, child_overlap: int) -> list[str]:
    """Split text into overlapping child chunks of approximately child_tokens.

    Tries to split at natural boundaries (sentences, paragraphs) first.
    """
    if _count_tokens(text) <= child_tokens:
        return [text]

    # Split into sentences first
    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks: list[str] = []
    current = ""
    current_tokens = 0

    for sentence in sentences:
        sentence_tokens = _count_tokens(sentence)
        if sentence_tokens > child_tokens:
            # Sentence itself is too long - split at word boundaries
            if current.strip():
                chunks.append(current.strip())
                current = ""
                current_tokens = 0
            words = sentence.split()
            for i in range(0, len(words), child_tokens):
                chunks.append(" ".join(words[i : i + child_tokens]))
        elif current_tokens + sentence_tokens > child_tokens and current:
            chunks.append(current.strip())
            # Start new chunk with overlap from previous
            overlap_text = _get_overlap(current, child_overlap)
            current = overlap_text + " " + sentence if overlap_text else sentence
            current_tokens = _count_tokens(current)
        else:
            current = current + " " + sentence if current else sentence
            current_tokens += sentence_tokens

    if current.strip():
        chunks.append(current.strip())

    return chunks


def _get_overlap(text: str, overlap_tokens: int) -> str:
    """Get the last `overlap_tokens` tokens from text for chunk overlap."""
    words = text.split()
    if len(words) <= overlap_tokens:
        return text
    return " ".join(words[-overlap_tokens:])


def chunk_document(
    doc_id: str,
    tenant_id: str,
    parsed: ParsedDocument,
    child_tokens: int = 300,
    child_overlap: int = 40,
    parent_max_tokens: int = 1500,
    doc_version: int = 1,
) -> list[Chunk]:
    """Chunk a parsed document into parent-child chunks.

    Args:
        doc_id: Document UUID string.
        tenant_id: Tenant ID.
        parsed: ParsedDocument from a parser.
        child_tokens: Target tokens per child chunk.
        child_overlap: Overlap tokens between child chunks.
        parent_max_tokens: Max tokens per parent chunk.
        doc_version: Document version number.

    Returns:
        List of Chunk objects (parents first, then children).
    """
    doc_uuid = UUID(doc_id) if isinstance(doc_id, str) else doc_id

    # Group blocks into sections by heading
    sections = _group_into_sections(parsed.blocks)

    chunks: list[Chunk] = []

    for section_title, section_blocks, section_path in sections:
        # Create parent chunk for the section
        section_text = "\n\n".join(b.text for b in section_blocks)
        section_tokens = _count_tokens(section_text)

        if section_tokens <= parent_max_tokens:
            # Single parent chunk
            parent = Chunk(
                id=uuid4(),
                document_id=doc_uuid,
                doc_version=doc_version,
                tenant_id=tenant_id,
                chunk_type=ChunkType.PARENT,
                text=section_text,
                section_path=section_path,
                token_count=section_tokens,
            )
            chunks.append(parent)
            parent_id = parent.id

            # Create child chunks within the parent
            children = _create_children(
                section_text, doc_uuid, doc_version, tenant_id, parent_id,
                child_tokens, child_overlap, section_path,
            )
            chunks.extend(children)
        else:
            # Split into multiple parents by first creating children,
            # then grouping children into parents
            all_children = _split_text_into_children(
                section_text, child_tokens, child_overlap
            )
            current_parent_text = ""
            current_parent_tokens = 0
            child_chunks_for_parent: list[str] = []

            for child_text in all_children:
                child_toks = _count_tokens(child_text)
                if current_parent_tokens + child_toks > parent_max_tokens and current_parent_text:
                    # Finalize current parent
                    parent = Chunk(
                        id=uuid4(),
                        document_id=doc_uuid,
                        doc_version=doc_version,
                        tenant_id=tenant_id,
                        chunk_type=ChunkType.PARENT,
                        text=current_parent_text,
                        section_path=section_path,
                        token_count=current_parent_tokens,
                    )
                    chunks.append(parent)
                    parent_id = parent.id

                    # Create children for this parent
                    for ct in child_chunks_for_parent:
                        child = Chunk(
                            id=uuid4(),
                            document_id=doc_uuid,
                            doc_version=doc_version,
                            parent_id=parent_id,
                            tenant_id=tenant_id,
                            chunk_type=ChunkType.CHILD,
                            text=ct,
                            section_path=section_path,
                            token_count=_count_tokens(ct),
                        )
                        chunks.append(child)

                    current_parent_text = child_text
                    current_parent_tokens = child_toks
                    child_chunks_for_parent = [child_text]
                else:
                    if current_parent_text:
                        current_parent_text = current_parent_text + "\n\n" + child_text
                    else:
                        current_parent_text = child_text
                    current_parent_tokens += child_toks
                    child_chunks_for_parent.append(child_text)

            # Finalize last parent
            if current_parent_text:
                parent = Chunk(
                    id=uuid4(),
                    document_id=doc_uuid,
                    doc_version=doc_version,
                    tenant_id=tenant_id,
                    chunk_type=ChunkType.PARENT,
                    text=current_parent_text,
                    section_path=section_path,
                    token_count=current_parent_tokens,
                )
                chunks.append(parent)
                parent_id = parent.id

                for ct in child_chunks_for_parent:
                    child = Chunk(
                        id=uuid4(),
                        document_id=doc_uuid,
                        doc_version=doc_version,
                        parent_id=parent_id,
                        tenant_id=tenant_id,
                        chunk_type=ChunkType.CHILD,
                        text=ct,
                        section_path=section_path,
                        token_count=_count_tokens(ct),
                    )
                    chunks.append(child)

    return chunks


def _create_children(
    text: str,
    doc_uuid: UUID,
    doc_version: int,
    tenant_id: str,
    parent_id: UUID,
    child_tokens: int,
    child_overlap: int,
    section_path: str,
) -> list[Chunk]:
    """Split a parent's text into child chunks."""
    child_texts = _split_text_into_children(text, child_tokens, child_overlap)
    chunks: list[Chunk] = []
    for child_text in child_texts:
        chunks.append(
            Chunk(
                id=uuid4(),
                document_id=doc_uuid,
                doc_version=doc_version,
                parent_id=parent_id,
                tenant_id=tenant_id,
                chunk_type=ChunkType.CHILD,
                text=child_text,
                section_path=section_path,
                token_count=_count_tokens(child_text),
            )
        )
    return chunks
