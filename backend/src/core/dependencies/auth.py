"""Re-exported authentication and API key dependencies per Ax-Stitch core layout."""

from auth.dependencies import (
    get_current_user,
    get_optional_user,
    require_admin_user,
    require_csrf,
    require_csrf_unless_api_key,
    require_user_or_api_key,
)

__all__ = [
    "get_current_user",
    "get_optional_user",
    "require_admin_user",
    "require_csrf",
    "require_csrf_unless_api_key",
    "require_user_or_api_key",
]
