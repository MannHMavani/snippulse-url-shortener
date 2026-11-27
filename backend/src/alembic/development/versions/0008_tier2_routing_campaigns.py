"""Add smart routing rules, A/B variants, campaign tags, and click route_label.

Revision ID: 0008_tier2_routing_campaigns
Revises: 0007_tier1_link_features
Create Date: 2026-11-27 14:20:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008_tier2_routing_campaigns"
down_revision: str | Sequence[str] | None = "0007_tier1_link_features"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "short_urls",
        sa.Column("routing_mode", sa.String(length=16), server_default="standard", nullable=False),
    )
    op.add_column(
        "url_clicks",
        sa.Column("route_label", sa.String(length=80), nullable=True),
    )

    op.create_table(
        "link_routing_rules",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("short_url_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("label", sa.String(length=80), nullable=False),
        sa.Column("countries", sa.JSON(), nullable=False),
        sa.Column("os_list", sa.JSON(), nullable=False),
        sa.Column("device_types", sa.JSON(), nullable=False),
        sa.Column("target_url", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["short_url_id"], ["short_urls.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_link_routing_rules_link_priority",
        "link_routing_rules",
        ["short_url_id", "priority"],
    )

    op.create_table(
        "link_ab_variants",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("short_url_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=False),
        sa.Column("weight", sa.Integer(), nullable=False),
        sa.Column("target_url", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["short_url_id"], ["short_urls.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("short_url_id", "label", name="uq_link_ab_variants_link_label"),
    )
    op.create_index(
        "ix_link_ab_variants_short_url_id",
        "link_ab_variants",
        ["short_url_id"],
    )

    op.create_table(
        "tags",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("color", sa.String(length=16), server_default="#6366F1", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "name", name="uq_tags_user_name"),
    )
    op.create_index("ix_tags_user_id", "tags", ["user_id"])

    op.create_table(
        "short_url_tags",
        sa.Column("short_url_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False),
        sa.Column("tag_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False),
        sa.ForeignKeyConstraint(["short_url_id"], ["short_urls.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tag_id"], ["tags.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("short_url_id", "tag_id"),
    )
    op.create_index("ix_short_url_tags_tag_link", "short_url_tags", ["tag_id", "short_url_id"])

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
            "route_label",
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
            "source",
        ],
    )
    op.drop_index("ix_short_url_tags_tag_link", table_name="short_url_tags")
    op.drop_table("short_url_tags")
    op.drop_index("ix_tags_user_id", table_name="tags")
    op.drop_table("tags")
    op.drop_index("ix_link_ab_variants_short_url_id", table_name="link_ab_variants")
    op.drop_table("link_ab_variants")
    op.drop_index("ix_link_routing_rules_link_priority", table_name="link_routing_rules")
    op.drop_table("link_routing_rules")
    op.drop_column("url_clicks", "route_label")
    op.drop_column("short_urls", "routing_mode")
