from __future__ import annotations

from collections.abc import Iterator

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app.errors import IdentityError
from app.models import AuthToken, User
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


def current_user(
    authorization: str | None = Header(default=None),
    session: Session = Depends(get_session),
) -> User:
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
    return user
