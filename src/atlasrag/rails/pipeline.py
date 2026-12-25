"""RailPipeline — ordered guardrail pipeline.

Runs a list of :class:`~atlasrag.core.interfaces.Rail` instances for a given
pipeline stage (input / retrieval / tool / output), honoring the
allow/modify/block contract:

* **allow** — continue to the next rail
* **modify** — merge the result ``payload`` into ``ctx.request_data`` and continue
* **block** — short-circuit immediately; remaining rails are not invoked

Every rail check is written to the audit log (when provided) with the
requesting tenant's ID so cross-tenant leakage is impossible.
"""

from __future__ import annotations

from typing import Literal

from atlasrag.core.interfaces import AuditLog, AuditLogEntry
from atlasrag.core.models import Rail, RailContext, RailResult


class RailPipeline:
    """Ordered guardrail pipeline.

    Parameters
    ----------
    rails:
        Ordered list of :class:`Rail` instances.  Only rails whose
        ``stage`` matches the ``stage`` argument to :meth:`process` are
        invoked.
    audit_log:
        Optional :class:`AuditLog` for recording every rail check.
    """

    def __init__(
        self,
        rails: list[Rail] | None = None,
        audit_log: AuditLog | None = None,
    ) -> None:
        self.rails: list[Rail] = list(rails or [])
        self.audit_log: AuditLog | None = audit_log

    async def process(self, ctx: RailContext, stage: str) -> RailResult:
        """Run all rails for *stage* in order.

        Returns the final :class:`RailResult`.  A ``block`` short-circuits;
        a ``modify`` merges its payload into ``ctx.request_data`` and
        processing continues.  When every rail returns ``allow`` the final
        result is ``allow``.  When the last rail returns ``modify`` the
        final result is ``modify``.
        """
        stage_rails = [r for r in self.rails if r.stage == stage]
        final_result = RailResult(action="allow", reason="all rails passed")

        for rail in stage_rails:
            result = await rail.check(ctx)

            # ---- audit log ----
            if self.audit_log is not None:
                severity: Literal["info", "warning", "critical"] = "info"
                if result.action == "block":
                    severity = "warning"
                entry = AuditLogEntry(
                    tenant_id=ctx.access_context.tenant_id,
                    actor_user_id=ctx.access_context.user_id,
                    action=rail.name,
                    resource_type="rail",
                    severity=severity,
                    details={
                        "rail_name": rail.name,
                        "stage": stage,
                        "result_action": result.action,
                        "result_reason": result.reason,
                    },
                )
                await self.audit_log.log(entry)

            # ---- act on result ----
            if result.action == "block":
                return result

            if result.action == "modify":
                if result.payload:
                    ctx.request_data.update(result.payload)
                final_result = result
                continue

            # allow — keep going, remember the last allow result
            final_result = result

        return final_result
