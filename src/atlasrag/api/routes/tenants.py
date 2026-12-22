"""Tenant management routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from typing import Optional

from atlasrag.core.models import AccessContext, Tenant, TenantSettings, TenantQuota, TenantStatus, TenantTier

router = APIRouter()


class TenantCreateRequest(BaseModel):
    id: str = Field(..., min_length=1, max_length=64, pattern=r"^[a-z0-9-]+$")
    name: str = Field(..., min_length=1, max_length=128)
    display_name: str = Field(..., min_length=1, max_length=256)
    tier: TenantTier = TenantTier.FREE
    settings: Optional[TenantSettings] = None
    quotas: Optional[TenantQuota] = None


class TenantUpdateRequest(BaseModel):
    display_name: Optional[str] = Field(None, min_length=1, max_length=256)
    tier: Optional[TenantTier] = None
    status: Optional[TenantStatus] = None
    settings: Optional[TenantSettings] = None
    quotas: Optional[TenantQuota] = None


class TenantResponse(BaseModel):
    id: str
    name: str
    display_name: str
    tier: TenantTier
    status: TenantStatus
    settings: TenantSettings
    quotas: TenantQuota
    created_at: str
    updated_at: str
    deleted_at: Optional[str] = None


def tenant_to_response(tenant: Tenant) -> TenantResponse:
    """Convert Tenant model to response."""
    return TenantResponse(
        id=tenant.id,
        name=tenant.name,
        display_name=tenant.display_name,
        tier=tenant.tier,
        status=tenant.status,
        settings=tenant.settings,
        quotas=tenant.quotas,
        created_at=tenant.created_at.isoformat(),
        updated_at=tenant.updated_at.isoformat(),
        deleted_at=tenant.deleted_at.isoformat() if tenant.deleted_at else None,
    )


@router.post("", response_model=TenantResponse, status_code=status.HTTP_201_CREATED)
async def create_tenant(
    request: TenantCreateRequest,
    access_context: AccessContext = Depends(lambda: None),
):
    """Create a new tenant (admin only)."""
    # TODO: Check admin role
    # TODO: Check if tenant ID already exists
    # TODO: Create tenant in database
    # TODO: Initialize default quotas based on tier

    raise HTTPException(status_code=501, detail="Not implemented")


@router.get("", response_model=list[TenantResponse])
async def list_tenants(
    limit: int = 100,
    offset: int = 0,
    access_context: AccessContext = Depends(lambda: None),
):
    """List all tenants (admin only)."""
    # TODO: Check admin role
    # TODO: Implement pagination
    raise HTTPException(status_code=501, detail="Not implemented")


@router.get("/{tenant_id}", response_model=TenantResponse)
async def get_tenant(
    tenant_id: str,
    access_context: AccessContext = Depends(lambda: None),
):
    """Get tenant by ID."""
    # TODO: Check if user has access to this tenant (admin or same tenant)
    # TODO: Implement actual retrieval
    raise HTTPException(status_code=501, detail="Not implemented")


@router.patch("/{tenant_id}", response_model=TenantResponse)
async def update_tenant(
    tenant_id: str,
    request: TenantUpdateRequest,
    access_context: AccessContext = Depends(lambda: None),
):
    """Update tenant configuration (admin only)."""
    # TODO: Check admin role
    # TODO: Implement actual update
    raise HTTPException(status_code=501, detail="Not implemented")


@router.delete("/{tenant_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tenant(
    tenant_id: str,
    hard: bool = False,
    access_context: AccessContext = Depends(lambda: None),
):
    """Delete a tenant (soft delete by default, hard delete with confirmation)."""
    # TODO: Check admin role
    # TODO: Check for existing data if hard delete
    # TODO: Implement soft/hard delete
    raise HTTPException(status_code=501, detail="Not implemented")


@router.get("/{tenant_id}/quotas")
async def get_tenant_quotas(
    tenant_id: str,
    access_context: AccessContext = Depends(lambda: None),
):
    """Get current quota usage for a tenant."""
    # TODO: Check access
    # TODO: Return actual quota usage
    raise HTTPException(status_code=501, detail="Not implemented")