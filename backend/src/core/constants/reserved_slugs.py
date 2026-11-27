"""Reserved slugs, Base62 alphabet, and serialization constants."""

STRING_JSON = "json"
BASE62_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
SHORT_CODE_LENGTH = 7

RESERVED_SLUGS: frozenset[str] = frozenset(
    {
        "api",
        "auth",
        "login",
        "register",
        "logout",
        "forgot-password",
        "reset-password",
        "report",
        "dashboard",
        "link-unavailable",
        "health",
        "docs",
        "redoc",
        "openapi.json",
        "favicon.ico",
        "robots.txt",
        "sitemap.xml",
        "_next",
        "static",
        "assets",
        "v1",
        "v2",
        "v3",
        "admin",
        "settings",
        "analytics",
        "links",
        "qr",
        "unlock",
        "burn-confirm",
    }
)
