"""Tests for rails/pipeline.py - RailPipeline. TDD: tests written first, then implementation.

All expected values are hand-computed.
"""

import pytest

from atlasrag.core.interfaces import AuditLog, AuditLogEntry, Rail
from atlasrag.core.models import AccessContext, RailContext, RailResult
from atlasrag.rails.pipeline import RailPipeline


class AllowRail(Rail):
    """Test rail that always allows."""

    def __init__(self, name: str = "allow", stage: str = "input"):
        self._name = name
        self._stage = stage
        self.call_count = 0

    @property
    def name(self) -> str:
        return self._name

    @property
    def stage(self) -> str:
        return self._stage

    async def check(self, ctx: RailContext) -> RailResult:
        self.call_count += 1
        return RailResult(action="allow", reason=f"{self.name} allows")


class BlockRail(Rail):
    """Test rail that blocks."""

    def __init__(self, name: str = "block", stage: str = "input", reason: str = "blocked"):
        self._name = name
        self._stage = stage
        self._reason = reason
        self.call_count = 0

    @property
    def name(self) -> str:
        return self._name

    @property
    def stage(self) -> str:
        return self._stage

    async def check(self, ctx: RailContext) -> RailResult:
        self.call_count += 1
        return RailResult(action="block", reason=self._reason)


class ModifyRail(Rail):
    """Test rail that modifies request data."""

    def __init__(self, name: str = "modify", stage: str = "input", payload=None):
        self._name = name
        self._stage = stage
        self._payload = payload or {"modified": True}
        self.call_count = 0

    @property
    def name(self) -> str:
        return self._name

    @property
    def stage(self) -> str:
        return self._stage

    async def check(self, ctx: RailContext) -> RailResult:
        self.call_count += 1
        return RailResult(action="modify", reason=f"{self.name} modified", payload=self._payload)


class FakeAuditLog(AuditLog):
    """Fake audit log that records entries in a list."""

    def __init__(self):
        self.entries: list[AuditLogEntry] = []

    async def log(self, entry: AuditLogEntry) -> None:
        self.entries.append(entry)

    async def query(self, **kwargs) -> list:
        return []


@pytest.fixture
def ctx():
    return RailContext(
        access_context=AccessContext(user_id="alice", tenant_id="acme"),
        request_data={"query": "hello"},
    )


@pytest.fixture
def audit_log():
    return FakeAuditLog()


class TestRailPipelineInit:
    def test_init_empty_rails(self):
        pipeline = RailPipeline(rails=[])
        assert pipeline.rails == []

    def test_init_with_rails(self):
        rail = AllowRail()
        pipeline = RailPipeline(rails=[rail])
        assert pipeline.rails == [rail]

    def test_init_with_audit_log(self, audit_log):
        pipeline = RailPipeline(rails=[], audit_log=audit_log)
        assert pipeline.audit_log is audit_log


@pytest.mark.asyncio
class TestRailPipelineProcess:
    async def test_all_rails_allow_returns_allow(self, ctx):
        pipeline = RailPipeline(rails=[AllowRail("r1"), AllowRail("r2")])
        result = await pipeline.process(ctx, "input")
        assert result.action == "allow"

    async def test_no_rails_for_stage_returns_allow(self, ctx):
        pipeline = RailPipeline(rails=[AllowRail("r1", stage="retrieval")])
        result = await pipeline.process(ctx, "input")
        assert result.action == "allow"

    async def test_first_rail_blocks_short_circuits(self, ctx):
        block = BlockRail("blocker", reason="nope")
        allow = AllowRail("never_called")
        pipeline = RailPipeline(rails=[block, allow])
        result = await pipeline.process(ctx, "input")
        assert result.action == "block"
        assert result.reason == "nope"
        assert block.call_count == 1
        assert allow.call_count == 0

    async def test_second_rail_blocks(self, ctx):
        allow = AllowRail("r1")
        block = BlockRail("blocker", reason="denied")
        pipeline = RailPipeline(rails=[allow, block])
        result = await pipeline.process(ctx, "input")
        assert result.action == "block"
        assert result.reason == "denied"
        assert allow.call_count == 1
        assert block.call_count == 1

    async def test_modify_merges_payload_into_request_data(self, ctx):
        pipeline = RailPipeline(rails=[ModifyRail(payload={"query": "modified", "modified": True})])
        result = await pipeline.process(ctx, "input")
        assert result.action == "modify"
        assert ctx.request_data["query"] == "modified"
        assert ctx.request_data["modified"] is True

    async def test_modify_then_allow_continues(self, ctx):
        pipeline = RailPipeline(rails=[
            ModifyRail(payload={"query": "modified"}),
            AllowRail("r2"),
        ])
        result = await pipeline.process(ctx, "input")
        assert result.action == "allow"
        assert ctx.request_data["query"] == "modified"

    async def test_modify_then_block_short_circuits_after_modify(self, ctx):
        pipeline = RailPipeline(rails=[
            ModifyRail(payload={"query": "modified"}),
            BlockRail("blocker", reason="denied after modify"),
        ])
        result = await pipeline.process(ctx, "input")
        assert result.action == "block"
        assert result.reason == "denied after modify"
        assert ctx.request_data["query"] == "modified"

    async def test_modify_returns_last_modify_result(self, ctx):
        """When last rail returns modify, final result is modify (not allow)."""
        pipeline = RailPipeline(rails=[
            AllowRail("r1"),
            ModifyRail(payload={"extra": "data"}),
        ])
        result = await pipeline.process(ctx, "input")
        assert result.action == "modify"
        assert ctx.request_data["extra"] == "data"


