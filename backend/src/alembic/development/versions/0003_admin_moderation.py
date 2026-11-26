"""Admin role and abuse report moderation triage schema.

Revision ID: 0003_admin_moderation
Revises: 0002_enhancements
Create Date: 2026-11-26 11:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003_admin_moderation"
down_revision: str | Sequence[str] | None = "0002_enhancements"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Add is_admin to users
    op.add_column(
        "users",
        sa.Column(
            "is_admin",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )

    # 2. Add moderation audit columns to abuse_reports
    op.add_column(
        "abuse_reports",
        sa.Column("reviewed_by_id", sa.BigInteger(), nullable=True),
    )
    op.create_foreign_key(
        "fk_abuse_reports_reviewed_by_id_users",
        "abuse_reports",
        "users",
        ["reviewed_by_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "abuse_reports",
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "abuse_reports",
        sa.Column("resolution_note", sa.String(length=500), nullable=True),
    )

    # 3. Add composite index on status and created_at
    op.create_index(
        "ix_abuse_reports_status_created",
        "abuse_reports",
        ["status", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_abuse_reports_status_created", table_name="abuse_reports")
    op.drop_column("abuse_reports", "resolution_note")
    op.drop_column("abuse_reports", "reviewed_at")
    op.drop_constraint("fk_abuse_reports_reviewed_by_id_users", "abuse_reports", type_="foreignkey")
    op.drop_column("abuse_reports", "reviewed_by_id")
    op.drop_column("users", "is_admin")
