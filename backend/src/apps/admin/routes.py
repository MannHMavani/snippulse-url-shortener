"""FastAPI routes for admin moderation, blocklist management, and URL safety scanning."""

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from apps.admin.schemas import (
    AddBlockedDomainRequest,
    ModerateReportRequest,
    SafetyScanRequest,
)
from apps.admin.services import (
    add_blocked_domain,
    get_admin_overview,
    list_abuse_reports,
    list_blocked_domains,
    moderate_abuse_report,
    remove_blocked_domain,
    run_safety_scan,
)
from auth.dependencies import require_admin_user, require_csrf
from core.config import settings
from core.constants.messages.success.admin import (
    MESSAGE_SUCCESS_ADMIN_OVERVIEW_FETCHED,
    MESSAGE_SUCCESS_BLOCKED_DOMAINS_FETCHED,
    MESSAGE_SUCCESS_DOMAIN_BLOCKED,
    MESSAGE_SUCCESS_DOMAIN_UNBLOCKED,
    MESSAGE_SUCCESS_MODERATION_APPLIED,
    MESSAGE_SUCCESS_REPORTS_FETCHED,
    MESSAGE_SUCCESS_SAFETY_SCAN_COMPLETED,
)
from core.database import get_async_db
from core.models import User
from core.redis import get_redis
from core.response import APIResponse

router = APIRouter(
    prefix="/admin",
    tags=["Admin"],
    dependencies=[Depends(require_admin_user)],
)


@router.get(
    "/overview",
    include_in_schema=settings.openapi_enabled,
)
async def get_overview_endpoint(
    db: AsyncSession = Depends(get_async_db),
) -> APIResponse:
    """Retrieve system-wide abuse triage counts and threat protection status."""
    data = await get_admin_overview(db)
    return APIResponse(
        message=MESSAGE_SUCCESS_ADMIN_OVERVIEW_FETCHED,
        data=data.model_dump(mode="json"),
    )


@router.get(
    "/reports",
    include_in_schema=settings.openapi_enabled,
)
async def list_reports_endpoint(
    status: str = Query(default="open"),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_async_db),
) -> APIResponse:
    """List paginated abuse reports with optional status and text search filtering."""
    data = await list_abuse_reports(
        db=db,
        status=status,
        search=search,
        limit=limit,
        offset=offset,
    )
    return APIResponse(
        message=MESSAGE_SUCCESS_REPORTS_FETCHED,
        data=data.model_dump(mode="json"),
    )


@router.post(
    "/reports/{report_id}/moderate",
    dependencies=[Depends(require_csrf)],
    include_in_schema=settings.openapi_enabled,
)
async def moderate_report_endpoint(
    report_id: int,
    payload: ModerateReportRequest,
    current_admin: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_async_db),
    redis_client: Any = Depends(get_redis),
) -> APIResponse:
    """Execute moderation action (pause, delete+block, dismiss) on reported short code."""
    data = await moderate_abuse_report(
        db=db,
        redis_client=redis_client,
        report_id=report_id,
        payload=payload,
        admin_user=current_admin,
    )
    return APIResponse(
        message=MESSAGE_SUCCESS_MODERATION_APPLIED,
        data=data.model_dump(mode="json"),
    )


@router.get(
    "/blocked-domains",
    include_in_schema=settings.openapi_enabled,
)
async def list_blocked_domains_endpoint(
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_async_db),
) -> APIResponse:
    """List configured blocked domain patterns."""
    data = await list_blocked_domains(
        db=db,
        search=search,
        limit=limit,
        offset=offset,
    )
    return APIResponse(
        message=MESSAGE_SUCCESS_BLOCKED_DOMAINS_FETCHED,
        data=data.model_dump(mode="json"),
    )


@router.post(
    "/blocked-domains",
    dependencies=[Depends(require_csrf)],
    include_in_schema=settings.openapi_enabled,
)
async def add_blocked_domain_endpoint(
    payload: AddBlockedDomainRequest,
    db: AsyncSession = Depends(get_async_db),
    redis_client: Any = Depends(get_redis),
) -> APIResponse:
    """Add domain pattern to blocklist with optional retroactive link pausing."""
    data = await add_blocked_domain(
        db=db,
        redis_client=redis_client,
        payload=payload,
    )
    return APIResponse(
        message=MESSAGE_SUCCESS_DOMAIN_BLOCKED,
        data=data.model_dump(mode="json"),
    )


@router.delete(
    "/blocked-domains/{domain_id}",
    dependencies=[Depends(require_csrf)],
    include_in_schema=settings.openapi_enabled,
)
async def remove_blocked_domain_endpoint(
    domain_id: int,
    db: AsyncSession = Depends(get_async_db),
    redis_client: Any = Depends(get_redis),
) -> APIResponse:
    """Remove a domain pattern from the blocklist."""
    await remove_blocked_domain(db=db, domain_id=domain_id, redis_client=redis_client)
    return APIResponse(
        message=MESSAGE_SUCCESS_DOMAIN_UNBLOCKED,
        data={"unblocked": True},
    )


@router.post(
    "/safety-scan",
    dependencies=[Depends(require_csrf)],
    include_in_schema=settings.openapi_enabled,
)
async def safety_scan_endpoint(
    payload: SafetyScanRequest,
    db: AsyncSession = Depends(get_async_db),
    redis_client: Any = Depends(get_redis),
) -> APIResponse:
    """On-demand URL or report threat inspection breakdown."""
    data = await run_safety_scan(
        db=db,
        redis_client=redis_client,
        payload=payload,
    )
    return APIResponse(
        message=MESSAGE_SUCCESS_SAFETY_SCAN_COMPLETED,
        data=data.model_dump(mode="json"),
    )
