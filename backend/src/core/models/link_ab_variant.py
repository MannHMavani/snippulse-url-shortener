"""LinkAbVariant ORM model for weighted A/B split testing."""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.helpers.base import utc_now

BIGINT_TYPE = BigInteger().with_variant(Integer, "sqlite")


class LinkAbVariant(Base):
    """Weighted destination variant for A/B split-tested short links."""

    __tablename__ = "link_ab_variants"
    __table_args__ = (
        Index("ix_link_ab_variants_short_url_id", "short_url_id"),
        UniqueConstraint("short_url_id", "label", name="uq_link_ab_variants_link_label"),
        {"extend_existing": True},
    )

    id: Mapped[int] = mapped_column(BIGINT_TYPE, primary_key=True, autoincrement=True)
    short_url_id: Mapped[int] = mapped_column(
        BIGINT_TYPE,
        ForeignKey("short_urls.id", ondelete="CASCADE"),
        nullable=False,
    )
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    weight: Mapped[int] = mapped_column(Integer, nullable=False)
    target_url: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    def to_cache_dict(self) -> dict[str, Any]:
        """Serialize variant for Redis redirect cache."""
        return {
            "label": self.label,
            "weight": self.weight,
            "target_url": self.target_url,
        }
