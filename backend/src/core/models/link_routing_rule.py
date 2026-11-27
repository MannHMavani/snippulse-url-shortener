"""LinkRoutingRule ORM model for Geo, OS, and Device conditional redirects."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.helpers.base import utc_now

BIGINT_TYPE = BigInteger().with_variant(Integer, "sqlite")


class LinkRoutingRule(Base):
    """Ordered conditional redirect rule attached to a ShortUrl."""

    __tablename__ = "link_routing_rules"
    __table_args__ = (
        Index("ix_link_routing_rules_link_priority", "short_url_id", "priority"),
        {"extend_existing": True},
    )

    id: Mapped[int] = mapped_column(BIGINT_TYPE, primary_key=True, autoincrement=True)
    short_url_id: Mapped[int] = mapped_column(
        BIGINT_TYPE,
        ForeignKey("short_urls.id", ondelete="CASCADE"),
        nullable=False,
    )
    priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    countries: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    os_list: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    device_types: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    target_url: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    def to_cache_dict(self) -> dict[str, Any]:
        """Serialize rule for Redis redirect cache."""
        return {
            "priority": self.priority,
            "label": self.label,
            "countries": list(self.countries or []),
            "os_list": list(self.os_list or []),
            "device_types": list(self.device_types or []),
            "target_url": self.target_url,
        }
