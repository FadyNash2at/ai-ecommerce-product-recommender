"""session history and client tracking

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-27 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add client_id, display_name, last_seen_at to sessions
    with op.batch_alter_table("sessions", schema=None) as batch_op:
        batch_op.add_column(sa.Column("client_id", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("display_name", sa.String(length=60), nullable=True))
        batch_op.add_column(
            sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True)
        )
        batch_op.create_index("ix_sessions_client_id", ["client_id"], unique=False)

    # 2. Create recommendation_logs table
    op.create_table(
        "recommendation_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("session_id", sa.String(length=36), nullable=True),
        sa.Column("input_product_ids", sa.JSON(), nullable=True),
        sa.Column("negative_product_ids", sa.JSON(), nullable=True),
        sa.Column("items", sa.JSON(), nullable=True),
        sa.Column("source", sa.String(length=40), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_recommendation_logs_id", "recommendation_logs", ["id"], unique=False)
    op.create_index("ix_recommendation_logs_session_id", "recommendation_logs", ["session_id"], unique=False)
    op.create_index(
        "ix_recommendation_logs_session_created",
        "recommendation_logs",
        ["session_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_recommendation_logs_session_created", table_name="recommendation_logs")
    op.drop_index("ix_recommendation_logs_session_id", table_name="recommendation_logs")
    op.drop_index("ix_recommendation_logs_id", table_name="recommendation_logs")
    op.drop_table("recommendation_logs")

    with op.batch_alter_table("sessions", schema=None) as batch_op:
        batch_op.drop_index("ix_sessions_client_id")
        batch_op.drop_column("last_seen_at")
        batch_op.drop_column("display_name")
        batch_op.drop_column("client_id")
