"""FastAPI routes for link CRUD, claiming, CSV export, QR Studio, abuse, and redirects."""

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Path,
    Query,
    Request,
    Response,
    UploadFile,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from apps.links.schemas import (
    AbuseReportRequest,
    BulkLinksRequest,
    BulkQrZipRequest,
    ClaimLinksRequest,
    CreateLinkRequest,
    FetchMetadataRequest,
    LinkConsumeRequest,
    LinkStatusFilter,
    LinkUnlockRequest,
    QrEccLevel,
    QrFormat,
    QrPresetLogo,
    UpdateLinkRequest,
)
from apps.links.services import (
    _validate_logo_upload,
    bulk_update_user_links,
    claim_anonymous_links,
    consume_one_time_link,
    create_short_link,
    delete_user_link,
    delete_user_tag,
    export_bulk_qr_zip,
    export_user_links_csv,
    fetch_link_metadata,
    get_link_gate_info,
    get_owned_link_qr,
    get_public_link_qr,
    get_user_link,
    import_links_csv,
    list_user_links,
    list_user_tags,
    resolve_and_redirect,
    submit_abuse_report,
    unlock_protected_link,
    update_user_link,
)
from core.config import settings
from core.database import get_async_db, get_async_session_factory
from core.dependencies.auth import (
    get_optional_user,
    require_csrf,
    require_csrf_unless_api_key,
    require_user_or_api_key,
)
from core.dependencies.rate_limit import (
    rate_limit_create,
    rate_limit_metadata_fetch,
    rate_limit_redirect,
)
from core.helpers.base import extract_client_ip
from core.models import User
from core.redis import get_redis
from core.response import APIResponse

router = APIRouter(prefix="/links", tags=["Links"])
redirect_router = APIRouter(tags=["Redirect"])


@router.post(
    "",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(rate_limit_create()), Depends(require_csrf_unless_api_key)],
)
async def create_link(
    payload: CreateLinkRequest,
    request: Request,
    current_user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Create a short link anonymously, via session cookie, or via scoped API key."""
    return await create_short_link(
        db,
        redis_client,
        payload,
        current_user,
        extract_client_ip(request),
    )


@router.get("", include_in_schema=settings.openapi_enabled)
async def list_links(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    search: str | None = Query(default=None, max_length=200),
    status: LinkStatusFilter = Query(default="all"),
    tag: str | None = Query(default=None, max_length=40),
    current_user: User = Depends(require_user_or_api_key("links:read")),
    db: AsyncSession = Depends(get_async_db),
) -> APIResponse:
    """List owned short links with search, status, and tag filters."""
    return await list_user_links(
        db,
        current_user.id,
        limit=limit,
        offset=offset,
        search=search,
        status_filter=status,
        tag=tag,
    )


@router.get("/export", include_in_schema=settings.openapi_enabled)
async def export_links(
    current_user: User = Depends(require_user_or_api_key("links:read")),
    db: AsyncSession = Depends(get_async_db),
) -> Response:
    """Export all owned short links as formula-injection-safe CSV."""
    return await export_user_links_csv(db, current_user.id)


@router.post(
    "/claim",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(require_csrf_unless_api_key)],
)
async def claim_links(
    payload: ClaimLinksRequest,
    current_user: User = Depends(require_user_or_api_key("links:write")),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Claim anonymous short links into the authenticated account using claim tokens."""
    return await claim_anonymous_links(db, current_user.id, payload, redis_client=redis_client)


@router.post(
    "/bulk",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(require_csrf_unless_api_key)],
)
async def bulk_update_links(
    payload: BulkLinksRequest,
    current_user: User = Depends(require_user_or_api_key("links:write")),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Bulk pause, resume, or soft-delete owned short links and invalidate Redis caches."""
    return await bulk_update_user_links(db, redis_client, current_user.id, payload)


@router.post(
    "/import",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(rate_limit_create()), Depends(require_csrf_unless_api_key)],
)
async def import_csv_links(
    file: UploadFile = File(...),
    current_user: User = Depends(require_user_or_api_key("links:write")),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Batch-create up to 250 short links from a CSV file with partial-success reporting."""
    return await import_links_csv(db, redis_client, current_user.id, file)


@router.post(
    "/qr-zip",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(require_csrf_unless_api_key)],
)
async def bulk_qr_zip(
    payload: BulkQrZipRequest,
    current_user: User = Depends(require_user_or_api_key("links:read")),
    db: AsyncSession = Depends(get_async_db),
) -> Response:
    """Download a ZIP archive of QR codes for selected owned links."""
    return await export_bulk_qr_zip(db, current_user.id, payload)


