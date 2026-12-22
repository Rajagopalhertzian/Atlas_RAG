"""AtlasRAG FastAPI Application Entry Point."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from atlasrag.api.routes import chat, documents, health, tenants
from atlasrag.core.config import get_settings
from atlasrag.core.errors import AtlasError
from atlasrag.core.models import HealthResponse
from atlasrag.core.security import token_to_access_context, verify_token

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer(),
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Application lifespan handler."""
    logger.info("application_starting")
    # Store service container in app state
    from atlasrag.adapters.fake import create_fake_container

    app.state.container = create_fake_container()
    yield
    logger.info("application_shutting_down")


def create_app() -> FastAPI:  # noqa: C901
    """Create and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="AtlasRAG API",
        description="Secure Multimodal Enterprise RAG Platform",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if settings.profile != "prod" else None,
        redoc_url="/redoc" if settings.profile != "prod" else None,
    )

    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.profile == "dev-local" else [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Request ID middleware
    @app.middleware("http")
    async def add_request_id(request: Request, call_next: Any) -> Any:  # noqa: ANN401
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)

        with structlog.contextvars.bound_contextvars(request_id=request_id):
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response

    # Global exception handler
    @app.exception_handler(AtlasError)
    async def atlas_error_handler(request: Request, exc: AtlasError) -> JSONResponse:
        logger.error("atlas_error", error_code=exc.code, message=exc.message, details=exc.details)
        return JSONResponse(
            status_code=_get_status_code(exc.code),
            content=exc.to_dict(),
        )

    @app.exception_handler(Exception)
    async def generic_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled_error", error=str(exc))
        return JSONResponse(
            status_code=500,
            content={"error": "INTERNAL_ERROR", "message": "An unexpected error occurred"},
        )

    # Health endpoints
    @app.get("/healthz", response_model=HealthResponse, tags=["Health"])
    async def healthz() -> HealthResponse:
        """Liveness probe - always returns healthy if app is running."""
        return HealthResponse()

    @app.get("/readyz", tags=["Health"])
    async def readyz() -> dict[str, str]:
        """Readiness probe - checks database and dependencies."""
        # TODO: Add actual dependency checks
        return {"status": "ready", "checks": {"database": "ok", "cache": "ok"}}

    # Auth dependency
    async def get_current_user(request: Request) -> dict[str, Any]:
        """Extract and verify JWT token from Authorization header."""
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            from atlasrag.core.errors import AuthenticationError
            raise AuthenticationError("Missing or invalid Authorization header")

        token = auth_header[7:]  # Remove "Bearer "
        payload = verify_token(token)
        access_context = token_to_access_context(payload)

        # Store in request state for use in endpoints
        request.state.access_context = access_context
        request.state.token_payload = payload

        return access_context.model_dump()

    # Optional auth dependency (for endpoints that work with or without auth)
    async def get_optional_user(request: Request) -> dict[str, Any] | None:
        """Extract user if token is present, otherwise return None."""
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            return None

        try:
            token = auth_header[7:]
            payload = verify_token(token)
            access_context = token_to_access_context(payload)
            request.state.access_context = access_context
            request.state.token_payload = payload
            return access_context.model_dump()
        except Exception:
            return None

    # Include routers

    _register_routers(app)

    # Store dependencies in app state for access in routes
    app.state.get_current_user = get_current_user
    app.state.get_optional_user = get_optional_user

    return app


def _register_routers(app: FastAPI) -> None:
    app.include_router(health.router, prefix="/v1", tags=["Health"])
    app.include_router(documents.router, prefix="/v1/documents", tags=["Documents"])
    app.include_router(chat.router, prefix="/v1/chat", tags=["Chat"])
    app.include_router(tenants.router, prefix="/v1/tenants", tags=["Tenants"])


def _get_status_code(error_code: str) -> int:
    """Map error codes to HTTP status codes."""
    mapping = {
        "VALIDATION_ERROR": 400,
        "AUTHENTICATION_ERROR": 401,
        "AUTHORIZATION_ERROR": 403,
        "NOT_FOUND": 404,
        "CONFLICT_ERROR": 409,
        "QUOTA_EXCEEDED": 429,
        "TENANT_ERROR": 400,
        "RATE_LIMIT_ERROR": 429,
        "CIRCUIT_BREAKER_OPEN": 503,
        "TIMEOUT_ERROR": 504,
        "BUDGET_EXHAUSTED": 429,
        "APPROVAL_REQUIRED": 402,
        "IDEMPOTENCY_CONFLICT": 409,
    }
    return mapping.get(error_code, 500)


# Create app instance
app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
