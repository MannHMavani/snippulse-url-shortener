"""Tag ORM model for campaign grouping."""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.helpers.base import utc_now

BIGINT_TYPE = BigInteger().with_variant(Integer, "sqlite")


class Tag(Base):
    """User-scoped campaign tag."""

    __tablename__ = "tags"
    __table_args__ = (
        Index("ix_tags_user_id", "user_id"),
        UniqueConstraint("user_id", "name", name="uq_tags_user_name"),
        {"extend_existing": True},
    )

    id: Mapped[int] = mapped_column(BIGINT_TYPE, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BIGINT_TYPE,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(40), nullable=False)
    color: Mapped[str] = mapped_column(
        String(16), default="#6366F1", server_default="#6366F1", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
