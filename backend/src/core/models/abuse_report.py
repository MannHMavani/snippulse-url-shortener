"""Abuse report ORM model."""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.helpers.base import utc_now

BIGINT_TYPE = BigInteger().with_variant(Integer, "sqlite")


class AbuseReport(Base):
    """Visitor-submitted abuse/phishing report for a short link."""

    __tablename__ = "abuse_reports"
    __table_args__ = (
        Index("ix_abuse_reports_short_code_created", "short_code", "created_at"),
        Index("ix_abuse_reports_status_created", "status", "created_at"),
        {"extend_existing": True},
    )

    id: Mapped[int] = mapped_column(BIGINT_TYPE, primary_key=True, autoincrement=True)
    short_url_id: Mapped[int | None] = mapped_column(
        BIGINT_TYPE,
        ForeignKey("short_urls.id", ondelete="SET NULL"),
        nullable=True,
    )
    short_code: Mapped[str] = mapped_column(String(64), nullable=False)
    reason: Mapped[str] = mapped_column(String(100), nullable=False)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    reporter_ip_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        default="open",
        server_default="open",
        nullable=False,
    )
    reviewed_by_id: Mapped[int | None] = mapped_column(
        BIGINT_TYPE,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    resolution_note: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
