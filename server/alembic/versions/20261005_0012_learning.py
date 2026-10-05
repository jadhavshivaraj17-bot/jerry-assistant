"""Learning fields on memories. Still keyed by user and assistant, never by display name.

Revision ID: 20261005_0012
Revises: 20261005_0011
Create Date: 2026-10-05
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261005_0012"
down_revision: Union[str, None] = "20261005_0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("memories", sa.Column("kind", sa.String(16), nullable=False, server_default="note"))
    op.add_column("memories", sa.Column("source", sa.String(16), nullable=False, server_default="manual"))
    op.add_column("memories", sa.Column("confidence", sa.Float(), nullable=False, server_default="0.6"))
    op.add_column("memories", sa.Column("seen_count", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("memories", sa.Column("embedding", sa.JSON(), nullable=True))
    op.add_column("memories", sa.Column("last_seen_at", sa.DateTime(), nullable=True))
    op.add_column("memories", sa.Column("updated_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("memories", "updated_at")
    op.drop_column("memories", "last_seen_at")
    op.drop_column("memories", "embedding")
    op.drop_column("memories", "seen_count")
    op.drop_column("memories", "confidence")
    op.drop_column("memories", "source")
    op.drop_column("memories", "kind")
