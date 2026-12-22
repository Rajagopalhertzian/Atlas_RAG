"""Query rewrite for retrieval.

Produces a standalone query from conversation history, using the router-role
model. Falls back to the original query on failure.
"""

from __future__ import annotations

from atlasrag.core.interfaces import LLMClient
from atlasrag.core.models import LLMRequest, LLMResponse


async def rewrite_query(
    query: str,
    conversation_history: list[dict[str, str]] | None,
    llm_router: LLMClient,
    fallback_to_original: bool = True,
) -> str:
    """Rewrite a query into a standalone form for retrieval.

    Uses the router LLM to resolve coreferences and produce a
    self-contained query. Falls back to the original query on failure.

    Args:
        query: The user's current query.
        conversation_history: Previous turns as [{"role": "user"/"assistant", "content": "..."}].
        llm_router: Router LLM client.
        fallback_to_original: If True, return original query on failure.

    Returns:
        Standalone rewritten query.
    """
    if not conversation_history:
        return query

    # Build conversation context
    history_text = "\n".join(
        f"{turn['role']}: {turn['content']}" for turn in conversation_history
    )

    prompt = (
        "Given the conversation history and the current question, "
        "rewrite the question into a standalone query that can be used "
        "for document retrieval. Resolve pronouns and references. "
        "Output only the rewritten question, nothing else.\n\n"
        f"Conversation history:\n{history_text}\n\n"
        f"Current question: {query}\n\n"
        f"Standalone query:"
    )

    try:
        request = LLMRequest(
            role="router",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=200,
        )
        response: LLMResponse = await llm_router.generate(request)
        rewritten = response.text.strip()
        if rewritten:
            return rewritten
    except Exception:
        pass

    if fallback_to_original:
        return query
    raise
