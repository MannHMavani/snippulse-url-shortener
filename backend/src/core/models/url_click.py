"""UrlClick ORM model for non-blocking analytics events."""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.helpers.base import utc_now

BIGINT_TYPE = BigInteger().with_variant(Integer, "sqlite")


class UrlClick(Base):
    """Individual redirect click telemetry stored with privacy-safe IP hashes."""

    __tablename__ = "url_clicks"
    __table_args__ = (
        Index("ix_url_clicks_link_clicked_at", "short_url_id", "clicked_at"),
        Index("ix_url_clicks_link_ip_hash", "short_url_id", "ip_hash"),
        Index("ix_url_clicks_clicked_at_id", "clicked_at", "id"),
        Index(
            "ix_url_clicks_analytics_cover",
            "short_url_id",
            "clicked_at",
            postgresql_include=[
                "ip_hash",
                "referrer_domain",
                "browser",
                "os",
                "device_type",
                "country",
                "source",
                "route_label",
            ],
        ),
        {"extend_existing": True},
    )

    id: Mapped[int] = mapped_column(BIGINT_TYPE, primary_key=True, autoincrement=True)
    short_url_id: Mapped[int] = mapped_column(
        BIGINT_TYPE,
        ForeignKey("short_urls.id", ondelete="CASCADE"),
        nullable=False,
    )
    clicked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    referrer_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    browser: Mapped[str] = mapped_column(String(64), default="Unknown", nullable=False)
    os: Mapped[str] = mapped_column(String(64), default="Unknown", nullable=False)
    device_type: Mapped[str] = mapped_column(String(32), default="Other", nullable=False)
    ip_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    country: Mapped[str | None] = mapped_column(String(8), nullable=True)
    source: Mapped[str] = mapped_column(
        String(16), default="direct", server_default="direct", nullable=False
    )
    route_label: Mapped[str | None] = mapped_column(String(80), nullable=True)
