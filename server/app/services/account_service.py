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

from app.clock import utcnow as wall_clock

from sqlalchemy.orm import Session

from app.errors import IdentityError
from app.models import Account, AuthToken, Credential, Device, PairingCode, Subscription, Tenant, User
from app.security_hash import hash_password, hash_token, secrets_match
from app.services.billing import (
    BillingGateway,
    consume_entitlement,
    decide_seat,
    grant_consumed,
    plan_name_for,
)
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
        _add(
            session,
            Subscription(
                id=str(uuid.uuid4()),
                account_id=account_id,
                plan=plan_name_for(normalized),
                status="active",
                external_ref="stub",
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
        normalized = _email(email)
        from app.services.rate_limit import clear, hit

        user = session.query(User).filter(User.email == normalized).one_or_none()
        if user is None or not _password_ok(session, user.id, password):
            hit(f"sign-in:{normalized}", now)
            raise IdentityError("not_authenticated", "That email or password is wrong.")
        clear(f"sign-in:{normalized}")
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
        accept_fee: bool = False,
        attempt_key: str = "local",
    ) -> dict:
        from app.services.rate_limit import clear, hit

        row = (
            session.query(PairingCode)
            .filter(PairingCode.code_hash == hash_token((code or "").strip().upper()))
            .one_or_none()
        )
        if row is None or row.consumed_at is not None or row.expires_at < now:
            hit(f"pair:{attempt_key}", now)
            raise IdentityError("not_authenticated", "That pairing code is not valid.")
        clear(f"pair:{attempt_key}")
        platform = _platform(platform)
        role = _role(platform)
        user = session.get(User, row.user_id)
        account_id, tenant_id = self.identity._owner_ids(session, row.user_id)
        profile = self.identity.find_profile(session, user_id=row.user_id)
        decision = decide_seat(
            session,
            email=user.email if user else None,
            account_id=account_id,
            user_id=row.user_id,
            role=role,
        )
        if decision.fee and not accept_fee:
            self.identity.audit.append(
                session,
                tenant_id=tenant_id,
                account_id=account_id,
                user_id=row.user_id,
                assistant_id=profile.assistant_id if profile else None,
                actor=row.user_id,
                device_id=None,
                action="pairing_rejected",
                channel="settings",
                detail=decision.message,
                new_value=decision.fee,
                created_at=now,
            )
            session.flush()
            return {
                "status": "rejected",
                "error": "plan_limit",
                "message": decision.message,
                "fee": decision.fee,
            }
        if decision.action == "transfer":
            lapsed = (
                session.query(Device)
                .filter(Device.user_id == row.user_id, Device.role == role, Device.seat_state == "lapsed")
                .order_by(Device.created_at.asc())
                .first()
            )
            if lapsed is not None:
                lapsed.seat_state = "transferred"
        device = _new_device(
            session,
            user_id=row.user_id,
            name=_device_name(device_name),
            platform=platform,
            trusted=True,
            now=now,
        )
        if decision.action == "consume_addon" and decision.entitlement_id:
            consume_entitlement(session, decision.entitlement_id, device_id=device.id, now=now)
        elif decision.action == "addon":
            grant_consumed(session, account_id=account_id, role=role, device_id=device.id, now=now)
        if decision.fee:
            BillingGateway().record(
                session,
                account_id=account_id,
                user_id=row.user_id,
                kind=decision.fee,
                role=role,
                device_id=device.id,
                detail=decision.message or decision.fee,
                now=now,
            )
            self.identity.audit.append(
                session,
                tenant_id=tenant_id,
                account_id=account_id,
                user_id=row.user_id,
                assistant_id=profile.assistant_id if profile else None,
                actor=row.user_id,
                device_id=device.id,
                action="billing_recorded",
                channel="settings",
                detail=decision.fee,
                created_at=now,
            )
        row.consumed_at = now
        token = self.issue_token(session, user_id=row.user_id, device_id=device.id, now=now)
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
        from app.services.sync_service import SyncService

        sync = None
        if profile is not None:
            sync = SyncService(self.identity).reconcile(
                session,
                user_id=row.user_id,
                device_id=device.id,
                seen_version=0,
                pending=None,
                now=now,
            )
        session.flush()
        body = _session_body(token, row.user_id, device, profile.assistant_id if profile else None, user.email if user else None)
        body["status"] = "paired"
        body["fee"] = decision.fee
        body["seat"] = _seat_label(decision.action, role)
        if sync is not None:
            body["sync"] = sync["sync"]
        return body

    def revoke_device(self, session: Session, *, user_id: str, device_id: str, actor_device_id: str | None, now: datetime) -> dict:
        device = self._owned_device(session, user_id, device_id)
        newly_revoked = device.revoked_at is None
        if newly_revoked:
            device.revoked_at = now
            if device.role in {"phone", "laptop"} and device.seat_state == "active":
                device.seat_state = "lapsed"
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
        if newly_revoked and device.seat_state == "lapsed":
            self.identity.audit.append(
                session,
                tenant_id=tenant_id,
                account_id=account_id,
                user_id=user_id,
                assistant_id=profile.assistant_id if profile else None,
                actor=user_id,
                device_id=actor_device_id,
                action="seat_lapsed",
                channel="settings",
                detail=device.role,
                created_at=now,
            )
        session.flush()
        return {"device_id": device.id, "revoked": True, "seat_state": device.seat_state}

    def rename_device(self, session: Session, *, user_id: str, device_id: str, name: str, actor_device_id: str | None, now: datetime) -> dict:
        device = self._owned_device(session, user_id, device_id)
        if device.revoked_at is not None:
            raise IdentityError("device_revoked", "That device was removed. Pair a new one if you still want it.")
        previous = device.name
        device.name = _device_name(name)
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
            action="device_renamed",
            channel="settings",
            old_value=previous,
            new_value=device.name,
            detail=device.id,
            created_at=now,
        )
        session.flush()
        return {"device_id": device.id, "name": device.name}

    def list_devices(self, session: Session, *, user_id: str) -> dict:
        rows = (
            session.query(Device)
            .filter(Device.user_id == user_id)
            .order_by(Device.created_at.asc(), Device.id.asc())
            .all()
        )
        laptops = [row for row in rows if row.role == "laptop" and row.trusted and row.revoked_at is None]
        return {
            "devices": [
                {
                    "id": row.id,
                    "name": row.name,
                    "platform": row.platform,
                    "role": row.role,
                    "trusted": bool(row.trusted) and row.revoked_at is None,
                    "revoked": row.revoked_at is not None,
                    "seat_state": row.seat_state,
                }
                for row in rows
            ],
            "default_target_id": laptops[-1].id if laptops else None,
        }

    def rotate_token(self, session: Session, *, user_id: str, token: str, device_id: str | None, now: datetime) -> str:
        row = session.query(AuthToken).filter(AuthToken.token_hash == hash_token(token), AuthToken.user_id == user_id).one_or_none()
        if row is None or row.revoked_at is not None:
            raise IdentityError("not_authenticated", "Sign in is required.")
        row.revoked_at = now
        return self.issue_token(session, user_id=user_id, device_id=device_id or row.device_id, now=now)

    def issue_token(self, session: Session, *, user_id: str, device_id: str | None, now: datetime) -> str:
        token = secrets.token_urlsafe(32)
        start = now if now > wall_clock() else wall_clock()
        _add(
            session,
            AuthToken(
                id=str(uuid.uuid4()),
                user_id=user_id,
                token_hash=hash_token(token),
                device_id=device_id,
                revoked_at=None,
                expires_at=start + timedelta(days=30),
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
        seat_state="active",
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


def _seat_label(action: str, role: str) -> str:
    if role == "other":
        return "unmetered"
    if action == "allow":
        return "included"
    if action == "transfer":
        return "transfer"
    if action in {"addon", "consume_addon"}:
        return "addon"
    return action


def _role(platform: str) -> str:
    if platform in {"android", "ios"}:
        return "phone"
    if platform in {"windows", "macos", "linux"}:
        return "laptop"
    return "other"
