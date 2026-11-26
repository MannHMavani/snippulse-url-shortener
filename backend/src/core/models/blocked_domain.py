"""Blocked malicious domain ORM model."""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.helpers.base import utc_now

BIGINT_TYPE = BigInteger().with_variant(Integer, "sqlite")


class BlockedDomain(Base):
    """Dynamic domain blocklist preventing phishing/malware destinations."""

    __tablename__ = "blocked_domains"
    __table_args__ = {"extend_existing": True}

    id: Mapped[int] = mapped_column(BIGINT_TYPE, primary_key=True, autoincrement=True)
    domain: Mapped[str] = mapped_column(String(253), unique=True, index=True, nullable=False)
    reason: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
