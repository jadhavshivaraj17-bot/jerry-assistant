"""Account sign-in, pairing, and per-device tokens.

The first device is trusted because the person created the account on it.
Another device becomes trusted only by exchanging a one-time pairing code.
Revoking a device retires every token issued to it.
"""

from __future__ import annotations

import re
import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.errors import IdentityError
from app.models import Account, AuthToken, Credential, Device, PairingCode, Tenant, User
from app.security_hash import hash_password, hash_token, secrets_match
from app.services.identity_service import IdentityService

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_PLATFORMS = {"android", "ios", "windows", "macos", "linux", "web"}


class AccountService:
    def __init__(self, identity: IdentityService, *, pairing_minutes: int = 10) -> None:
        self.identity = identity
        self.pairing_minutes = pairing_minutes

    def register(
        self,
        session: Session,
        *,
        email: str,
        password: str,
        device_name: str,
        platform: str,
        now: datetime,
    ) -> dict:
        normalized = _email(email)
        _password(password)
        if session.query(User).filter(User.email == normalized).one_or_none() is not None:
            raise IdentityError("account_exists", "An account with that email already exists.")
        platform = _platform(platform)
        device_name = _device_name(device_name)
        tenant_id = str(uuid.uuid4())
        account_id = str(uuid.uuid4())
        user_id = str(uuid.uuid4())
        _add(session, Tenant(id=tenant_id, name="Personal", created_at=now))
        _add(session, Account(id=account_id, tenant_id=tenant_id, created_at=now))
        _add(session, User(id=user_id, account_id=account_id, email=normalized, created_at=now))
        _add(
            session,
            Credential(
                id=str(uuid.uuid4()),
                user_id=user_id,
                secret_hash=hash_password(password),
                created_at=now,
            ),
        )
        device = _new_device(session, user_id=user_id, name=device_name, platform=platform, trusted=True, now=now)
        created = self.identity.create_profile(session, user_id=user_id, actor=user_id, now=now, device_id=device.id)
        token = self.issue_token(session, user_id=user_id, device_id=device.id, now=now)
        self.identity.audit.append(
            session,
            tenant_id=tenant_id,
            account_id=account_id,
            user_id=user_id,
            assistant_id=created.assistant_id,
            actor=user_id,
            device_id=device.id,
            action="account_registered",
            channel="settings",
            detail=platform,
            created_at=now,
        )
        session.flush()
        return _session_body(token, user_id, device, created.assistant_id, normalized)

    def sign_in(
        self,
        session: Session,
        *,
        email: str,
        password: str,
        now: datetime,
        device_id: str | None = None,
    ) -> dict:
        user = session.query(User).filter(User.email == _email(email)).one_or_none()
        if user is None or not _password_ok(session, user.id, password):
            raise IdentityError("not_authenticated", "That email or password is wrong.")
        profile = self.identity.find_profile(session, user_id=user.id)
        assistant_id = profile.assistant_id if profile else None
        if device_id:
            device = self._owned_device(session, user.id, device_id)
            if device.revoked_at is not None:
                raise IdentityError("device_revoked", "This device was revoked. Pair it again from a device you still trust.")
            if not device.trusted:
                raise IdentityError("device_unpaired", "Pair this device before signing in on it.")
            token = self.issue_token(session, user_id=user.id, device_id=device.id, now=now)
            return _session_body(token, user.id, device, assistant_id, user.email)
        token = self.issue_token(session, user_id=user.id, device_id=None, now=now)
        return {
            "token": token,
            "user_id": user.id,
            "device_id": None,
            "assistant_id": assistant_id,
            "email": user.email,
            "role": None,
            "platform": None,
        }

    def create_pairing_code(self, session: Session, *, user_id: str, now: datetime) -> dict:
        code = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(8))
        _add(
            session,
            PairingCode(
                id=str(uuid.uuid4()),
                user_id=user_id,
                code_hash=hash_token(code),
                expires_at=now + timedelta(minutes=self.pairing_minutes),
                consumed_at=None,
                created_at=now,
            ),
        )
        payload = f"jerry://pair?code={code}"
        return {"code": code, "qr_payload": payload, "expires_at": (now + timedelta(minutes=self.pairing_minutes)).isoformat()}

    def pair(
        self,
        session: Session,
        *,
        code: str,
        device_name: str,
        platform: str,
        now: datetime,
    ) -> dict:
        row = (
            session.query(PairingCode)
            .filter(PairingCode.code_hash == hash_token((code or "").strip().upper()))
            .one_or_none()
        )
        if row is None or row.consumed_at is not None or row.expires_at < now:
            raise IdentityError("not_authenticated", "That pairing code is not valid.")
        platform = _platform(platform)
        device = _new_device(
            session,
            user_id=row.user_id,
            name=_device_name(device_name),
            platform=platform,
            trusted=True,
            now=now,
        )
        row.consumed_at = now
        token = self.issue_token(session, user_id=row.user_id, device_id=device.id, now=now)
        profile = self.identity.find_profile(session, user_id=row.user_id)
        account_id, tenant_id = self.identity._owner_ids(session, row.user_id)
        self.identity.audit.append(
            session,
            tenant_id=tenant_id,
            account_id=account_id,
            user_id=row.user_id,
            assistant_id=profile.assistant_id if profile else None,
            actor=row.user_id,
            device_id=device.id,
            action="device_paired",
            channel="settings",
            detail=platform,
            created_at=now,
        )
        session.flush()
        user = session.get(User, row.user_id)
        return _session_body(token, row.user_id, device, profile.assistant_id if profile else None, user.email if user else None)

    def revoke_device(self, session: Session, *, user_id: str, device_id: str, actor_device_id: str | None, now: datetime) -> dict:
        device = self._owned_device(session, user_id, device_id)
        if device.revoked_at is None:
            device.revoked_at = now
        tokens = session.query(AuthToken).filter(AuthToken.device_id == device.id, AuthToken.revoked_at.is_(None)).all()
        for token in tokens:
            token.revoked_at = now
        profile = self.identity.find_profile(session, user_id=user_id)
        account_id, tenant_id = self.identity._owner_ids(session, user_id)
        self.identity.audit.append(
            session,
            tenant_id=tenant_id,
            account_id=account_id,
            user_id=user_id,
            assistant_id=profile.assistant_id if profile else None,
            actor=user_id,
            device_id=actor_device_id,
            action="device_revoked",
            channel="settings",
            detail=device.id,
            created_at=now,
        )
        session.flush()
        return {"device_id": device.id, "revoked": True}

    def list_devices(self, session: Session, *, user_id: str) -> dict:
        rows = session.query(Device).filter(Device.user_id == user_id).order_by(Device.created_at.asc()).all()
        return {
            "devices": [
                {
                    "id": row.id,
                    "name": row.name,
                    "platform": row.platform,
                    "role": row.role,
                    "trusted": bool(row.trusted) and row.revoked_at is None,
                    "revoked": row.revoked_at is not None,
                }
                for row in rows
            ]
        }

    def issue_token(self, session: Session, *, user_id: str, device_id: str | None, now: datetime) -> str:
        token = secrets.token_urlsafe(32)
        _add(
            session,
            AuthToken(
                id=str(uuid.uuid4()),
                user_id=user_id,
                token_hash=hash_token(token),
                device_id=device_id,
                revoked_at=None,
                created_at=now,
            ),
        )
        return token

    def _owned_device(self, session: Session, user_id: str, device_id: str) -> Device:
        device = session.get(Device, device_id)
        if device is None or device.user_id != user_id:
            raise IdentityError("invariant", "That device does not belong to this account.")
        return device


