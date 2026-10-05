"""Pilot integration settings. Recording region and daily call spend start off. No token column.

Revision ID: 20261005_0015
Revises: 20261005_0014
Create Date: 2026-10-05
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261005_0015"
down_revision: Union[str, None] = "20261005_0014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("pilot_settings", sa.Column("recording_region", sa.String(32), nullable=False, server_default=""))
    op.add_column("pilot_settings", sa.Column("inbound_enabled", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("pilot_settings", sa.Column("daily_call_limit_cents", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("pilot_settings", sa.Column("daily_spent_cents", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("pilot_settings", sa.Column("spent_on", sa.String(16), nullable=False, server_default=""))


def downgrade() -> None:
    op.drop_column("pilot_settings", "spent_on")
    op.drop_column("pilot_settings", "daily_spent_cents")
    op.drop_column("pilot_settings", "daily_call_limit_cents")
    op.drop_column("pilot_settings", "inbound_enabled")
    op.drop_column("pilot_settings", "recording_region")
