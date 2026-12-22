"""JWT authentication and authorization for AtlasRAG."""

import time
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

import jwt
from pydantic import BaseModel, Field

from atlasrag.core.config import get_settings
from atlasrag.core.errors import AuthenticationError, AuthorizationError
from atlasrag.core.models import AccessContext


class TokenPayload(BaseModel):
    """JWT token payload."""

    sub: str  # user_id
    tenant_id: str
    groups: list[str] = Field(default_factory=list)
    roles: list[str] = Field(default_factory=list)
    iat: int = Field(default_factory=lambda: int(time.time()))
    exp: int
    jti: str = Field(default_factory=lambda: str(uuid4()))
    type: str = "access"


class TokenPair(BaseModel):
    """Access and refresh token pair."""

    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    expires_in: int


class RefreshTokenPayload(BaseModel):
    """Refresh token payload."""

    sub: str
    tenant_id: str
    iat: int = Field(default_factory=lambda: int(time.time()))
    exp: int
    jti: str = Field(default_factory=lambda: str(uuid4()))
    type: str = "refresh"


def create_access_token(
    user_id: str,
    tenant_id: str,
    groups: list[str] | None = None,
    roles: list[str] | None = None,
    expires_minutes: int | None = None,
) -> str:
    """Create a JWT access token.

    Args:
        user_id: User identifier
        tenant_id: Tenant identifier
        groups: List of group identifiers
        roles: List of role identifiers
        expires_minutes: Token expiry in minutes (uses config default if not provided)

    Returns:
        Encoded JWT token
    """
    settings = get_settings()
    expiry_minutes = expires_minutes or settings.jwt_expiry_minutes
    now = int(time.time())

    payload = TokenPayload(
        sub=user_id,
        tenant_id=tenant_id,
        groups=groups or [],
        roles=roles or [],
        iat=now,
        exp=now + (expiry_minutes * 60),
    )

    return jwt.encode(
        payload.model_dump(),
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def create_refresh_token(
    user_id: str,
    tenant_id: str,
    expires_days: int = 30,
) -> str:
    """Create a JWT refresh token.

    Args:
        user_id: User identifier
        tenant_id: Tenant identifier
        expires_days: Token expiry in days

    Returns:
        Encoded JWT refresh token
    """
    settings = get_settings()
    now = int(time.time())

    payload = RefreshTokenPayload(
        sub=user_id,
        tenant_id=tenant_id,
        iat=now,
        exp=now + (expires_days * 24 * 60 * 60),
    )

    return jwt.encode(
        payload.model_dump(),
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def create_token_pair(
    user_id: str,
    tenant_id: str,
    groups: list[str] | None = None,
    roles: list[str] | None = None,
) -> TokenPair:
    """Create access and refresh token pair.

    Args:
        user_id: User identifier
        tenant_id: Tenant identifier
        groups: List of group identifiers
        roles: List of role identifiers

    Returns:
        TokenPair with access and refresh tokens
    """
    settings = get_settings()
    access_token = create_access_token(user_id, tenant_id, groups, roles)
    refresh_token = create_refresh_token(user_id, tenant_id)

    return TokenPair(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.jwt_expiry_minutes * 60,
    )


def verify_token(token: str, token_type: str = "access") -> TokenPayload | RefreshTokenPayload:
    """Verify and decode a JWT token.

    Args:
        token: JWT token string
        token_type: Expected token type ("access" or "refresh")

    Returns:
        Decoded token payload

    Raises:
        AuthenticationError: If token is invalid or expired
    """
    settings = get_settings()

    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"verify_exp": True},
        )
    except jwt.ExpiredSignatureError:
        raise AuthenticationError("Token has expired")
    except jwt.InvalidTokenError as e:
        raise AuthenticationError(f"Invalid token: {e}")

    if payload.get("type") != token_type:
        raise AuthenticationError(f"Invalid token type: expected {token_type}")

    if token_type == "access":
        return TokenPayload(**payload)
    else:
        return RefreshTokenPayload(**payload)


def token_to_access_context(payload: TokenPayload) -> AccessContext:
    """Convert token payload to AccessContext.

    Args:
        payload: Verified token payload

    Returns:
        AccessContext for authorization checks
    """
    return AccessContext.from_user_tenant(
        user_id=payload.sub,
        tenant_id=payload.tenant_id,
        groups=payload.groups,
        roles=payload.roles,
    )


def get_tenant_from_token(token: str) -> str:
    """Extract tenant_id from token without full verification.

    Used for routing/metrics before full auth.

    Args:
        token: JWT token string

    Returns:
        Tenant ID from token

    Raises:
        AuthenticationError: If token is malformed
    """
    settings = get_settings()
    try:
        # Decode without verification to get tenant_id
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"verify_signature": False, "verify_exp": False},
        )
        tenant_id = payload.get("tenant_id")
        if not tenant_id:
            raise AuthenticationError("Token missing tenant_id")
        return tenant_id
    except jwt.InvalidTokenError as e:
        raise AuthenticationError(f"Invalid token: {e}")


def require_tenant_access(ctx: AccessContext, required_tenant_id: str) -> None:
    """Verify that access context belongs to required tenant.

    Args:
        ctx: Access context from authenticated request
        required_tenant_id: Tenant ID that must match

    Raises:
        AuthorizationError: If tenant IDs don't match
    """
    if ctx.tenant_id != required_tenant_id:
        raise AuthorizationError(
            f"Access denied: token tenant {ctx.tenant_id} does not match required tenant {required_tenant_id}"
        )


def require_role(ctx: AccessContext, required_roles: list[str]) -> None:
    """Verify that access context has at least one required role.

    Args:
        ctx: Access context from authenticated request
        required_roles: List of acceptable roles

    Raises:
        AuthorizationError: If no required role is present
    """
    if not ctx.roles & set(required_roles):
        raise AuthorizationError(
            f"Access denied: requires one of roles {required_roles}, has {list(ctx.roles)}"
        )


def require_group(ctx: AccessContext, required_groups: list[str]) -> None:
    """Verify that access context belongs to at least one required group.

    Args:
        ctx: Access context from authenticated request
        required_groups: List of acceptable groups

    Raises:
        AuthorizationError: If no required group is present
    """
    user_groups = {p.replace("group:", "") for p in ctx.principals if p.startswith("group:")}
    if not user_groups & set(required_groups):
        raise AuthorizationError(
            f"Access denied: requires one of groups {required_groups}, has {list(user_groups)}"
        )


# =============================================================================
# API Key Support (for service-to-service)
# =============================================================================


class APIKey(BaseModel):
    """API key model."""

    key_hash: str
    tenant_id: str
    name: str
    scopes: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime | None = None
    last_used_at: datetime | None = None
    is_active: bool = True


def hash_api_key(key: str) -> str:
    """Hash an API key for storage."""
    import hashlib
    return hashlib.sha256(key.encode()).hexdigest()


def generate_api_key() -> tuple[str, str]:
    """Generate a new API key and its hash.

    Returns:
        Tuple of (raw_key, key_hash)
    """
    import secrets
    raw_key = f"ak_{secrets.token_urlsafe(32)}"
    key_hash = hash_api_key(raw_key)
    return raw_key, key_hash


def verify_api_key(raw_key: str, key_hash: str) -> bool:
    """Verify an API key against its hash."""
    return hash_api_key(raw_key) == key_hash