def _session_body(token: str, user_id: str, device: Device, assistant_id: str | None, email: str | None) -> dict:
    return {
        "token": token,
        "user_id": user_id,
        "device_id": device.id,
        "assistant_id": assistant_id,
        "email": email,
        "role": device.role,
        "platform": device.platform,
        "device_name": device.name,
    }


def _new_device(session, *, user_id: str, name: str, platform: str, trusted: bool, now: datetime) -> Device:
    device = Device(
        id=str(uuid.uuid4()),
        user_id=user_id,
        name=name,
        platform=platform,
        sensitive=platform in {"windows", "macos", "linux"},
        trusted=trusted,
        role=_role(platform),
        revoked_at=None,
        created_at=now,
    )
    _add(session, device)
    return device


def _add(session, obj) -> None:
    session.add(obj)
    session.flush()


def _email(raw: str) -> str:
    value = (raw or "").strip().lower()
    if not _EMAIL.fullmatch(value) or len(value) > 254:
        raise IdentityError("invalid_action", "Enter the email address for the account.")
    return value


def _password(raw: str) -> None:
    if raw is None or len(raw) < 8:
        raise IdentityError("invalid_action", "Use a password of at least 8 characters.")


def _password_ok(session: Session, user_id: str, password: str) -> bool:
    credential = session.query(Credential).filter(Credential.user_id == user_id).one_or_none()
    if credential is None:
        return False
    return secrets_match(credential.secret_hash, password)


def _platform(raw: str) -> str:
    value = (raw or "").strip().lower()
    if value not in _PLATFORMS:
        raise IdentityError("invalid_action", "Choose the platform this device is.")
    return value


def _device_name(raw: str) -> str:
    name = " ".join((raw or "").split())
    if not name or len(name) > 80:
        raise IdentityError("invalid_action", "Name this device in 80 characters or fewer.")
    return name


def _role(platform: str) -> str:
    if platform in {"android", "ios"}:
        return "phone"
    if platform in {"windows", "macos", "linux"}:
        return "laptop"
    return "other"
