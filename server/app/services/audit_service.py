from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import AuditLog


class AuditService:
    """Insert-only audit log. There is no update or delete method."""

    def append(
        self,
        session: Session,
        *,
        actor: str,
        action: str,
        created_at: datetime,
        tenant_id: str | None = None,
        account_id: str | None = None,
        user_id: str | None = None,
        assistant_id: str | None = None,
        device_id: str | None = None,
        channel: str | None = None,
        old_value: str | None = None,
        new_value: str | None = None,
        detail: str | None = None,
    ) -> AuditLog:
        seq = (session.query(func.max(AuditLog.seq)).scalar() or 0) + 1
        row = AuditLog(
            id=str(uuid.uuid4()),
            seq=seq,
            tenant_id=tenant_id,
            account_id=account_id,
            user_id=user_id,
            assistant_id=assistant_id,
            actor=actor,
            device_id=device_id,
            action=action,
            channel=channel,
            old_value=old_value,
            new_value=new_value,
            detail=detail,
            created_at=created_at,
        )
        session.add(row)
        return row

    def list_for_user(self, session: Session, user_id: str) -> list[AuditLog]:
        return (
            session.query(AuditLog)
            .filter(AuditLog.user_id == user_id)
            .order_by(AuditLog.seq.asc())
            .all()
        )
