"""AtlasRAG error hierarchy and utilities."""

from typing import Any


class AtlasError(Exception):
    """Base exception for all AtlasRAG errors."""

    def __init__(self, message: str, code: str = "INTERNAL_ERROR", details: dict[str, Any] | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "error": self.code,
            "message": self.message,
            "details": self.details,
        }


class ConfigurationError(AtlasError):
    """Configuration-related errors."""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message, "CONFIGURATION_ERROR", details)


class ValidationError(AtlasError):
    """Input validation errors."""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message, "VALIDATION_ERROR", details)


class AuthenticationError(AtlasError):
    """Authentication failures."""

    def __init__(self, message: str = "Authentication failed", details: dict[str, Any] | None = None):
        super().__init__(message, "AUTHENTICATION_ERROR", details)


class AuthorizationError(AtlasError):
    """Authorization/access control failures."""

    def __init__(self, message: str = "Access denied", details: dict[str, Any] | None = None):
        super().__init__(message, "AUTHORIZATION_ERROR", details)


class TenantError(AtlasError):
    """Tenant-related errors."""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message, "TENANT_ERROR", details)


class QuotaExceededError(AtlasError):
    """Quota limit exceeded."""

    def __init__(self, message: str, quota_type: str, limit: int, current: int, details: dict[str, Any] | None = None):
        super().__init__(
            message,
            "QUOTA_EXCEEDED",
            {**(details or {}), "quota_type": quota_type, "limit": limit, "current": current},
        )


class NotFoundError(AtlasError):
    """Resource not found."""

    def __init__(self, resource: str, identifier: str, details: dict[str, Any] | None = None):
        super().__init__(f"{resource} not found: {identifier}", "NOT_FOUND", {**(details or {}), "resource": resource, "identifier": identifier})


class ConflictError(AtlasError):
    """Resource conflict (e.g., duplicate)."""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message, "CONFLICT_ERROR", details)


class ProviderError(AtlasError):
    """External provider errors (LLM, embedder, etc.)."""

    def __init__(self, provider: str, message: str, details: dict[str, Any] | None = None, retryable: bool = True):
        super().__init__(
            f"{provider}: {message}",
            "PROVIDER_ERROR",
            {**(details or {}), "provider": provider, "retryable": retryable},
        )
        self.provider = provider
        self.retryable = retryable


class RateLimitError(ProviderError):
    """Provider rate limit exceeded."""

    def __init__(self, provider: str, retry_after_seconds: int | None = None, details: dict[str, Any] | None = None):
        super().__init__(
            provider,
            "Rate limit exceeded",
            {**(details or {}), "retry_after_seconds": retry_after_seconds},
            retryable=True,
        )
        self.retry_after_seconds = retry_after_seconds


class TimeoutError(AtlasError):
    """Operation timeout."""

    def __init__(self, operation: str, timeout_seconds: float, details: dict[str, Any] | None = None):
        super().__init__(
            f"Operation timed out: {operation} ({timeout_seconds}s)",
            "TIMEOUT_ERROR",
            {**(details or {}), "operation": operation, "timeout_seconds": timeout_seconds},
        )


class CircuitBreakerOpenError(AtlasError):
    """Circuit breaker is open."""

    def __init__(self, service: str, reset_after_seconds: int, details: dict[str, Any] | None = None):
        super().__init__(
            f"Circuit breaker open for {service}, resets in {reset_after_seconds}s",
            "CIRCUIT_BREAKER_OPEN",
            {**(details or {}), "service": service, "reset_after_seconds": reset_after_seconds},
        )


class IngestionError(AtlasError):
    """Document ingestion errors."""

    def __init__(self, message: str, stage: str, document_id: str | None = None, details: dict[str, Any] | None = None):
        super().__init__(
            message,
            "INGESTION_ERROR",
            {**(details or {}), "stage": stage, "document_id": document_id},
        )


class RetrievalError(AtlasError):
    """Retrieval pipeline errors."""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message, "RETRIEVAL_ERROR", details)


class GenerationError(AtlasError):
    """Generation pipeline errors."""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message, "GENERATION_ERROR", details)


class RailError(AtlasError):
    """Rail/guardrail errors."""

    def __init__(self, rail_name: str, action: str, reason: str, details: dict[str, Any] | None = None):
        super().__init__(
            f"Rail {rail_name} {action}: {reason}",
            "RAIL_ERROR",
            {**(details or {}), "rail_name": rail_name, "action": action, "reason": reason},
        )


class SQLValidationError(AtlasError):
    """SQL validation errors."""

    def __init__(self, message: str, sql: str | None = None, details: dict[str, Any] | None = None):
        super().__init__(
            message,
            "SQL_VALIDATION_ERROR",
            {**(details or {}), "sql": sql},
        )


class SQLError(AtlasError):
    """SQL execution errors."""

    def __init__(self, message: str, sql: str | None = None, details: dict[str, Any] | None = None):
        super().__init__(
            message,
            "SQL_EXECUTION_ERROR",
            {**(details or {}), "sql": sql},
        )


class BudgetExhaustedError(AtlasError):
    """Orchestrator budget exhausted."""

    def __init__(self, budget_type: str, limit: int, consumed: int, details: dict[str, Any] | None = None):
        super().__init__(
            f"Budget exhausted: {budget_type} (limit: {limit}, consumed: {consumed})",
            "BUDGET_EXHAUSTED",
            {**(details or {}), "budget_type": budget_type, "limit": limit, "consumed": consumed},
        )


class ApprovalRequiredError(AtlasError):
    """Human approval required for write action."""

    def __init__(self, action: str, idempotency_key: str, details: dict[str, Any] | None = None):
        super().__init__(
            f"Approval required for {action}",
            "APPROVAL_REQUIRED",
            {**(details or {}), "action": action, "idempotency_key": idempotency_key},
        )


class IdempotencyError(AtlasError):
    """Idempotency key conflict."""

    def __init__(self, key: str, existing_action: str, details: dict[str, Any] | None = None):
        super().__init__(
            f"Idempotency key {key} already used for {existing_action}",
            "IDEMPOTENCY_CONFLICT",
            {**(details or {}), "key": key, "existing_action": existing_action},
        )


class LLMProviderError(ProviderError):
    """LLM provider-specific errors."""

    def __init__(
        self,
        message: str,
        role: str | None = None,
        provider: str | None = None,
        details: dict[str, Any] | None = None,
    ):
        super().__init__(
            provider or "unknown",
            message,
            {**(details or {}), "role": role},
        )
        self.role = role