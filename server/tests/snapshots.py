from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy.orm import Session

from app.models import (
    Account,
    AuditLog,
    AuthToken,
    Credential,
    Device,
    Memory,
    Permission,
    SecurityPolicy,
    Subscription,
    Tenant,
    User,
)

_MODELS = (
    (Tenant, ("id", "name", "created_at")),
    (Account, ("id", "tenant_id", "created_at")),
    (User, ("id", "account_id", "created_at")),
    (Credential, ("id", "user_id", "secret_hash", "created_at")),
    (Device, ("id", "user_id", "name", "platform", "sensitive", "created_at")),
    (Subscription, ("id", "account_id", "plan", "status", "external_ref", "created_at")),
    (Permission, ("id", "user_id", "resource", "level")),
    (SecurityPolicy, ("id", "account_id", "policy_key", "policy_value")),
    (Memory, ("id", "user_id", "assistant_id", "content", "created_at")),
    (AuthToken, ("id", "user_id", "token_hash", "created_at")),
)

_AUDIT_COLUMNS = (
    "id",
    "seq",
    "tenant_id",
    "account_id",
    "user_id",
    "assistant_id",
    "actor",
    "device_id",
    "action",
    "channel",
    "old_value",
    "new_value",
    "detail",
    "created_at",
)


def _norm(row, columns: tuple[str, ...]) -> dict:
    payload = {}
    for column in columns:
        value = getattr(row, column)
        if isinstance(value, datetime):
            value = value.isoformat(timespec="seconds")
        payload[column] = value
    return payload


def security_bytes(session: Session) -> bytes:
    session.flush()
    payload = {}
    for model, columns in _MODELS:
        rows = session.query(model).order_by(model.id).populate_existing().all()
        payload[model.__tablename__] = [_norm(row, columns) for row in rows]
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()


def audit_bytes(session: Session, audit_ids: list[str]) -> bytes:
    session.flush()
    rows = (
        session.query(AuditLog)
        .filter(AuditLog.id.in_(audit_ids))
        .order_by(AuditLog.seq)
        .populate_existing()
        .all()
    )
    payload = [_norm(row, _AUDIT_COLUMNS) for row in rows]
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
