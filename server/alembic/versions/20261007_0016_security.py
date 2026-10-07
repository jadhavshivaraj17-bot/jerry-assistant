"""Token expiry and payee cooldown. No secrets are stored.

Revision ID: 20261007_0016
Revises: 20261005_0015
Create Date: 2026-10-07
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261007_0016"
down_revision: Union[str, None] = "20261005_0015"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("auth_tokens", sa.Column("expires_at", sa.DateTime(), nullable=True))
    op.add_column("pilot_settings", sa.Column("known_parties", sa.Text(), nullable=False, server_default="{}"))
    op.add_column("pilot_settings", sa.Column("daily_purchase_cents", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("pilot_settings", sa.Column("purchase_day", sa.String(16), nullable=False, server_default=""))


def downgrade() -> None:
    op.drop_column("pilot_settings", "purchase_day")
    op.drop_column("pilot_settings", "daily_purchase_cents")
    op.drop_column("pilot_settings", "known_parties")
    op.drop_column("auth_tokens", "expires_at")
