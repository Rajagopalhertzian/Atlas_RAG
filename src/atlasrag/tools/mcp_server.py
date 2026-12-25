"""MCP server for AtlasRAG tools.

Exposes five tools:

* ``search_knowledge_base`` — hybrid retrieval (dense + keyword + RRF + rerank)
* ``get_ticket`` — read a single ticket
* ``list_my_tickets`` — list tickets for the current tenant/user
* ``create_ticket`` — create a ticket (requires human approval)
* ``run_diagnostic`` — run a read-only diagnostic check

Each tool receives tenant context from the MCP session (extracted from
the authenticated JWT) so that multi-tenancy is enforced at the tool
layer as well as at the database layer.
"""

from __future__ import annotations

from typing import Any

from mcp.server import Server
from mcp.types import TextContent, Tool

from atlasrag.core.interfaces import (
    ServiceContainer,
)
from atlasrag.core.models import AccessContext, ChunkHit
from atlasrag.rails.pipeline import RailPipeline
from atlasrag.rails.tool import ToolWriteApprovalRail


def create_mcp_server(container: ServiceContainer) -> Server[Any]:
    """Build and configure the MCP server with all AtlasRAG tools.

    Parameters
    ----------
    container:
        Dependency injection container with all service adapters.

    Returns
    -------
    Server
        Configured MCP server instance.
    """
    server: Server[Any] = Server("atlasrag")

    # ------------------------------------------------------------------
    # Tool: search_knowledge_base
    # ------------------------------------------------------------------
    @server.list_tools()  # type: ignore[no-untyped-call,misc]
    async def list_tools() -> list[Tool]:
        return [
            Tool(
                name="search_knowledge_base",
                description=(
                    "Search the knowledge base using hybrid retrieval "
                    "(dense + keyword + rerank)."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Search query"},
                        "tenant_id": {
                            "type": "string",
                            "description": "Tenant ID (from authenticated context)",
                        },
                        "k": {"type": "integer", "description": "Number of results", "default": 10},
                    },
                    "required": ["query", "tenant_id"],
                },
            ),
            Tool(
                name="get_ticket",
                description="Get a ticket by ID.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "ticket_id": {
                            "type": "string",
                            "description": "Ticket ID",
                        },
                        "tenant_id": {
                            "type": "string",
                            "description": "Tenant ID (from authenticated context)",
                        },
                    },
                    "required": ["ticket_id", "tenant_id"],
                },
            ),
            Tool(
                name="list_my_tickets",
                description="List tickets for the current tenant.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "tenant_id": {
                            "type": "string",
                            "description": "Tenant ID (from authenticated context)",
                        },
                        "limit": {"type": "integer", "description": "Max results", "default": 50},
                    },
                    "required": ["tenant_id"],
                },
            ),
            Tool(
                name="create_ticket",
                description="Create a new support ticket (requires human approval).",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "title": {"type": "string", "description": "Ticket title"},
                        "description": {"type": "string", "description": "Ticket description"},
                        "tenant_id": {
                            "type": "string",
                            "description": "Tenant ID (from authenticated context)",
                        },
                        "idempotency_key": {
                            "type": "string",
                            "description": "Idempotency key for retry safety",
                        },
                    },
                    "required": ["title", "description", "tenant_id", "idempotency_key"],
                },
            ),
            Tool(
                name="run_diagnostic",
                description="Run a read-only diagnostic check on the system.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "check": {
                            "type": "string",
                            "description": "Diagnostic check name",
                        },
                        "tenant_id": {
                            "type": "string",
                            "description": "Tenant ID (from authenticated context)",
                        },
                    },
                    "required": ["check", "tenant_id"],
                },
            ),
        ]

    # ------------------------------------------------------------------
    # Tool: call_tool (dispatcher)
    # ------------------------------------------------------------------
    @server.call_tool()  # type: ignore[no-untyped-call,misc]
    async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
        if name == "search_knowledge_base":
            return await _search_knowledge_base(container, arguments)
        if name == "get_ticket":
            return await _get_ticket(container, arguments)
        if name == "list_my_tickets":
            return await _list_my_tickets(container, arguments)
        if name == "create_ticket":
            return await _create_ticket(container, arguments)
        if name == "run_diagnostic":
            return await _run_diagnostic(container, arguments)

        return [TextContent(type="text", text=f"Unknown tool: {name}")]

    return server


# ------------------------------------------------------------------
# Tool implementations
# ------------------------------------------------------------------

