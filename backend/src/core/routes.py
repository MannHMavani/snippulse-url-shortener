"""Master FastAPI router aggregator and API versioning."""

from fastapi import APIRouter

from apps.admin.routes import router as admin_router
from apps.analytics.routes import router as analytics_router
from apps.domains.routes import router as domains_router
from apps.links.routes import redirect_router
from apps.links.routes import router as links_router
from auth.routes import router as auth_router
from core.config import settings
from core.constants.messages.success.common import MESSAGE_SUCCESS_HEALTH_OK
from core.response import APIResponse

router_v1 = APIRouter(prefix=f"/api/{settings.API_VERSION}")


@router_v1.get("/health", tags=["Health"], include_in_schema=settings.openapi_enabled)
async def health_check() -> APIResponse:
    """Readiness probe endpoint."""
    return APIResponse(
        message=MESSAGE_SUCCESS_HEALTH_OK,
        data={"status": "ok", "version": settings.API_VERSION},
    )


router_v1.include_router(auth_router)
router_v1.include_router(links_router)
router_v1.include_router(domains_router)
router_v1.include_router(analytics_router)
router_v1.include_router(admin_router)

__all__ = ["router_v1", "redirect_router"]
