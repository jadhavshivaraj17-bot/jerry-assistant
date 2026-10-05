"""Conversation history for the language model. No API key column.

Revision ID: 20261005_0008
Revises: 20261005_0007
Create Date: 2026-10-05
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261005_0008"
down_revision: Union[str, None] = "20261005_0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "chat_messages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column(
            "assistant_id",
            sa.String(16),
            sa.ForeignKey("assistant_profiles.assistant_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("channel", sa.String(32), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_chat_messages_owner", "chat_messages", ["user_id", "assistant_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_chat_messages_owner", table_name="chat_messages")
    op.drop_table("chat_messages")
