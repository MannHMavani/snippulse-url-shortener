"""Custom domains and domain-scoped short URL uniqueness schema.

Revision ID: 0004_custom_domains
Revises: 0003_admin_moderation
Create Date: 2026-11-26 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_custom_domains"
down_revision: str | Sequence[str] | None = "0003_admin_moderation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Create custom_domains table
    op.create_table(
        "custom_domains",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("domain", sa.String(length=253), nullable=False),
        sa.Column("verification_token", sa.String(length=64), nullable=False),
        sa.Column("is_verified", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_check_error", sa.String(length=500), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("root_redirect_url", sa.String(length=2048), nullable=True),
        sa.Column("custom_404_url", sa.String(length=2048), nullable=True),
        sa.Column("deleted", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_custom_domains_user_id", "custom_domains", ["user_id"], unique=False)
    op.create_index(
        "ux_custom_domains_verified_domain",
        "custom_domains",
        ["domain"],
        unique=True,
        postgresql_where=sa.text("is_verified = true AND deleted = false"),
    )
    op.create_index(
        "ux_custom_domains_user_active_domain",
        "custom_domains",
        ["user_id", "domain"],
        unique=True,
        postgresql_where=sa.text("deleted = false"),
    )

    # 2. Add domain_id column to short_urls
    op.add_column("short_urls", sa.Column("domain_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        "fk_short_urls_domain_id_custom_domains",
        "short_urls",
        "custom_domains",
        ["domain_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_short_urls_domain_id", "short_urls", ["domain_id"], unique=False)

    # 3. Replace global unique index on short_urls.short_code with partial unique indexes
    op.drop_index("ix_short_urls_short_code", table_name="short_urls")
    op.create_index("ix_short_urls_short_code", "short_urls", ["short_code"], unique=False)
    op.create_index(
        "ux_short_urls_default_code",
        "short_urls",
        ["short_code"],
        unique=True,
        postgresql_where=sa.text("domain_id IS NULL"),
    )
    op.create_index(
        "ux_short_urls_domain_code",
        "short_urls",
        ["domain_id", "short_code"],
        unique=True,
        postgresql_where=sa.text("domain_id IS NOT NULL"),
    )

    # 4. Grant table privileges to application role
    op.execute(
        "DO $$ BEGIN "
        "IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'url_shortener_app') THEN "
        "  GRANT ALL PRIVILEGES ON TABLE custom_domains TO url_shortener_app; "
        "  GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO url_shortener_app; "
        "END IF; "
        "END $$;"
    )


def downgrade() -> None:
    op.drop_index("ux_short_urls_domain_code", table_name="short_urls")
    op.drop_index("ux_short_urls_default_code", table_name="short_urls")
    op.drop_index("ix_short_urls_short_code", table_name="short_urls")
    op.create_index("ix_short_urls_short_code", "short_urls", ["short_code"], unique=True)
    op.drop_index("ix_short_urls_domain_id", table_name="short_urls")
    op.drop_constraint("fk_short_urls_domain_id_custom_domains", "short_urls", type_="foreignkey")
    op.drop_column("short_urls", "domain_id")
    op.drop_index("ux_custom_domains_user_active_domain", table_name="custom_domains")
    op.drop_index("ux_custom_domains_verified_domain", table_name="custom_domains")
    op.drop_index("ix_custom_domains_user_id", table_name="custom_domains")
    op.drop_table("custom_domains")