@router.get("/tags", include_in_schema=settings.openapi_enabled)
async def list_tags(
    current_user: User = Depends(require_user_or_api_key("links:read")),
    db: AsyncSession = Depends(get_async_db),
) -> APIResponse:
    """List all campaign tags belonging to the authenticated user."""
    return await list_user_tags(db, current_user.id)


@router.delete(
    "/tags/{tag_id}",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(require_csrf_unless_api_key)],
)
async def delete_tag(
    tag_id: int = Path(ge=1, le=9_223_372_036_854_775_807),
    current_user: User = Depends(require_user_or_api_key("links:write")),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Delete an owned campaign tag."""
    return await delete_user_tag(db, redis_client, tag_id, current_user.id)


@router.post(
    "/report",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(rate_limit_create()), Depends(require_csrf)],
)
async def report_abuse(
    payload: AbuseReportRequest,
    request: Request,
    db: AsyncSession = Depends(get_async_db),
) -> APIResponse:
    """Submit a public abuse/phishing report for a short code."""
    return await submit_abuse_report(db, payload, extract_client_ip(request))


@router.post(
    "/fetch-metadata",
    include_in_schema=settings.openapi_enabled,
    dependencies=[
        Depends(rate_limit_metadata_fetch()),
        Depends(require_user_or_api_key("links:write")),
        Depends(require_csrf_unless_api_key),
    ],
)
async def fetch_metadata(
    payload: FetchMetadataRequest,
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Safely fetch title and Open Graph metadata from a remote web page."""
    return await fetch_link_metadata(payload, db=db, redis_client=redis_client)


@router.get("/qr/{short_code}", include_in_schema=settings.openapi_enabled)
async def public_qr(
    short_code: str,
    format: QrFormat = Query(default="png"),
    size: int = Query(default=10, ge=4, le=20),
    fg: str = Query(default="#0F172A"),
    bg: str = Query(default="#FFFFFF"),
    ecc: QrEccLevel = Query(default="M"),
    preset_logo: QrPresetLogo = Query(default="none"),
    db: AsyncSession = Depends(get_async_db),
) -> Response:
    """Download customized QR code (PNG or SVG) for an active public short code."""
    return await get_public_link_qr(
        db,
        short_code,
        format,
        size=size,
        fg_color=fg,
        bg_color=bg,
        ecc=ecc,
        preset_logo=preset_logo,
    )


@router.post("/qr/{short_code}", include_in_schema=settings.openapi_enabled)
async def public_qr_with_logo(
    short_code: str,
    format: QrFormat = Form(default="png"),
    size: int = Form(default=10),
    fg: str = Form(default="#0F172A"),
    bg: str = Form(default="#FFFFFF"),
    ecc: QrEccLevel = Form(default="M"),
    preset_logo: QrPresetLogo = Form(default="none"),
    logo_file: UploadFile | None = File(default=None),
    db: AsyncSession = Depends(get_async_db),
) -> Response:
    """Generate and download customized QR code with custom logo overlay."""
    logo_bytes = await _validate_logo_upload(logo_file)
    return await get_public_link_qr(
        db,
        short_code,
        format,
        size=size,
        fg_color=fg,
        bg_color=bg,
        ecc=ecc,
        preset_logo=preset_logo,
        logo_bytes=logo_bytes,
    )


@router.get("/{short_code}/gate-info", include_in_schema=settings.openapi_enabled)
async def gate_info(
    short_code: str,
    request: Request,
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Fetch public gate metadata (title/gate_type) for unlock/burn screens."""
    return await get_link_gate_info(short_code, request, db, redis_client=redis_client)


@router.post(
    "/{short_code}/unlock",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(rate_limit_redirect())],
)
async def unlock_link(
    short_code: str,
    payload: LinkUnlockRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
    session_factory: async_sessionmaker[AsyncSession] = Depends(get_async_session_factory),
) -> APIResponse:
    """Verify link password, set 1-hour HttpOnly cookie, and return redirect destination."""
    return await unlock_protected_link(
        short_code,
        payload,
        request,
        background_tasks,
        db,
        redis_client,
        session_factory,
    )


@router.post(
    "/{short_code}/consume",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(rate_limit_redirect())],
)
async def consume_link(
    short_code: str,
    payload: LinkConsumeRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
    session_factory: async_sessionmaker[AsyncSession] = Depends(get_async_session_factory),
) -> APIResponse:
    """Consume a one-time link, incrementing click count to 1 and returning destination."""
    return await consume_one_time_link(
        short_code,
        payload,
        request,
        background_tasks,
        db,
        redis_client,
        session_factory,
    )


@router.get("/{link_id}", include_in_schema=settings.openapi_enabled)
async def get_link(
    link_id: int = Path(ge=1, le=9_223_372_036_854_775_807),
    current_user: User = Depends(require_user_or_api_key("links:read")),
    db: AsyncSession = Depends(get_async_db),
) -> APIResponse:
    """Fetch details of an owned short link."""
    return await get_user_link(db, link_id, current_user.id)


@router.patch(
    "/{link_id}",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(require_csrf_unless_api_key)],
)
async def update_link(
    link_id: int = Path(ge=1, le=9_223_372_036_854_775_807),
    payload: UpdateLinkRequest = ...,
    current_user: User = Depends(require_user_or_api_key("links:write")),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Edit an owned short link and invalidate Redis cache."""
    return await update_user_link(db, redis_client, link_id, current_user.id, payload)


@router.delete(
    "/{link_id}",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(require_csrf_unless_api_key)],
)
async def delete_link(
    link_id: int = Path(ge=1, le=9_223_372_036_854_775_807),
    current_user: User = Depends(require_user_or_api_key("links:write")),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Soft-delete an owned short link and invalidate Redis cache."""
    return await delete_user_link(db, redis_client, link_id, current_user.id)


@router.get("/{link_id}/qr", include_in_schema=settings.openapi_enabled)
async def owned_qr(
    link_id: int = Path(ge=1, le=9_223_372_036_854_775_807),
    format: QrFormat = Query(default="png"),
    size: int = Query(default=10, ge=4, le=20),
    fg: str = Query(default="#0F172A"),
    bg: str = Query(default="#FFFFFF"),
    ecc: QrEccLevel = Query(default="M"),
    preset_logo: QrPresetLogo = Query(default="none"),
    current_user: User = Depends(require_user_or_api_key("links:read")),
    db: AsyncSession = Depends(get_async_db),
) -> Response:
    """Download customized QR code (PNG or SVG) for an owned link."""
    return await get_owned_link_qr(
        db,
        link_id,
        current_user.id,
        format,
        size=size,
        fg_color=fg,
        bg_color=bg,
        ecc=ecc,
        preset_logo=preset_logo,
    )


@router.post("/{link_id}/qr", include_in_schema=settings.openapi_enabled)
async def owned_qr_with_logo(
    link_id: int = Path(ge=1, le=9_223_372_036_854_775_807),
    format: QrFormat = Form(default="png"),
    size: int = Form(default=10),
    fg: str = Form(default="#0F172A"),
    bg: str = Form(default="#FFFFFF"),
    ecc: QrEccLevel = Form(default="M"),
    preset_logo: QrPresetLogo = Form(default="none"),
    logo_file: UploadFile | None = File(default=None),
    current_user: User = Depends(require_user_or_api_key("links:read")),
    db: AsyncSession = Depends(get_async_db),
) -> Response:
    """Generate and download customized QR code with custom logo overlay for an owned link."""
    logo_bytes = await _validate_logo_upload(logo_file)
    return await get_owned_link_qr(
        db,
        link_id,
        current_user.id,
        format,
        size=size,
        fg_color=fg,
        bg_color=bg,
        ecc=ecc,
        preset_logo=preset_logo,
        logo_bytes=logo_bytes,
    )


@redirect_router.get(
    "/{short_code}",
    include_in_schema=False,
    dependencies=[Depends(rate_limit_redirect())],
)
async def redirect_short_code(
    short_code: str,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
    session_factory: async_sessionmaker[AsyncSession] = Depends(get_async_session_factory),
) -> Response:
    """Resolve short code and return 302 temporary redirect, OG html card, or 423 gate."""
    return await resolve_and_redirect(
        short_code,
        request,
        background_tasks,
        db,
        redis_client,
        session_factory,
    )
