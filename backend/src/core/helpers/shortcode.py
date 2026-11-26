"""CSPRNG Base62 short code generation and custom alias validation."""

import re
import secrets

from core.constants.messages.validation_errors.links import (
    MESSAGE_ERROR_ALIAS_FORMAT,
    MESSAGE_ERROR_ALIAS_RESERVED,
)
from core.constants.reserved_slugs import BASE62_ALPHABET, RESERVED_SLUGS, SHORT_CODE_LENGTH
from core.response import APIBadRequest

_ALIAS_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}[a-z0-9]$")


def generate_short_code(length: int = SHORT_CODE_LENGTH) -> str:
    """Generate a cryptographically random Base62 short code."""
    return "".join(secrets.choice(BASE62_ALPHABET) for _ in range(length))


def normalize_and_validate_alias(raw_alias: str) -> str:
    """Normalize and validate custom alias against pattern and reserved slugs."""
    alias = raw_alias.strip().lower()
    if not _ALIAS_PATTERN.match(alias):
        raise APIBadRequest(MESSAGE_ERROR_ALIAS_FORMAT, error_code="INVALID_ALIAS_FORMAT")
    if alias in RESERVED_SLUGS:
        raise APIBadRequest(MESSAGE_ERROR_ALIAS_RESERVED, error_code="RESERVED_ALIAS")
    return alias
