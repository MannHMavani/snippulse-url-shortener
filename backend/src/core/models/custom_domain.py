"""CustomDomain ORM model for branded domains."""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.helpers.base import utc_now

BIGINT_TYPE = BigInteger().with_variant(Integer, "sqlite")


class CustomDomain(Base):
    """Custom domain entity for branded link namespaces."""

    __tablename__ = "custom_domains"
    __table_args__ = (
        Index("ix_custom_domains_user_id", "user_id"),
        Index(
            "ix_custom_domains_user_active_created",
            "user_id",
            "created_at",
            postgresql_where=text("deleted = false"),
            sqlite_where=text("deleted = 0"),
        ),
        Index(
            "ux_custom_domains_verified_domain",
            "domain",
            unique=True,
            postgresql_where=text("is_verified = true AND deleted = false"),
            sqlite_where=text("is_verified = 1 AND deleted = 0"),
        ),
        Index(
            "ux_custom_domains_user_active_domain",
            "user_id",
            "domain",
            unique=True,
            postgresql_where=text("deleted = false"),
            sqlite_where=text("deleted = 0"),
        ),
        {"extend_existing": True},
    )

    id: Mapped[int] = mapped_column(BIGINT_TYPE, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BIGINT_TYPE,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    domain: Mapped[str] = mapped_column(String(253), nullable=False)
    verification_token: Mapped[str] = mapped_column(String(64), nullable=False)
    is_verified: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
        nullable=False,
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_check_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default="true",
        nullable=False,
    )
    root_redirect_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    custom_404_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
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
