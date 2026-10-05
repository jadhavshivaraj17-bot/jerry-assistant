"""Device seats, billing stub, and the first-run relay choice.

Revision ID: 20261005_0006
Revises: 20261005_0005
Create Date: 2026-10-05
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261005_0006"
down_revision: Union[str, None] = "20261005_0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("devices", sa.Column("seat_state", sa.String(16), nullable=False, server_default="active"))
    op.add_column("onboarding_sessions", sa.Column("relay_mode", sa.String(16), nullable=True))
    op.add_column("onboarding_sessions", sa.Column("relay_url", sa.String(200), nullable=True))
    op.create_table(
        "billing_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=True),
        sa.Column("currency", sa.String(8), nullable=False),
        sa.Column("device_id", sa.String(36), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "device_entitlements",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("device_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("consumed_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("device_entitlements")
    op.drop_table("billing_events")
    op.drop_column("onboarding_sessions", "relay_url")
    op.drop_column("onboarding_sessions", "relay_mode")
    op.drop_column("devices", "seat_state")
