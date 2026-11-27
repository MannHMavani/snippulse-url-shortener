"""Add password protection, burn mode, OG overrides, and click source attribution.

Revision ID: 0007_tier1_link_features
Revises: 0006_performance_indexes
Create Date: 2026-11-27 10:45:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007_tier1_link_features"
down_revision: str | Sequence[str] | None = "0006_performance_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("short_urls", sa.Column("password_hash", sa.String(length=255), nullable=True))
    op.add_column(
        "short_urls",
        sa.Column("password_version", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "short_urls",
        sa.Column("is_one_time", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column("short_urls", sa.Column("og_title", sa.String(length=120), nullable=True))
    op.add_column("short_urls", sa.Column("og_description", sa.String(length=300), nullable=True))
    op.add_column("short_urls", sa.Column("og_image_url", sa.String(length=2048), nullable=True))

    op.add_column(
        "url_clicks",
        sa.Column("source", sa.String(length=16), server_default="direct", nullable=False),
    )

    op.drop_index("ix_url_clicks_analytics_cover", table_name="url_clicks")
    op.create_index(
        "ix_url_clicks_analytics_cover",
        "url_clicks",
        ["short_url_id", "clicked_at"],
        unique=False,
        postgresql_include=[
            "ip_hash",
            "referrer_domain",
            "browser",
            "os",
            "device_type",
            "country",
            "source",
        ],
    )


def downgrade() -> None:
    op.drop_index("ix_url_clicks_analytics_cover", table_name="url_clicks")
    op.create_index(
        "ix_url_clicks_analytics_cover",
        "url_clicks",
        ["short_url_id", "clicked_at"],
        unique=False,
        postgresql_include=[
            "ip_hash",
            "referrer_domain",
            "browser",
            "os",
            "device_type",
            "country",
        ],
    )
    op.drop_column("url_clicks", "source")
    op.drop_column("short_urls", "og_image_url")
    op.drop_column("short_urls", "og_description")
    op.drop_column("short_urls", "og_title")
    op.drop_column("short_urls", "is_one_time")
    op.drop_column("short_urls", "password_version")
    op.drop_column("short_urls", "password_hash")
