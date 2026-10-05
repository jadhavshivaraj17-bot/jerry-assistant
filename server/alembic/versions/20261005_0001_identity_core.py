"""Identity core: profiles, name history, audit log, account security tables.

Revision ID: 20261005_0001
Revises:
Create Date: 2026-10-05
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261005_0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "tenants",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "accounts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "credentials",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("secret_hash", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", name="uq_credentials_user"),
    )
    op.create_table(
        "devices",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("platform", sa.String(32), nullable=False),
        sa.Column("sensitive", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "subscriptions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("plan", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("external_ref", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("account_id", name="uq_subscriptions_account"),
    )
    op.create_table(
        "permissions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("resource", sa.String(80), nullable=False),
        sa.Column("level", sa.String(32), nullable=False),
        sa.UniqueConstraint("user_id", "resource", name="uq_permissions_user_resource"),
    )
    op.create_table(
        "security_policies",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("account_id", sa.String(36), sa.ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("policy_key", sa.String(80), nullable=False),
        sa.Column("policy_value", sa.Text(), nullable=False),
        sa.UniqueConstraint("account_id", "policy_key", name="uq_policies_account_key"),
    )
    op.create_table(
        "auth_tokens",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("token_hash", name="uq_auth_tokens_hash"),
    )
    op.create_table(
        "assistant_profiles",
        sa.Column("assistant_id", sa.String(16), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("display_name", sa.String(40), nullable=True),
        sa.Column("name_source", sa.String(32), nullable=True),
        sa.Column("personality", sa.JSON(), nullable=False),
        sa.Column("voice", sa.JSON(), nullable=False),
        sa.Column("language", sa.String(16), nullable=False),
        sa.Column("tone", sa.String(32), nullable=False),
        sa.Column("formality", sa.String(32), nullable=False),
        sa.Column("humor_level", sa.String(32), nullable=False),
        sa.Column("response_length", sa.String(32), nullable=False),
        sa.Column("proactivity", sa.String(32), nullable=False),
        sa.Column("wake_phrase", sa.String(80), nullable=True),
        sa.Column("wake_phrase_custom", sa.Boolean(), nullable=False),
        sa.Column("wake_word_enabled", sa.Boolean(), nullable=False),
        sa.Column("user_display_name", sa.String(80), nullable=True),
        sa.Column("user_name_variants", sa.JSON(), nullable=False),
        sa.Column("modes", sa.JSON(), nullable=False),
        sa.Column("device_overrides", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", name="uq_assistant_profiles_user"),
    )
    op.create_table(
        "name_history",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "assistant_id",
            sa.String(16),
            sa.ForeignKey("assistant_profiles.assistant_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("previous_name", sa.String(40), nullable=True),
        sa.Column("new_name", sa.String(40), nullable=True),
        sa.Column("name_source", sa.String(32), nullable=True),
        sa.Column("actor", sa.String(80), nullable=False),
        sa.Column("device_id", sa.String(36), sa.ForeignKey("devices.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("channel", sa.String(32), nullable=False),
        sa.Column("change_kind", sa.String(16), nullable=False),
        sa.Column("changed_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_name_history_assistant_seq", "name_history", ["assistant_id", "seq"])
    op.create_table(
        "memories",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column(
            "assistant_id",
            sa.String(16),
            sa.ForeignKey("assistant_profiles.assistant_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "audit_log",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.String(36), nullable=True),
        sa.Column("account_id", sa.String(36), nullable=True),
        sa.Column("user_id", sa.String(36), nullable=True),
        sa.Column("assistant_id", sa.String(16), nullable=True),
        sa.Column("actor", sa.String(80), nullable=False),
        sa.Column("device_id", sa.String(36), nullable=True),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("channel", sa.String(32), nullable=True),
        sa.Column("old_value", sa.Text(), nullable=True),
        sa.Column("new_value", sa.Text(), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_audit_log_user_seq", "audit_log", ["user_id", "seq"])
    _create_guards()


def _create_guards() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        op.execute(
            """
            CREATE TRIGGER assistant_profile_immutable_ids
            BEFORE UPDATE ON assistant_profiles
            FOR EACH ROW
            WHEN NEW.assistant_id != OLD.assistant_id OR NEW.user_id != OLD.user_id
            BEGIN
                SELECT RAISE(ABORT, 'assistant_id and user_id are immutable');
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER audit_log_no_update
            BEFORE UPDATE ON audit_log
            BEGIN
                SELECT RAISE(ABORT, 'audit log is append-only');
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER audit_log_no_delete
            BEFORE DELETE ON audit_log
            BEGIN
                SELECT RAISE(ABORT, 'audit log is append-only');
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER name_history_no_update
            BEFORE UPDATE ON name_history
            BEGIN
                SELECT RAISE(ABORT, 'name history is append-only');
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER name_history_no_delete
            BEFORE DELETE ON name_history
            BEGIN
                SELECT RAISE(ABORT, 'name history is append-only');
            END
            """
        )
        return

    op.execute(
        """
        CREATE OR REPLACE FUNCTION jerry_immutable_profile_ids()
        RETURNS trigger AS $$
        BEGIN
            IF NEW.assistant_id IS DISTINCT FROM OLD.assistant_id
               OR NEW.user_id IS DISTINCT FROM OLD.user_id THEN
                RAISE EXCEPTION 'assistant_id and user_id are immutable';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER assistant_profile_immutable_ids
        BEFORE UPDATE ON assistant_profiles
        FOR EACH ROW EXECUTE FUNCTION jerry_immutable_profile_ids()
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION jerry_append_only()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'append-only table';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    for table in ("audit_log", "name_history"):
        op.execute(
            f"""
            CREATE TRIGGER {table}_no_update
            BEFORE UPDATE ON {table}
            FOR EACH ROW EXECUTE FUNCTION jerry_append_only()
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER {table}_no_delete
            BEFORE DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION jerry_append_only()
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        for name in (
            "name_history_no_delete",
            "name_history_no_update",
            "audit_log_no_delete",
            "audit_log_no_update",
            "assistant_profile_immutable_ids",
        ):
            op.execute(f"DROP TRIGGER IF EXISTS {name}")
    else:
        for name in (
            "name_history_no_delete",
            "name_history_no_update",
            "audit_log_no_delete",
            "audit_log_no_update",
            "assistant_profile_immutable_ids",
        ):
            op.execute(f"DROP TRIGGER IF EXISTS {name} ON " + _trigger_table(name))
        op.execute("DROP FUNCTION IF EXISTS jerry_append_only()")
        op.execute("DROP FUNCTION IF EXISTS jerry_immutable_profile_ids()")
    op.drop_index("ix_audit_log_user_seq", table_name="audit_log")
    op.drop_table("audit_log")
    op.drop_table("memories")
    op.drop_index("ix_name_history_assistant_seq", table_name="name_history")
    op.drop_table("name_history")
    op.drop_table("assistant_profiles")
    op.drop_table("auth_tokens")
    op.drop_table("security_policies")
    op.drop_table("permissions")
    op.drop_table("subscriptions")
    op.drop_table("devices")
    op.drop_table("credentials")
    op.drop_table("users")
    op.drop_table("accounts")
    op.drop_table("tenants")


def _trigger_table(trigger_name: str) -> str:
    if trigger_name.startswith("audit_log"):
        return "audit_log"
    if trigger_name.startswith("name_history"):
        return "name_history"
    return "assistant_profiles"
