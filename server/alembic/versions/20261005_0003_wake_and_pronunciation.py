"""Wake style and pronunciation on the assistant profile.

Revision ID: 20261005_0003
Revises: 20261005_0002
Create Date: 2026-10-05
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261005_0003"
down_revision: Union[str, None] = "20261005_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "assistant_profiles",
        sa.Column("wake_style", sa.String(16), nullable=False, server_default="hey_name"),
    )
    op.add_column(
        "assistant_profiles",
        sa.Column("pronunciation", sa.String(80), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("assistant_profiles", "pronunciation")
    op.drop_column("assistant_profiles", "wake_style")
