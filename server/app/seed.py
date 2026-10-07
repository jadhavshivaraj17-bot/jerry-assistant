from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.models import (
    Account,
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
from app.security_hash import hash_secret, hash_token


@dataclass(frozen=True)
class SeededAccount:
    tenant_id: str
    account_id: str
    user_id: str
    phone_device_id: str
    laptop_device_id: str
    token: str
    secret: str


def _id() -> str:
    return str(uuid.uuid4())


def seed_account(session: Session, *, now: datetime, secret: str = "dev-secret") -> SeededAccount:
    """Account graph only. No assistant display name is assigned."""
    tenant_id = _id()
    account_id = _id()
    user_id = _id()
    phone_id = _id()
    laptop_id = _id()
    token = secrets.token_urlsafe(32)

    def persist(obj) -> None:
        # Flush parent rows before children. The ORM does not order inserts
        # from ForeignKey columns alone, and SQLite checks constraints immediately.
        session.add(obj)
        session.flush()

    persist(Tenant(id=tenant_id, name="Personal", created_at=now))
    persist(Account(id=account_id, tenant_id=tenant_id, created_at=now))
    persist(User(id=user_id, account_id=account_id, created_at=now))
    persist(
        Credential(
            id=_id(),
            user_id=user_id,
            secret_hash=hash_secret(secret),
            created_at=now,
        )
    )
    persist(
        Device(
            id=phone_id,
            user_id=user_id,
            name="Phone",
            platform="android",
            sensitive=False,
            created_at=now,
        )
    )
    persist(
        Device(
            id=laptop_id,
            user_id=user_id,
            name="Laptop",
            platform="macos",
            sensitive=True,
            created_at=now,
        )
    )
    persist(
        Subscription(
            id=_id(),
            account_id=account_id,
            plan="personal",
            status="active",
            external_ref="sub_local",
            created_at=now,
        )
    )
    persist(
        Permission(
            id=_id(),
            user_id=user_id,
            resource="skills.messaging.send",
            level="confirm",
        )
    )
    persist(
        SecurityPolicy(
            id=_id(),
            account_id=account_id,
            policy_key="prompt_injection",
            policy_value="ignore_untrusted_channels",
        )
    )
    persist(
        AuthToken(
            id=_id(),
            user_id=user_id,
            token_hash=hash_token(token),
            expires_at=datetime(2099, 1, 1),
            created_at=now,
        )
    )
    return SeededAccount(
        tenant_id=tenant_id,
        account_id=account_id,
        user_id=user_id,
        phone_device_id=phone_id,
        laptop_device_id=laptop_id,
        token=token,
        secret=secret,
    )


def attach_memory(
    session: Session,
    *,
    user_id: str,
    assistant_id: str,
    content: str,
    now: datetime,
) -> str:
    memory_id = _id()
    session.add(
        Memory(
            id=memory_id,
            user_id=user_id,
            assistant_id=assistant_id,
            content=content,
            created_at=now,
        )
    )
    session.flush()
    return memory_id
