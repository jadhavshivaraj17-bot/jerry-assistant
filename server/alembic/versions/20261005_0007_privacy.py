"""Parent PIN, privacy permits, and privacy-safe analytics counts.

Revision ID: 20261005_0007
Revises: 20261005_0006
Create Date: 2026-10-05
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261005_0007"
down_revision: Union[str, None] = "20261005_0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_SQLITE_AUDIT_DELETE = """
CREATE TRIGGER audit_log_no_delete
BEFORE DELETE ON audit_log
FOR EACH ROW
WHEN NOT EXISTS (
    SELECT 1 FROM privacy_permits
    WHERE (scope = 'erasure' AND user_id = OLD.user_id)
       OR (scope = 'retention' AND expires_before IS NOT NULL AND OLD.created_at < expires_before)
)
BEGIN
    SELECT RAISE(ABORT, 'audit log is append-only');
END
"""

_SQLITE_NAME_DELETE = """
CREATE TRIGGER name_history_no_delete
BEFORE DELETE ON name_history
FOR EACH ROW
WHEN NOT EXISTS (
    SELECT 1 FROM privacy_permits
    WHERE (scope = 'erasure' AND user_id = OLD.user_id)
       OR (scope = 'retention' AND expires_before IS NOT NULL AND OLD.changed_at < expires_before)
)
BEGIN
    SELECT RAISE(ABORT, 'name history is append-only');
END
"""


def upgrade() -> None:
    op.add_column("households", sa.Column("pin_hash", sa.String(128), nullable=True))
    op.create_table(
        "privacy_permits",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("scope", sa.String(16), nullable=False),
        sa.Column("user_id", sa.String(36), nullable=True),
        sa.Column("expires_before", sa.DateTime(), nullable=True),
    )
    op.create_table(
        "analytics_daily",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("day", sa.String(10), nullable=False),
        sa.Column("event", sa.String(40), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("day", "event", name="uq_analytics_day_event"),
    )
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS audit_log_no_delete")
        op.execute("DROP TRIGGER IF EXISTS name_history_no_delete")
        op.execute(_SQLITE_AUDIT_DELETE)
        op.execute(_SQLITE_NAME_DELETE)
        return
    op.execute(
        """
        CREATE OR REPLACE FUNCTION jerry_append_only_delete()
        RETURNS trigger AS $$
        DECLARE
            stamp timestamp;
        BEGIN
            IF TG_TABLE_NAME = 'name_history' THEN
                stamp := OLD.changed_at;
            ELSE
                stamp := OLD.created_at;
            END IF;
            IF EXISTS (
                SELECT 1 FROM privacy_permits
                WHERE (scope = 'erasure' AND user_id = OLD.user_id)
                   OR (scope = 'retention' AND expires_before IS NOT NULL AND stamp < expires_before)
            ) THEN
                RETURN OLD;
            END IF;
            RAISE EXCEPTION 'append-only table';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    for table in ("audit_log", "name_history"):
        op.execute(f"DROP TRIGGER IF EXISTS {table}_no_delete ON {table}")
        op.execute(
            f"""
            CREATE TRIGGER {table}_no_delete
            BEFORE DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION jerry_append_only_delete()
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS audit_log_no_delete")
        op.execute("DROP TRIGGER IF EXISTS name_history_no_delete")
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
            CREATE TRIGGER name_history_no_delete
            BEFORE DELETE ON name_history
            BEGIN
                SELECT RAISE(ABORT, 'name history is append-only');
            END
            """
        )
    else:
        for table in ("audit_log", "name_history"):
            op.execute(f"DROP TRIGGER IF EXISTS {table}_no_delete ON {table}")
            op.execute(
                f"""
                CREATE TRIGGER {table}_no_delete
                BEFORE DELETE ON {table}
                FOR EACH ROW EXECUTE FUNCTION jerry_append_only()
                """
            )
        op.execute("DROP FUNCTION IF EXISTS jerry_append_only_delete()")
    op.drop_table("analytics_daily")
    op.drop_table("privacy_permits")
    op.drop_column("households", "pin_hash")