@pytest.mark.asyncio
class TestRailPipelineAudit:
    async def test_audit_log_called_for_each_rail(self, ctx, audit_log):
        pipeline = RailPipeline(rails=[AllowRail("r1"), AllowRail("r2")], audit_log=audit_log)
        await pipeline.process(ctx, "input")
        assert len(audit_log.entries) == 2

    async def test_audit_entry_has_tenant_id(self, ctx, audit_log):
        pipeline = RailPipeline(rails=[AllowRail("r1")], audit_log=audit_log)
        await pipeline.process(ctx, "input")
        entry = audit_log.entries[0]
        assert entry.tenant_id == "acme"

    async def test_audit_entry_has_actor_user_id(self, ctx, audit_log):
        pipeline = RailPipeline(rails=[AllowRail("r1")], audit_log=audit_log)
        await pipeline.process(ctx, "input")
        entry = audit_log.entries[0]
        assert entry.actor_user_id == "alice"

    async def test_audit_entry_records_rail_name(self, ctx, audit_log):
        pipeline = RailPipeline(rails=[AllowRail("my_rail")], audit_log=audit_log)
        await pipeline.process(ctx, "input")
        entry = audit_log.entries[0]
        assert entry.action == "my_rail"
        assert entry.resource_type == "rail"

    async def test_audit_entry_severity_info_for_allow(self, ctx, audit_log):
        pipeline = RailPipeline(rails=[AllowRail("r1")], audit_log=audit_log)
        await pipeline.process(ctx, "input")
        entry = audit_log.entries[0]
        assert entry.severity == "info"

    async def test_audit_entry_severity_warning_for_block(self, ctx, audit_log):
        pipeline = RailPipeline(rails=[BlockRail("blocker", reason="denied")], audit_log=audit_log)
        await pipeline.process(ctx, "input")
        entry = audit_log.entries[0]
        assert entry.severity == "warning"

    async def test_audit_entry_details_contains_result(self, ctx, audit_log):
        pipeline = RailPipeline(rails=[BlockRail("blocker", reason="denied")], audit_log=audit_log)
        await pipeline.process(ctx, "input")
        entry = audit_log.entries[0]
        assert entry.details["rail_name"] == "blocker"
        assert entry.details["stage"] == "input"
        assert entry.details["result_action"] == "block"
        assert entry.details["result_reason"] == "denied"


@pytest.mark.asyncio
class TestRailPipelineMultiTenancy:
    async def test_audit_entries_tagged_with_correct_tenant(self, audit_log):
        ctx_a = RailContext(
            access_context=AccessContext(user_id="a-user", tenant_id="tenant-a"),
            request_data={"query": "hello"},
        )
        ctx_b = RailContext(
            access_context=AccessContext(user_id="b-user", tenant_id="tenant-b"),
            request_data={"query": "hello"},
        )
        pipeline = RailPipeline(rails=[AllowRail()], audit_log=audit_log)
        await pipeline.process(ctx_a, "input")
        await pipeline.process(ctx_b, "input")
        assert audit_log.entries[0].tenant_id == "tenant-a"
        assert audit_log.entries[1].tenant_id == "tenant-b"

    async def test_tenants_processed_independently(self):
        """Each tenant's request_data is not mutated by another tenant's processing."""
        ctx_a = RailContext(
            access_context=AccessContext(user_id="a-user", tenant_id="tenant-a"),
            request_data={"query": "hello"},
        )
        ctx_b = RailContext(
            access_context=AccessContext(user_id="b-user", tenant_id="tenant-b"),
            request_data={"query": "world"},
        )
        pipeline = RailPipeline(rails=[ModifyRail(payload={"query": "modified"})])
        await pipeline.process(ctx_a, "input")
        await pipeline.process(ctx_b, "input")
        assert ctx_a.request_data["query"] == "modified"
        assert ctx_b.request_data["query"] == "modified"
