"""Add performance covering, partial, and pg_trgm search indexes.

Revision ID: 0006_performance_indexes
Revises: 0005_google_oauth
Create Date: 2026-11-26 16:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006_performance_indexes"
down_revision: str | Sequence[str] | None = "0005_google_oauth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_short_urls_user_active_created_id",
        "short_urls",
        ["user_id", "created_at", "id"],
        unique=False,
        postgresql_where=sa.text("deleted = false"),
    )
    op.create_index(
        "ix_custom_domains_user_active_created",
        "custom_domains",
        ["user_id", "created_at"],
        unique=False,
        postgresql_where=sa.text("deleted = false"),
    )
    op.create_index(
        "ix_url_clicks_clicked_at_id",
        "url_clicks",
        ["clicked_at", "id"],
        unique=False,
    )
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

    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_short_urls_short_code_trgm "
        "ON short_urls USING gin (short_code gin_trgm_ops) WHERE deleted = false;"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_short_urls_original_url_trgm "
        "ON short_urls USING gin (original_url gin_trgm_ops) WHERE deleted = false;"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_short_urls_title_trgm "
        "ON short_urls USING gin (title gin_trgm_ops) WHERE deleted = false AND title IS NOT NULL;"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_short_urls_title_trgm;")
    op.execute("DROP INDEX IF EXISTS ix_short_urls_original_url_trgm;")
    op.execute("DROP INDEX IF EXISTS ix_short_urls_short_code_trgm;")

    op.drop_index("ix_url_clicks_analytics_cover", table_name="url_clicks")
    op.drop_index("ix_url_clicks_clicked_at_id", table_name="url_clicks")
    op.drop_index("ix_custom_domains_user_active_created", table_name="custom_domains")
    op.drop_index("ix_short_urls_user_active_created_id", table_name="short_urls")
