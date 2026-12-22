"""Unit tests for JWT authentication and authorization (security.py)."""


import pytest

from atlasrag.core.errors import AuthenticationError, AuthorizationError
from atlasrag.core.models import AccessContext
from atlasrag.core.security import (
    create_access_token,
    create_refresh_token,
    create_token_pair,
    generate_api_key,
    hash_api_key,
    require_group,
    require_role,
    require_tenant_access,
    token_to_access_context,
    verify_api_key,
    verify_token,
)


class TestCreateAccessToken:
    def test_creates_valid_access_token(self):
        token = create_access_token(
            user_id="alice",
            tenant_id="acme",
            groups=["all-staff", "engineering"],
            roles=["employee"],
        )
        assert isinstance(token, str)
        assert len(token) > 0

    def test_token_contains_expected_claims(self):
        token = create_access_token("alice", "acme", groups=["all-staff"], roles=["employee"])
        payload = verify_token(token)
        assert payload.sub == "alice"
        assert payload.tenant_id == "acme"
        assert payload.groups == ["all-staff"]
        assert payload.roles == ["employee"]
        assert payload.type == "access"
        assert payload.jti
        assert payload.iat > 0
        assert payload.exp > payload.iat


class TestVerifyToken:
    def test_verify_valid_token(self):
        token = create_access_token("bob", "acme", roles=["hr"])
        payload = verify_token(token)
        assert isinstance(payload.sub, str)

    def test_verify_wrong_type_raises(self):
        token = create_access_token("alice", "acme")
        with pytest.raises(AuthenticationError, match="Invalid token type"):
            verify_token(token, token_type="refresh")

    def test_verify_expired_token_raises(self):
        token = create_access_token("alice", "acme", expires_minutes=-1)
        with pytest.raises(AuthenticationError, match="expired"):
            verify_token(token)

    def test_verify_tampered_token_raises(self):
        token = create_access_token("alice", "acme")
        tampered = token[:-5] + "XXXXX"
        with pytest.raises(AuthenticationError, match="Invalid token"):
            verify_token(tampered)

    def test_verify_empty_token_raises(self):
        with pytest.raises(AuthenticationError):
            verify_token("not-a-jwt")


class TestTokenToAccessContext:
    def test_converts_payload_to_access_context(self):
        token = create_access_token(
            "alice", "acme", groups=["all-staff", "engineering"], roles=["employee"]
        )
        payload = verify_token(token)
        ctx = token_to_access_context(payload)
        assert isinstance(ctx, AccessContext)
        assert ctx.user_id == "alice"
        assert ctx.tenant_id == "acme"
        assert "group:all-staff" in ctx.principals
        assert "group:engineering" in ctx.principals
        assert "employee" in ctx.roles  # roles stored without "role:" prefix
        assert "role:employee" in ctx.principals  # principals carry prefixed form
        assert "public" in ctx.principals
        assert "user:alice" in ctx.principals
        assert "tenant:acme" in ctx.principals

    def test_can_access_public_resource(self):
        ctx = AccessContext.from_user_tenant("alice", "acme")
        assert ctx.can_access(["public"]) is True
        assert ctx.can_access([]) is True  # no ACL = public

    def test_can_access_matching_principal(self):
        ctx = AccessContext.from_user_tenant("alice", "acme", groups=["hr"], roles=["manager"])
        assert ctx.can_access(["role:manager"]) is True
        assert ctx.can_access(["group:hr"]) is True
        assert ctx.can_access(["user:alice"]) is True

    def test_cannot_access_nonmatching_principal(self):
        ctx = AccessContext.from_user_tenant("alice", "acme", groups=["engineering"])
        assert ctx.can_access(["role:hr"]) is False
        assert ctx.can_access(["group:hr"]) is False


class TestRequireTenantAccess:
    def test_passes_when_tenant_matches(self):
        ctx = AccessContext.from_user_tenant("alice", "acme")
        require_tenant_access(ctx, "acme")  # should not raise

    def test_raises_when_tenant_mismatches(self):
        ctx = AccessContext.from_user_tenant("alice", "acme")
        with pytest.raises(AuthorizationError, match="does not match"):
            require_tenant_access(ctx, "other-tenant")


class TestRequireRole:
    def test_passes_when_has_required_role(self):
        ctx = AccessContext.from_user_tenant("alice", "acme", roles=["admin", "employee"])
        require_role(ctx, ["admin", "auditor"])  # has admin

    def test_raises_when_missing_required_role(self):
        ctx = AccessContext.from_user_tenant("alice", "acme", roles=["employee"])
        with pytest.raises(AuthorizationError, match="requires one of roles"):
            require_role(ctx, ["admin", "auditor"])


class TestRequireGroup:
    def test_passes_when_has_required_group(self):
        ctx = AccessContext.from_user_tenant("alice", "acme", groups=["engineering", "all-staff"])
        require_group(ctx, ["all-staff", "hr"])

    def test_raises_when_missing_required_group(self):
        ctx = AccessContext.from_user_tenant("alice", "acme", groups=["engineering"])
        with pytest.raises(AuthorizationError, match="requires one of groups"):
            require_group(ctx, ["hr", "finance"])


class TestTokenPair:
    def test_create_token_pair(self):
        pair = create_token_pair("alice", "acme", groups=["all-staff"], roles=["employee"])
        assert isinstance(pair.access_token, str)
        assert isinstance(pair.refresh_token, str)
        assert pair.token_type == "Bearer"
        assert pair.expires_in > 0
        # Access token verifies
        verify_token(pair.access_token)
        # Refresh token verifies as refresh
        verify_token(pair.refresh_token, token_type="refresh")


class TestRefreshToken:
    def test_refresh_token_roundtrip(self):
        token = create_refresh_token("alice", "acme", expires_days=30)
        payload = verify_token(token, token_type="refresh")
        assert payload.sub == "alice"
        assert payload.tenant_id == "acme"
        assert payload.type == "refresh"


class TestAPIKey:
    def test_generate_and_verify_api_key(self):
        raw, hashed = generate_api_key()
        assert raw.startswith("ak_")
        assert verify_api_key(raw, hashed) is True
        assert verify_api_key("wrong_key", hashed) is False

    def test_hash_api_key_deterministic(self):
        assert hash_api_key("secret-key") == hash_api_key("secret-key")
        assert hash_api_key("key-a") != hash_api_key("key-b")

    def test_api_key_model(self):
        from atlasrag.core.security import APIKey

        key = APIKey(key_hash="hash", tenant_id="acme", name="test-key")
        assert key.tenant_id == "acme"
        assert key.is_active is True
        assert key.scopes == []
