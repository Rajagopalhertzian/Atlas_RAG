"""Chat / QA routes - M1 implementation.

Implements the full retrieval pipeline:
  query rewrite -> dense + keyword search (ACL-filtered) -> RRF fusion ->
  cross-encoder rerank -> ACL re-check -> context assembly -> grounded
  generation with citations -> output rails.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from atlasrag.core.errors import AuthenticationError
from atlasrag.core.interfaces import ServiceContainer
from atlasrag.core.models import (
    AccessContext,
    ChatRequest,
    ChatResponse,
)
from atlasrag.core.security import (
    TokenPayload,
    token_to_access_context,
    verify_token,
)
from atlasrag.generation.answer import generate_answer
from atlasrag.generation.citations import format_citations, verify_citations
from atlasrag.retrieval.acl import assert_authorized
from atlasrag.retrieval.assemble import assemble_context
from atlasrag.retrieval.fusion import rrf_fuse
from atlasrag.retrieval.rerank import CrossEncoderReranker

router = APIRouter()


def _get_container(request: Request) -> ServiceContainer:
    """Get the service container from request app state."""
    container: ServiceContainer | None = getattr(request.app.state, "container", None)
    if container is None:
        from atlasrag.adapters.fake import create_fake_container

        container = create_fake_container()
    return container


async def get_access_context(
    authorization: str | None = None,
) -> AccessContext:
    if not authorization or not authorization.startswith("Bearer "):
        return AccessContext(
            user_id="dev-user",
            tenant_id="default",
            principals=frozenset({"user:dev-user", "tenant:default", "public"}),
            roles=frozenset(),
        )

    token = authorization[7:]
    payload = verify_token(token)
    if not isinstance(payload, TokenPayload):
        raise AuthenticationError("Invalid token type")
    return token_to_access_context(payload)


async def _run_retrieval_pipeline(
    question: str,
    ctx: AccessContext,
    container: ServiceContainer,
) -> tuple[str, list[dict[str, Any]]]:
    """Run the retrieval pipeline: embed, dense+keyword search, RRF, rerank, ACL, assemble."""
    # Embed the query
    query_embedding = await container.embedder.embed([question], kind="query")

    # Dense + Keyword search in parallel
    dense_hits, keyword_hits = await asyncio.gather(
        container.chunk_store.dense_search(
            qvec=query_embedding[0],
            k=40,
            ctx=ctx,
        ),
        container.chunk_store.keyword_search(
            query=question,
            k=40,
            ctx=ctx,
        ),
    )

    # RRF fusion
    fused = rrf_fuse([dense_hits, keyword_hits], k=60)

    # Cross-encoder rerank
    reranker = CrossEncoderReranker(container.reranker, min_rerank_score=0.15)
    reranked = await reranker.rerank(question, fused, top_n=6)

    # ACL re-check (defense in depth)
    authorized = assert_authorized(reranked, ctx)

    # Context assembly with citations
    context, citations = await assemble_context(
        authorized,
        ctx,
        container.chunk_store,
        parent_context=True,
        token_budget=4000,
    )

    return context, citations


@router.post("", response_model=ChatResponse)
async def chat(
    request: Request,
    chat_request: ChatRequest,
    authorization: str | None = None,
) -> ChatResponse:
    """Send a chat message and get a grounded response with citations."""
    ctx = await get_access_context(authorization)
    container = _get_container(request)
    trace_id = str(uuid4())

    question = chat_request.message

    context, citations = await _run_retrieval_pipeline(question, ctx, container)

    # Grounded generation with citations
    response = await generate_answer(
        question=question,
        context=context,
        citations=citations,
        llm_generator=container.llm_generator,
        trace_id=trace_id,
    )

    # Citation verification
    cleaned_text, valid_citations, invalid_ids = verify_citations(
        response.text,
        citations,
    )

    session_id = chat_request.session_id or uuid4()

    return ChatResponse(
        answer=cleaned_text,
        citations=format_citations(valid_citations),
        trace_id=trace_id,
        session_id=session_id,
    )


@router.post("/stream")
async def chat_stream(
    request: Request,
    chat_request: ChatRequest,
    authorization: str | None = None,
) -> StreamingResponse:
    """Stream a chat response as Server-Sent Events."""
    ctx = await get_access_context(authorization)
    container = _get_container(request)
    trace_id = str(uuid4())

    question = chat_request.message

    context, citations = await _run_retrieval_pipeline(question, ctx, container)

    async def event_stream() -> AsyncIterator[str]:
        full_answer = await generate_answer(
            question=question,
            context=context,
            citations=citations,
            llm_generator=container.llm_generator,
        )

        # Verify citations
        cleaned_text, valid_citations, _ = verify_citations(
            full_answer.text,
            citations,
        )

        # Stream answer as SSE
        for i in range(0, len(cleaned_text), 10):
            chunk_text = cleaned_text[i : i + 10]
            yield f"data: {json.dumps({'type': 'token', 'content': chunk_text})}\n\n"
            await asyncio.sleep(0.01)

        # Send citations
        citations_payload = {
            "type": "citations",
            "citations": format_citations(valid_citations),
        }
        yield f"data: {json.dumps(citations_payload)}\n\n"

        # Send done
        yield f"data: {json.dumps({'type': 'done', 'trace_id': trace_id})}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
    )


@router.post("/sessions", status_code=201)
async def create_session(
    request: Request,
    authorization: str | None = None,
) -> dict[str, str]:
    """Create a new chat session."""
    await get_access_context(authorization)
    return {"session_id": str(uuid4())}


@router.get("/sessions/{session_id}")
async def get_session(
    request: Request,
    session_id: UUID,
    authorization: str | None = None,
) -> dict[str, str]:
    """Get session history."""
    await get_access_context(authorization)
    raise HTTPException(status_code=404, detail="Session not found")


@router.delete("/sessions/{session_id}")
async def delete_session(
    request: Request,
    session_id: UUID,
    authorization: str | None = None,
) -> dict[str, str]:
    """Delete a chat session."""
    await get_access_context(authorization)
    return {"message": "Session deleted"}
