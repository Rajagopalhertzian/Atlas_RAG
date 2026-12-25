"""Tests for orchestrator/approvals.py."""

import contextlib

import pytest

from atlasrag.core.errors import ApprovalRequiredError, IdempotencyError
from atlasrag.orchestrator.approvals import ApprovalManager, PendingApproval


class TestApprovalManager:
    """Test the approval manager for write-tool actions."""

    def test_request_approval_raises(self):
        mgr = ApprovalManager()
        with pytest.raises(ApprovalRequiredError) as exc:
            mgr.request_approval(
                action="create_ticket",
                tool_name="create_ticket",
                args={"title": "test"},
                tenant_id="acme",
                user_id="alice",
            )
        assert exc.value.details["action"] == "create_ticket"
        assert "idempotency_key" in exc.value.details

    def test_request_approval_creates_pending(self):
        mgr = ApprovalManager()
        with contextlib.suppress(ApprovalRequiredError):
            mgr.request_approval(
                action="create_ticket",
                tool_name="create_ticket",
                args={"title": "test"},
                tenant_id="acme",
                user_id="alice",
                idempotency_key="key-1",
            )

        approval = mgr.get("key-1")
        assert approval is not None
        assert approval.status == "pending"
        assert approval.action == "create_ticket"
        assert approval.tenant_id == "acme"
        assert approval.user_id == "alice"

    def test_approve(self):
        mgr = ApprovalManager()
        with contextlib.suppress(ApprovalRequiredError):
            mgr.request_approval(
                action="create_ticket",
                tool_name="create_ticket",
                args={"title": "test"},
                tenant_id="acme",
                user_id="alice",
                idempotency_key="key-1",
            )

        approval = mgr.approve("key-1")
        assert approval.status == "approved"
        assert approval.decided_at is not None

    def test_reject(self):
        mgr = ApprovalManager()
        with contextlib.suppress(ApprovalRequiredError):
            mgr.request_approval(
                action="create_ticket",
                tool_name="create_ticket",
                args={"title": "test"},
                tenant_id="acme",
                user_id="alice",
                idempotency_key="key-1",
            )

        approval = mgr.reject("key-1")
        assert approval.status == "rejected"
        assert approval.decided_at is not None

    def test_approve_twice_fails(self):
        mgr = ApprovalManager()
        with contextlib.suppress(ApprovalRequiredError):
            mgr.request_approval(
                action="create_ticket",
                tool_name="create_ticket",
                args={"title": "test"},
                tenant_id="acme",
                user_id="alice",
                idempotency_key="key-1",
            )

        mgr.approve("key-1")
        with pytest.raises(ValueError):
            mgr.approve("key-1")

    def test_reject_twice_fails(self):
        mgr = ApprovalManager()
        with contextlib.suppress(ApprovalRequiredError):
            mgr.request_approval(
                action="create_ticket",
                tool_name="create_ticket",
                args={"title": "test"},
                tenant_id="acme",
                user_id="alice",
                idempotency_key="key-1",
            )

        mgr.reject("key-1")
        with pytest.raises(ValueError):
            mgr.reject("key-1")

    def test_approve_unknown_key(self):
        mgr = ApprovalManager()
        with pytest.raises(KeyError):
            mgr.approve("nonexistent-key")

    def test_idempotency_conflict(self):
        mgr = ApprovalManager()
        with contextlib.suppress(ApprovalRequiredError):
            mgr.request_approval(
                action="create_ticket",
                tool_name="create_ticket",
                args={"title": "test"},
                tenant_id="acme",
                user_id="alice",
                idempotency_key="key-1",
            )

        # Same key, different action → IdempotencyError
        try:
            mgr.request_approval(
                action="create_ticket",
                tool_name="create_ticket",
                args={"title": "test2"},
                tenant_id="acme",
                user_id="alice",
                idempotency_key="key-1",
            )
        except IdempotencyError as exc:
            assert exc.details["key"] == "key-1"
            assert exc.details["existing_action"] == "create_ticket"
        else:
            pytest.fail("Expected IdempotencyError")

    def test_pending_approval_fields(self):
        approval = PendingApproval(
            idempotency_key="key-1",
            action="create_ticket",
            tool_name="create_ticket",
            args={"title": "test"},
            tenant_id="acme",
            user_id="alice",
        )
        assert approval.idempotency_key == "key-1"
        assert approval.action == "create_ticket"
        assert approval.status == "pending"
        assert approval.decided_at is None
