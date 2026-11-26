"""FastAPI routes for custom domain management and edge resolution."""

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from apps.domains.schemas import CreateCustomDomainRequest, UpdateCustomDomainRequest
from apps.domains.services import (
    create_custom_domain,
    delete_custom_domain,
    list_custom_domains,
    resolve_custom_domain_root,
    update_custom_domain,
    verify_custom_domain,
)
from core.config import settings
from core.database import get_async_db
from core.dependencies.auth import (
    require_csrf_unless_api_key,
    require_user_or_api_key,
)
from core.models import User
from core.redis import get_redis
from core.response import APIResponse

router = APIRouter(prefix="/domains", tags=["Custom Domains"])


@router.post(
    "",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(require_csrf_unless_api_key)],
)
async def register_domain(
    payload: CreateCustomDomainRequest,
    current_user: User = Depends(require_user_or_api_key("links:write")),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Register a new custom domain for branded links."""
    return await create_custom_domain(db, redis_client, current_user, payload)


@router.get("", include_in_schema=settings.openapi_enabled)
async def list_domains(
    verified_only: bool = Query(default=False),
    current_user: User = Depends(require_user_or_api_key("links:read")),
    db: AsyncSession = Depends(get_async_db),
) -> APIResponse:
    """List custom domains owned by caller with active link counts."""
    return await list_custom_domains(db, current_user, verified_only=verified_only)


@router.get("/resolve-root", include_in_schema=settings.openapi_enabled)
async def resolve_domain_root(
    host: str = Query(..., min_length=1, max_length=253),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Internal/edge helper resolving custom domain root redirect and custom 404 URL."""
    return await resolve_custom_domain_root(db, redis_client, host)


@router.post(
    "/{domain_id}/verify",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(require_csrf_unless_api_key)],
)
async def verify_domain(
    domain_id: int = Path(..., ge=1),
    current_user: User = Depends(require_user_or_api_key("links:write")),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Trigger TXT and CNAME DNS verification for an owned custom domain."""
    return await verify_custom_domain(db, redis_client, current_user, domain_id)


@router.patch(
    "/{domain_id}",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(require_csrf_unless_api_key)],
)
async def update_domain(
    payload: UpdateCustomDomainRequest,
    domain_id: int = Path(..., ge=1),
    current_user: User = Depends(require_user_or_api_key("links:write")),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Update custom domain status, root redirect, or custom 404 fallback."""
    return await update_custom_domain(db, redis_client, current_user, domain_id, payload)


@router.delete(
    "/{domain_id}",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(require_csrf_unless_api_key)],
)
async def remove_domain(
    domain_id: int = Path(..., ge=1),
    current_user: User = Depends(require_user_or_api_key("links:write")),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Soft-delete an owned custom domain and archive all attached short links."""
    return await delete_custom_domain(db, redis_client, current_user, domain_id)
