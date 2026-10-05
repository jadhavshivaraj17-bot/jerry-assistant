"""Onboarding sessions: one resumable row per user.

Revision ID: 20261005_0002
Revises: 20261005_0001
Create Date: 2026-10-05
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261005_0002"
down_revision: Union[str, None] = "20261005_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "onboarding_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("variant", sa.String(16), nullable=False),
        sa.Column("step", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("locale", sa.String(16), nullable=False),
        sa.Column("personality", sa.JSON(), nullable=False),
        sa.Column("proposed_name", sa.String(40), nullable=True),
        sa.Column("rejected_names", sa.JSON(), nullable=False),
        sa.Column("previous_name", sa.String(40), nullable=True),
        sa.Column("assistant_name", sa.String(40), nullable=True),
        sa.Column("name_source", sa.String(32), nullable=True),
        sa.Column("user_display_name", sa.String(80), nullable=True),
        sa.Column("voice_id", sa.String(32), nullable=True),
        sa.Column("device_ids", sa.JSON(), nullable=False),
        sa.Column("permissions", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", name="uq_onboarding_user"),
    )


def downgrade() -> None:
    op.drop_table("onboarding_sessions")
