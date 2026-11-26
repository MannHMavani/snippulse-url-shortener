"""Helper functions for domain normalization and matching."""

import ipaddress
from urllib.parse import urlsplit

from core.config import settings
from core.constants.messages.validation_errors.admin import MESSAGE_ERROR_DOMAIN_INVALID
from core.response import APIBadRequest

_BLOCKED_INTERNAL_DOMAINS = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "ip6-localhost",
        "ip6-loopback",
        "metadata",
        "metadata.google.internal",
        "169.254.169.254",
    }
)

_BLOCKED_INTERNAL_SUFFIXES = (
    ".local",
    ".internal",
    ".localhost",
    ".localdomain",
    ".arpa",
)


def normalize_domain(raw_domain: str) -> str:
    """Validate and normalize a user-provided domain for the blocklist.

    Strips schemes (http/https), paths, whitespace, and leading wildcard prefixes.
    Rejects IP literals, private networks, and internal hostnames.
    """
    cleaned = (raw_domain or "").strip().lower()
    if not cleaned:
        raise APIBadRequest(MESSAGE_ERROR_DOMAIN_INVALID, error_code="INVALID_DOMAIN")

    # If scheme was accidentally included, extract host
    if "://" in cleaned:
        try:
            parsed = urlsplit(cleaned)
            cleaned = (parsed.hostname or "").strip().lower()
        except ValueError as exc:
            raise APIBadRequest(MESSAGE_ERROR_DOMAIN_INVALID, error_code="INVALID_DOMAIN") from exc

    # Remove path/port if user pasted something like domain.com/path or domain.com:80
    if "/" in cleaned:
        cleaned = cleaned.split("/", 1)[0].strip()
    if ":" in cleaned and not cleaned.startswith("["):
        cleaned = cleaned.split(":", 1)[0].strip()

    # Strip leading wildcards like *.example.com or leading dot .example.com
    if cleaned.startswith("*."):
        cleaned = cleaned[2:].strip()
    cleaned = cleaned.lstrip(".")
    cleaned = cleaned.rstrip(".")

    if not cleaned or len(cleaned) > 253:
        raise APIBadRequest(MESSAGE_ERROR_DOMAIN_INVALID, error_code="INVALID_DOMAIN")

    if cleaned in _BLOCKED_INTERNAL_DOMAINS or cleaned.endswith(_BLOCKED_INTERNAL_SUFFIXES):
        raise APIBadRequest(MESSAGE_ERROR_DOMAIN_INVALID, error_code="INVALID_DOMAIN")

    if cleaned in settings.internal_hosts:
        raise APIBadRequest(MESSAGE_ERROR_DOMAIN_INVALID, error_code="INVALID_DOMAIN")

    # Reject IP literals (blocklist stores domain names)
    try:
        ipaddress.ip_address(cleaned)
        raise APIBadRequest(MESSAGE_ERROR_DOMAIN_INVALID, error_code="INVALID_DOMAIN")
    except ValueError:
        pass

    # IDNA syntax check
    try:
        ascii_host = cleaned.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise APIBadRequest(MESSAGE_ERROR_DOMAIN_INVALID, error_code="INVALID_DOMAIN") from exc

    if "." not in ascii_host or ".." in ascii_host:
        raise APIBadRequest(MESSAGE_ERROR_DOMAIN_INVALID, error_code="INVALID_DOMAIN")

    # Validate individual labels
    labels = ascii_host.split(".")
    for label in labels:
        if not label or len(label) > 63 or label.startswith("-") or label.endswith("-"):
            raise APIBadRequest(MESSAGE_ERROR_DOMAIN_INVALID, error_code="INVALID_DOMAIN")
        if not all(ch.isalnum() or ch == "-" for ch in label):
            raise APIBadRequest(MESSAGE_ERROR_DOMAIN_INVALID, error_code="INVALID_DOMAIN")

    return cleaned


def host_matches_domain(host: str, blocked_domain: str) -> bool:
    """Return True if host is an exact match or subdomain of blocked_domain."""
    h = host.rstrip(".").lower()
    b = blocked_domain.rstrip(".").lower()
    return h == b or h.endswith(f".{b}")
