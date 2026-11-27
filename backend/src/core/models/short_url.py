"""ShortUrl ORM model."""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.helpers.base import utc_now

BIGINT_TYPE = BigInteger().with_variant(Integer, "sqlite")


class ShortUrl(Base):
    """Shortened URL entity supporting anonymous, authenticated, and branded domain ownership."""

    __tablename__ = "short_urls"
    __table_args__ = (
        Index("ix_short_urls_short_code", "short_code"),
        Index("ix_short_urls_domain_id", "domain_id"),
        Index("ix_short_urls_user_deleted_created", "user_id", "deleted", "created_at"),
        Index(
            "ix_short_urls_user_active_created_id",
            "user_id",
            "created_at",
            "id",
            postgresql_where=text("deleted = false"),
            sqlite_where=text("deleted = 0"),
        ),
        Index(
            "ux_short_urls_default_code",
            "short_code",
            unique=True,
            postgresql_where=text("domain_id IS NULL"),
            sqlite_where=text("domain_id IS NULL"),
        ),
        Index(
            "ux_short_urls_domain_code",
            "domain_id",
            "short_code",
            unique=True,
            postgresql_where=text("domain_id IS NOT NULL"),
            sqlite_where=text("domain_id IS NOT NULL"),
        ),
        {"extend_existing": True},
    )

    id: Mapped[int] = mapped_column(BIGINT_TYPE, primary_key=True, autoincrement=True)
    short_code: Mapped[str] = mapped_column(String(64), nullable=False)
    domain_id: Mapped[int | None] = mapped_column(
        BIGINT_TYPE,
        ForeignKey("custom_domains.id", ondelete="RESTRICT"),
        nullable=True,
    )
    original_url: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    is_custom_alias: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
        nullable=False,
    )
    user_id: Mapped[int | None] = mapped_column(
        BIGINT_TYPE,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default="true",
        nullable=False,
    )
    activates_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    max_clicks: Mapped[int | None] = mapped_column(Integer, nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    password_version: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    is_one_time: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    og_title: Mapped[str | None] = mapped_column(String(120), nullable=True)
    og_description: Mapped[str | None] = mapped_column(String(300), nullable=True)
    og_image_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    routing_mode: Mapped[str] = mapped_column(
        String(16), default="standard", server_default="standard", nullable=False
    )
    claim_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    click_count: Mapped[int] = mapped_column(
        BigInteger,
        default=0,
        server_default="0",
        nullable=False,
    )
    last_clicked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )
