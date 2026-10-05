"""Account email, device trust, pairing, sync status, and the command relay.

Revision ID: 20261005_0004
Revises: 20261005_0003
Create Date: 2026-10-05
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261005_0004"
down_revision: Union[str, None] = "20261005_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("email", sa.String(254), nullable=True))
    op.create_index("uq_users_email", "users", ["email"], unique=True)
    op.add_column("devices", sa.Column("trusted", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("devices", sa.Column("role", sa.String(16), nullable=False, server_default="unknown"))
    op.add_column("devices", sa.Column("revoked_at", sa.DateTime(), nullable=True))
    op.add_column("auth_tokens", sa.Column("device_id", sa.String(36), nullable=True))
    op.add_column("auth_tokens", sa.Column("revoked_at", sa.DateTime(), nullable=True))
    op.create_table(
        "pairing_codes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("consumed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("code_hash", name="uq_pairing_codes_hash"),
    )
    op.create_table(
        "device_sync",
        sa.Column("device_id", sa.String(36), sa.ForeignKey("devices.id", ondelete="RESTRICT"), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("version_seen", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("wake_phrase", sa.String(80), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "device_files",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("device_id", sa.String(36), sa.ForeignKey("devices.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "relay_commands",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_device_id", sa.String(36), nullable=False),
        sa.Column("target_device_id", sa.String(36), nullable=False),
        sa.Column("name", sa.String(32), nullable=False),
        sa.Column("args", sa.JSON(), nullable=False),
        sa.Column("channel", sa.String(32), nullable=False),
        sa.Column("utterance", sa.Text(), nullable=True),
        sa.Column("nonce", sa.String(80), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("result_text", sa.Text(), nullable=True),
        sa.Column("file_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "relay_nonces",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("device_id", sa.String(36), nullable=False),
        sa.Column("nonce", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("device_id", "nonce", name="uq_relay_nonce_device"),
    )


def downgrade() -> None:
    op.drop_table("relay_nonces")
    op.drop_table("relay_commands")
    op.drop_table("device_files")
    op.drop_table("device_sync")
    op.drop_table("pairing_codes")
    op.drop_column("auth_tokens", "revoked_at")
    op.drop_column("auth_tokens", "device_id")
    op.drop_column("devices", "revoked_at")
    op.drop_column("devices", "role")
    op.drop_column("devices", "trusted")
    op.drop_index("uq_users_email", table_name="users")
    op.drop_column("users", "email")
