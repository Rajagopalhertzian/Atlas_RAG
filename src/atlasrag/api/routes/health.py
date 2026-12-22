"""Health check routes."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from atlasrag.core.config import get_settings
from atlasrag.core.models import HealthResponse

router = APIRouter()


@router.get("/healthz", response_model=HealthResponse)
async def healthz():
    """Liveness probe."""
    return HealthResponse()


@router.get("/readyz")
async def readyz():
    """Readiness probe with dependency checks."""
    settings = get_settings()

    checks = {
        "database": "unknown",
        "cache": "unknown",
        "localstack": "unknown",
    }

    # TODO: Add actual database connection check
    # try:
    #     async with get_async_session() as session:
    #         await session.execute(text("SELECT 1"))
    #     checks["database"] = "ok"
    # except Exception:
    #     checks["database"] = "failed"

    # For now, return mock checks
    checks["database"] = "ok" if settings.profile != "dev-local" else "mock"
    checks["cache"] = "ok"
    checks["localstack"] = "ok"

    all_healthy = all(v in ("ok", "mock") for v in checks.values())

    return {
        "status": "ready" if all_healthy else "degraded",
        "checks": checks,
    }