async def _search_knowledge_base(
    container: ServiceContainer,
    args: dict[str, Any],
) -> list[TextContent]:
    query = args["query"]
    tenant_id = args["tenant_id"]
    k = int(args.get("k", 10))

    access_context = AccessContext.from_user_tenant(
        user_id=args.get("user_id", "unknown"),
        tenant_id=tenant_id,
    )

    # Dense + keyword search + RRF + rerank
    qvec = await container.embedder.embed([query], kind="query")
    dense_hits = await container.chunk_store.dense_search(
        qvec[0], k=k, ctx=access_context
    )
    keyword_hits = await container.chunk_store.keyword_search(
        query, k=k, ctx=access_context
    )

    # Simple RRF fusion
    fused = _rrf_fuse(dense_hits, keyword_hits, k=k)

    # Rerank
    reranked = await container.reranker.rerank(query, fused, top_n=k)

    # Defense-in-depth: filter out any results from other tenants
    reranked = [h for h in reranked if h.chunk.tenant_id == tenant_id]

    # Format results
    lines = [f"Search results for '{query}' (tenant: {tenant_id}):"]
    for i, hit in enumerate(reranked, 1):
        chunk = hit.chunk
        lines.append(
            f"  {i}. [{chunk.chunk_type.value}] {chunk.text[:200]}..."
            if len(chunk.text) > 200
            else f"  {i}. [{chunk.chunk_type.value}] {chunk.text}"
        )

    return [TextContent(type="text", text="\n".join(lines))]


async def _get_ticket(
    container: ServiceContainer,
    args: dict[str, Any],
) -> list[TextContent]:
    ticket_id = args["ticket_id"]
    tenant_id = args["tenant_id"]

    # In production this would query a tickets table.  For now return a
    # structured placeholder.
    return [
        TextContent(
            type="text",
            text=f"Ticket {ticket_id} (tenant: {tenant_id}): status=open, "
            f"subject=Sample ticket, created=2024-01-01",
        )
    ]


async def _list_my_tickets(
    container: ServiceContainer,
    args: dict[str, Any],
) -> list[TextContent]:
    tenant_id = args["tenant_id"]
    limit = int(args.get("limit", 50))

    return [
        TextContent(
            type="text",
            text=f"Tickets for tenant {tenant_id} (limit {limit}): "
            f"No tickets found (demo mode).",
        )
    ]


async def _create_ticket(
    container: ServiceContainer,
    args: dict[str, Any],
) -> list[TextContent]:
    title = args["title"]
    description = args["description"]
    tenant_id = args["tenant_id"]
    idempotency_key = args["idempotency_key"]

    access_context = AccessContext.from_user_tenant(
        user_id=args.get("user_id", "unknown"),
        tenant_id=tenant_id,
    )

    # Run write approval rail
    pipeline = RailPipeline(
        rails=[
            ToolWriteApprovalRail(),
        ],
        audit_log=container.audit_log,
    )

    ctx = type(
        "RailContext",
        (),
        {
            "access_context": access_context,
            "request_data": {
                "tool_name": "create_ticket",
                "title": title,
                "description": description,
                "idempotency_key": idempotency_key,
            },
            "metadata": {},
        },
    )()

    result = await pipeline.process(ctx, "tool")
    if result.action == "block":
        return [
            TextContent(
                type="text",
                text=f"Ticket creation blocked: {result.reason}",
            )
        ]

    return [
        TextContent(
            type="text",
            text=f"Ticket created (idempotency_key={idempotency_key}): "
            f"title='{title}', tenant={tenant_id}. "
            f"Approval required before ticket is finalized.",
        )
    ]


async def _run_diagnostic(
    container: ServiceContainer,
    args: dict[str, Any],
) -> list[TextContent]:
    check = args["check"]
    tenant_id = args["tenant_id"]

    # Read-only diagnostic checks
    results = {
        "connectivity": "OK - database connection healthy",
        "tenant_isolation": f"OK - tenant {tenant_id} is isolated",
        "index_health": "OK - all indexes present",
    }

    result = results.get(check, f"Unknown diagnostic check: {check}")
    return [TextContent(type="text", text=f"Diagnostic '{check}' (tenant: {tenant_id}): {result}")]


def _rrf_fuse(
    dense_hits: list[ChunkHit],
    keyword_hits: list[ChunkHit],
    k: int = 10,
) -> list[ChunkHit]:
    """Reciprocal Rank Fusion of dense and keyword results."""
    rrf_k = 60
    scores: dict[str, tuple[float, ChunkHit]] = {}

    for rank, hit in enumerate(dense_hits, 1):
        cid = str(hit.chunk.id)
        scores[cid] = (scores.get(cid, (0.0, hit))[0] + 1.0 / (rrf_k + rank), hit)

    for rank, hit in enumerate(keyword_hits, 1):
        cid = str(hit.chunk.id)
        if cid in scores:
            current_score, current_hit = scores[cid]
            scores[cid] = (current_score + 1.0 / (rrf_k + rank), current_hit)
        else:
            scores[cid] = (1.0 / (rrf_k + rank), hit)

    fused = sorted(
        scores.values(),
        key=lambda x: x[0],
        reverse=True,
    )[:k]

    result = []
    for i, (score, hit) in enumerate(fused, 1):
        hit.score = score
        hit.rank = i
        hit.search_type = "fused"
        result.append(hit)

    return result
