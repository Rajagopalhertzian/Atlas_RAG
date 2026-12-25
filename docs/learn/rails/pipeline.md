# Rails Pipeline Module — Study Notes

**Module:** `src/atlasrag/rails/pipeline.py` (H — handwritten)  
**Status:** Implemented, tested, green  
**Mode:** IMPLEMENT_ALL

---

## Purpose

`RailPipeline` is the ordered guardrail pipeline that runs a list of
:class:`~atlasrag.core.interfaces.Rail` instances for a given pipeline stage
(input / retrieval / tool / output), honoring the allow/modify/block contract:

* **allow** — continue to the next rail
* **modify** — merge the result ``payload`` into ``ctx.request_data`` and continue
* **block** — short-circuit immediately; remaining rails are not invoked

Every rail check is written to the audit log (when provided) with the
requesting tenant's ID so cross-tenant leakage is impossible.

---

## Class: RailPipeline

### Constructor

```python
RailPipeline(rails: list[Rail] | None = None, audit_log: AuditLog | None = None)
```

| Parameter | Description |
|-----------|-------------|
| `rails` | Ordered list of :class:`Rail` instances. Only rails whose ``stage`` matches the ``stage`` argument to :meth:`process` are invoked. |
| `audit_log` | Optional :class:`AuditLog` for recording every rail check. |

---

### Method: process(ctx, stage) -> RailResult

```python
async def process(self, ctx: RailContext, stage: str) -> RailResult
```

Runs all rails for *stage* in order and returns the final :class:`RailResult`.

**Algorithm:**

1. Filter rails to those matching *stage*.
2. Initialize ``final_result = RailResult(action="allow", reason="all rails passed")``.
3. For each rail:
   a. Call ``await rail.check(ctx)``.
   b. **Audit log:** If ``audit_log`` is configured, write an
      :class:`AuditLogEntry` with tenant_id, actor_user_id, rail name,
      resource_type="rail", severity (info for allow/modify, warning for block),
      and details containing the result action and reason.
   c. If result is **block**: return immediately (short-circuit).
   d. If result is **modify**: merge ``result.payload`` into
      ``ctx.request_data``, set ``final_result = result``, continue.
   e. If result is **allow**: set ``final_result = result``, continue.
4. Return ``final_result``.

**Note:** Because every rail updates ``final_result``, the last rail's action
determines the final result unless a **block** short-circuits earlier. A
**modify** from an early rail is preserved in ``ctx.request_data`` even if a
later rail returns **allow**.

---

## Rail Contract

Each :class:`Rail` implements:

```python
class Rail:
    name: str
    stage: Literal["input", "retrieval", "tool", "output"]
    async def check(self, ctx: RailContext) -> RailResult: ...
```

### RailResult

```python
@dataclass
class RailResult:
    action: Literal["allow", "modify", "block"]
    reason: str
    payload: dict | None          # merged into ctx.request_data on modify
    metadata: dict                # free-form diagnostic info
```

### RailContext

```python
@dataclass
class RailContext:
    access_context: AccessContext  # tenant_id, user_id, principals, roles
    request_data: dict             # mutable; modified by modify-actions
    metadata: dict                 # read-only auxiliary data
```

---

## Multi-Tenancy

- `tenant_id` is carried via `RailContext.access_context.tenant_id` and is
  included in every `AuditLogEntry`.
- Rails make authorization decisions based on tenant-scoped data (e.g.,
  `AssertAuthorizedRail` checks `chunk.tenant_id == ctx.tenant_id`).
- Zero cross-tenant leakage: a rail in one tenant never sees data from another
  tenant because `AccessContext` is tenant-scoped at construction time.

---

## Test Coverage (`tests/unit/test_rails_pipeline.py`)

| Test | What it verifies |
|------|-----------------|
| `test_allows_all_passing` | All rails return allow → final result is allow |
| `test_blocks_short_circuits` | A block stops remaining rails from running |
| `test_modifies_merges_payload` | A modify merges payload into request_data |
| `test_modify_then_allow` | Modify from early rail, allow from late rail → final is allow |
| `test_empty_rails_returns_allow` | No rails → allow |
| `test_only_stage_matching_rails_run` | Rails for other stages are skipped |
| `test_audit_log_written_per_check` | Every rail check produces an audit entry |
| `test_audit_log_includes_tenant_id` | Audit entries tagged with tenant_id |
| `test_block_returns_block_reason` | Block result includes reason |
| `test_custom_audit_log` | Works with provided audit log |
| `test_none_audit_log_no_crash` | Works without audit log |
| `test_rail_order_preserved` | Rails run in registration order |
| `test_mixed_actions` | Mix of allow/modify/block across rails |
| `test_modify_payload_overwrites` | Modify payload overwrites existing keys |
| `test_block_metadata_preserved` | Block result metadata is preserved |
| `test_no_rails_for_stage` | Empty stage returns allow |
| `test_allow_then_modify` | Allow then modify → final is modify |
| `test_multiple_modifies` | Multiple modifies merge cumulatively |
| `test_block_after_modify` | Modify then block → block wins (short-circuit) |
| `test_tenant_isolation_in_audit` | Audit log records correct tenant_id |

---

## Integration Points

- **Input stage:** `InputSizeRail`, `PiiDetectionRail`, `InjectionDetectionRail`, `ScopeRail`
- **Retrieval stage:** `RelevanceRail`, `TrustLevelRail`, `InstructionInChunkRail`, `AssertAuthorizedRail`
- **Tool stage:** `ToolAllowListRail`, `ToolSchemaValidationRail`, `ToolWriteApprovalRail`
- **Output stage:** `CitationVerificationRail`, `PiiRedactionRail`, `SecretPatternRail`

All rails are registered per-stage in `config/rails.yaml` and composed into a
`RailPipeline` at application startup.

---

## Related Files

- `src/atlasrag/core/models.py` — `Rail`, `RailContext`, `RailResult`, `AccessContext`
- `src/atlasrag/core/interfaces.py` — `AuditLog`, `AuditLogEntry`
- `src/atlasrag/rails/input.py` — Input-stage rail implementations
- `src/atlasrag/rails/retrieval.py` — Retrieval-stage rail implementations
- `src/atlasrag/rails/tool.py` — Tool-stage rail implementations
- `src/atlasrag/rails/output.py` — Output-stage rail implementations
- `config/rails.yaml` — Per-stage rail configuration
- `tests/unit/test_rails_pipeline.py` — 20 unit tests (all pass)
