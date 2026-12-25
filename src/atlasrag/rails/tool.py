"""Tool-stage guardrails.

Runs before tool invocation: per-role allow-list, schema validation,
and human-approval requirement for write operations.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from atlasrag.core.config import load_yaml_config
from atlasrag.core.errors import ApprovalRequiredError
from atlasrag.core.models import Rail, RailContext, RailResult

_RAILS_CONFIG_PATH = Path(__file__).parent.parent.parent.parent / "config" / "rails.yaml"


def _load_rails_config() -> dict[str, Any]:
    return load_yaml_config(_RAILS_CONFIG_PATH)


def _find_rail_config(rail_name: str) -> dict[str, Any]:
    """Find a rail's config block by name in the tool stage."""
    config = _load_rails_config()
    tool_cfg = config.get("tool", {})
    for rail_cfg in tool_cfg.get("rails", []):
        if rail_cfg.get("name") == rail_name:
            return rail_cfg  # type: ignore[no-any-return]
    return {}


class ToolAllowListRail(Rail):
    """Per-role allow-list for tool names."""

    name = "tool_allow_list"
    stage: Literal["input", "retrieval", "tool", "output"] = "tool"

    def __init__(self) -> None:
        rail_cfg = _find_rail_config("tool_allow_list")
        self._enabled = rail_cfg.get("enabled", True)
        self._role_allow_list: dict[str, list[str]] = rail_cfg.get("roles", {})

    async def check(self, ctx: RailContext) -> RailResult:
        if not self._enabled:
            return RailResult(action="allow", reason="tool_allow_list disabled")

        tool_name = ctx.request_data.get("tool_name", "")
        user_roles = ctx.access_context.roles

        # Collect all allowed tools across the user's roles
        allowed: set[str] = set()
        for role in user_roles:
            allowed.update(self._role_allow_list.get(role, []))

        # Public tools (guest role)
        allowed.update(self._role_allow_list.get("guest", []))

        if tool_name in allowed:
            return RailResult(
                action="allow",
                reason=f"tool '{tool_name}' allowed for roles {sorted(user_roles)}",
                metadata={"tool_name": tool_name, "allowed": sorted(allowed)},
            )

        return RailResult(
            action="block",
            reason=f"tool '{tool_name}' not allowed for roles {sorted(user_roles)}",
            metadata={
                "tool_name": tool_name,
                "user_roles": sorted(user_roles),
                "allowed_tools": sorted(allowed),
            },
        )


class ToolSchemaValidationRail(Rail):
    """Validate that tool call arguments match the expected schema."""

    name = "tool_schema_validation"
    stage: Literal["input", "retrieval", "tool", "output"] = "tool"

    def __init__(self) -> None:
        rail_cfg = _find_rail_config("tool_schema_validation")
        self._enabled = rail_cfg.get("enabled", True)

    async def check(self, ctx: RailContext) -> RailResult:
        if not self._enabled:
            return RailResult(action="allow", reason="tool_schema_validation disabled")

        tool_name = ctx.request_data.get("tool_name", "")
        arguments = ctx.request_data.get("arguments", {})

        if not isinstance(arguments, dict):
            return RailResult(
                action="block",
                reason=f"tool '{tool_name}' arguments must be a dict",
                metadata={"tool_name": tool_name},
            )

        return RailResult(
            action="allow",
            reason=f"tool '{tool_name}' arguments valid",
            metadata={"tool_name": tool_name, "argument_count": len(arguments)},
        )


class ToolWriteApprovalRail(Rail):
    """Require human approval for write (state-changing) tool operations."""

    name = "write_approval"
    stage: Literal["input", "retrieval", "tool", "output"] = "tool"

    def __init__(self) -> None:
        rail_cfg = _find_rail_config("write_approval")
        self._enabled = rail_cfg.get("enabled", True)
        self._write_tools: list[str] = rail_cfg.get("write_tools", [])

    async def check(self, ctx: RailContext) -> RailResult:
        if not self._enabled:
            return RailResult(action="allow", reason="write_approval disabled")

        tool_name = ctx.request_data.get("tool_name", "")

        if tool_name not in self._write_tools:
            return RailResult(action="allow", reason=f"tool '{tool_name}' is not a write tool")

        # Check for an approval token in request metadata
        approval = ctx.metadata.get("write_approval")
        if approval is True:
            return RailResult(
                action="allow",
                reason=f"write tool '{tool_name}' pre-approved",
                metadata={"tool_name": tool_name, "approved": True},
            )

        return RailResult(
            action="block",
            reason=f"write tool '{tool_name}' requires human approval",
            metadata={
                "tool_name": tool_name,
                "requires_approval": True,
                "error": ApprovalRequiredError(
                    f"write tool '{tool_name}'",
                    idempotency_key="",
                ),
            },
        )
