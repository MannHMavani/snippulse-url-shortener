"""ShortUrlTag association ORM model."""

from sqlalchemy import BigInteger, ForeignKey, Index, Integer
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base

BIGINT_TYPE = BigInteger().with_variant(Integer, "sqlite")


class ShortUrlTag(Base):
    """Many-to-many join between short_urls and tags."""

    __tablename__ = "short_url_tags"
    __table_args__ = (
        Index("ix_short_url_tags_tag_link", "tag_id", "short_url_id"),
        {"extend_existing": True},
    )

    short_url_id: Mapped[int] = mapped_column(
        BIGINT_TYPE,
        ForeignKey("short_urls.id", ondelete="CASCADE"),
        primary_key=True,
    )
    tag_id: Mapped[int] = mapped_column(
        BIGINT_TYPE,
        ForeignKey("tags.id", ondelete="CASCADE"),
        primary_key=True,
    )
