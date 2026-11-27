"""Centralized ORM model exports for Alembic auto-discovery and circular-import safety."""

from core.database import Base
from core.models.abuse_report import AbuseReport
from core.models.api_key import ApiKey
from core.models.blocked_domain import BlockedDomain
from core.models.custom_domain import CustomDomain
from core.models.link_ab_variant import LinkAbVariant
from core.models.link_routing_rule import LinkRoutingRule
from core.models.password_reset_token import PasswordResetToken
from core.models.short_url import ShortUrl
from core.models.short_url_tag import ShortUrlTag
from core.models.tag import Tag
from core.models.url_click import UrlClick
from core.models.user import User

__all__ = [
    "Base",
    "User",
    "CustomDomain",
    "ShortUrl",
    "LinkRoutingRule",
    "LinkAbVariant",
    "Tag",
    "ShortUrlTag",
    "UrlClick",
    "ApiKey",
    "PasswordResetToken",
    "BlockedDomain",
    "AbuseReport",
]
