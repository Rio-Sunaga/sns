"""reports table + rating retraction/cooldown support

Revision ID: 0002
Revises: 0001
Create Date: 2026-07-04 00:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # posts: 通報ペナルティの二重適用防止フラグ
    op.add_column(
        "posts",
        sa.Column("report_penalty_applied", sa.Boolean(), nullable=False, server_default=sa.false()),
    )

    # ratings: is_positive(NOT NULL) -> value(NULLABLE) にリネーム + 撤回対応
    op.alter_column("ratings", "is_positive", new_column_name="value", nullable=True)
    op.add_column("ratings", sa.Column("negative_removed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "ratings",
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    # reports テーブル新設
    op.create_table(
        "reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("reporter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("post_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("posts.id"), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("reporter_id", "post_id", name="uq_reporter_post_report"),
    )
    op.create_index("ix_reports_reporter_id", "reports", ["reporter_id"])
    op.create_index("ix_reports_post_id", "reports", ["post_id"])


def downgrade() -> None:
    op.drop_table("reports")
    op.drop_column("ratings", "updated_at")
    op.drop_column("ratings", "negative_removed_at")
    op.alter_column("ratings", "value", new_column_name="is_positive", nullable=False)
    op.drop_column("posts", "report_penalty_applied")
