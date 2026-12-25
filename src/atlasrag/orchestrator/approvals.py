"""Human approval workflow for write-tool actions.

When the orchestrator wants to call a write tool (e.g. ``create_ticket``),
it must first interrupt and wait for a human to approve or reject.
Write actions also require idempotency keys so that a retried approval
does not create duplicate resources.

The approval flow:

1. Orchestrator raises :class:`ApprovalRequiredError` with an idempotency key.
2. The API layer surfaces the pending approval to the human.
3. Human calls ``approve`` or ``reject`` with the same idempotency key.
4. Orchestrator resumes (approved) or returns an error (rejected).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

from atlasrag.core.errors import ApprovalRequiredError, IdempotencyError


@dataclass
class PendingApproval:
    """A write action awaiting human approval."""

    idempotency_key: str
    action: str  # e.g. "create_ticket"
    tool_name: str
    args: dict[str, Any]
    tenant_id: str
    user_id: str
    status: Literal["pending", "approved", "rejected"] = "pending"
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    decided_at: datetime | None = None


class ApprovalManager:
    """Manages pending approvals for write-tool actions.

    In production this would be backed by a durable store (e.g. a DB
    table or SQS queue) so approvals survive restarts.  In tests it is
    an in-memory dict.
    """

    def __init__(self) -> None:
        self._pending: dict[str, PendingApproval] = {}

    def request_approval(
        self,
        *,
        action: str,
        tool_name: str,
        args: dict[str, Any],
        tenant_id: str,
        user_id: str,
        idempotency_key: str | None = None,
    ) -> PendingApproval:
        """Create a pending approval and raise :class:`ApprovalRequiredError`.

        The caller (graph node) catches this and returns an interrupt to
        the API layer.
        """
        key = idempotency_key or str(uuid4())

        if key in self._pending:
            existing = self._pending[key]
            raise IdempotencyError(key, existing.action)

        approval = PendingApproval(
            idempotency_key=key,
            action=action,
            tool_name=tool_name,
            args=args,
            tenant_id=tenant_id,
            user_id=user_id,
        )
        self._pending[key] = approval

        raise ApprovalRequiredError(action, key)

    def approve(self, idempotency_key: str) -> PendingApproval:
        """Mark a pending approval as approved. Returns the approval."""
        approval = self._pending.get(idempotency_key)
        if approval is None:
            raise KeyError(f"No pending approval for key: {idempotency_key}")
        if approval.status != "pending":
            raise ValueError(f"Approval already {approval.status}")
        approval.status = "approved"
        approval.decided_at = datetime.now(UTC)
        return approval

    def reject(self, idempotency_key: str) -> PendingApproval:
        """Mark a pending approval as rejected. Returns the approval."""
        approval = self._pending.get(idempotency_key)
        if approval is None:
            raise KeyError(f"No pending approval for key: {idempotency_key}")
        if approval.status != "pending":
            raise ValueError(f"Approval already {approval.status}")
        approval.status = "rejected"
        approval.decided_at = datetime.now(UTC)
        return approval

    def get(self, idempotency_key: str) -> PendingApproval | None:
        """Return the pending approval for *key*, or ``None``."""
        return self._pending.get(idempotency_key)
