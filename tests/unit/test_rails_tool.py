"""Tests for rails/tool.py — tool-stage guardrails. TDD: tests written first, then implementation."""

import pytest

from atlasrag.core.models import AccessContext, RailContext
from atlasrag.rails.tool import (
    ToolAllowListRail,
    ToolSchemaValidationRail,
    ToolWriteApprovalRail,
)


def _ctx(
    tenant_id: str = "acme",
    user_id: str = "alice",
    roles: frozenset | None = None,
    tool_name: str = "search_knowledge_base",
    arguments: dict | None = None,
    metadata: dict | None = None,
) -> RailContext:
    return RailContext(
        access_context=AccessContext(user_id=user_id, tenant_id=tenant_id, roles=roles or frozenset()),
        request_data={"tool_name": tool_name, "arguments": arguments or {}},
        metadata=metadata or {},
    )


@pytest.mark.asyncio
class TestToolAllowListRail:
    async def test_allows_allowed_tool_for_role(self):
        rail = ToolAllowListRail()
        ctx = _ctx(roles=frozenset({"user"}), tool_name="get_ticket")
        result = await rail.check(ctx)
        assert result.action == "allow"

    async def test_blocks_disallowed_tool_for_role(self):
        rail = ToolAllowListRail()
        ctx = _ctx(roles=frozenset({"guest"}), tool_name="create_ticket")
        result = await rail.check(ctx)
        assert result.action == "block"

    async def test_allows_guest_tool(self):
        rail = ToolAllowListRail()
        ctx = _ctx(roles=frozenset({"guest"}), tool_name="search_knowledge_base")
        result = await rail.check(ctx)
        assert result.action == "allow"

    async def test_allows_admin_all_tools(self):
        rail = ToolAllowListRail()
        ctx = _ctx(roles=frozenset({"admin"}), tool_name="run_diagnostic")
        result = await rail.check(ctx)
        assert result.action == "allow"

    async def test_disabled_returns_allow(self):
        rail = ToolAllowListRail()
        rail._enabled = False
        ctx = _ctx(roles=frozenset({"guest"}), tool_name="create_ticket")
        result = await rail.check(ctx)
        assert result.action == "allow"


@pytest.mark.asyncio
class TestToolSchemaValidationRail:
    async def test_allows_valid_dict_args(self):
        rail = ToolSchemaValidationRail()
        ctx = _ctx(tool_name="get_ticket", arguments={"ticket_id": "123"})
        result = await rail.check(ctx)
        assert result.action == "allow"

    async def test_allows_empty_args(self):
        rail = ToolSchemaValidationRail()
        ctx = _ctx(tool_name="search_knowledge_base", arguments={})
        result = await rail.check(ctx)
        assert result.action == "allow"

    async def test_blocks_non_dict_args(self):
        rail = ToolSchemaValidationRail()
        ctx = _ctx(tool_name="get_ticket", arguments="not a dict")
        result = await rail.check(ctx)
        assert result.action == "block"

    async def test_disabled_returns_allow(self):
        rail = ToolSchemaValidationRail()
        rail._enabled = False
        ctx = _ctx(tool_name="get_ticket", arguments="not a dict")
        result = await rail.check(ctx)
        assert result.action == "allow"


@pytest.mark.asyncio
class TestToolWriteApprovalRail:
    async def test_allows_non_write_tool(self):
        rail = ToolWriteApprovalRail()
        ctx = _ctx(tool_name="search_knowledge_base")
        result = await rail.check(ctx)
        assert result.action == "allow"

    async def test_blocks_write_tool_without_approval(self):
        rail = ToolWriteApprovalRail()
        ctx = _ctx(tool_name="create_ticket")
        result = await rail.check(ctx)
        assert result.action == "block"
        assert "approval" in result.reason.lower()

    async def test_allows_write_tool_with_approval(self):
        rail = ToolWriteApprovalRail()
        ctx = _ctx(tool_name="create_ticket", metadata={"write_approval": True})
        result = await rail.check(ctx)
        assert result.action == "allow"

    async def test_disabled_returns_allow(self):
        rail = ToolWriteApprovalRail()
        rail._enabled = False
        ctx = _ctx(tool_name="create_ticket")
        result = await rail.check(ctx)
        assert result.action == "allow"
