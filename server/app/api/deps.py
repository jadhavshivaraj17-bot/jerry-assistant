from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.errors import IdentityError
from app.models import AuthToken, Device, User
from app.security_hash import hash_token
from app.services.identity_service import IdentityService


def get_session(request: Request) -> Iterator[Session]:
    session = request.app.state.session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_identity(request: Request) -> IdentityService:
    return request.app.state.identity_service


@dataclass(frozen=True)
class Access:
    user: User
    token: str
    device: Device | None


def get_access(
    authorization: str | None = Header(default=None),
    session: Session = Depends(get_session),
) -> Access:
    if authorization is None or not authorization.lower().startswith("bearer "):
        raise IdentityError("not_authenticated", "Sign in is required.")
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise IdentityError("not_authenticated", "Sign in is required.")
    row = session.query(AuthToken).filter(AuthToken.token_hash == hash_token(token)).one_or_none()
    if row is None:
        raise IdentityError("not_authenticated", "Sign in is required.")
    user = session.get(User, row.user_id)
    if user is None:
        raise IdentityError("not_authenticated", "Sign in is required.")
    device = None
    if row.device_id:
        device = session.get(Device, row.device_id)
        if device is None or device.revoked_at is not None:
            raise IdentityError("device_revoked", "This device was revoked.")
        if not device.trusted:
            raise IdentityError("device_unpaired", "Pair this device before using it.")
    if row.revoked_at is not None:
        raise IdentityError("not_authenticated", "Sign in is required.")
    expires = row.expires_at if row.expires_at is not None else row.created_at + timedelta(days=30)
    if expires < utcnow():
        raise IdentityError("not_authenticated", "Sign in is required.")
    return Access(user=user, token=token, device=device)


def current_user(access: Access = Depends(get_access)) -> User:
    return access.user
