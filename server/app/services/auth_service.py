from __future__ import annotations

from sqlalchemy.orm import Session

from app.errors import IdentityError
from app.models import Credential
from app.security_hash import secrets_match


def authenticate(session: Session, *, user_id: str, secret: str) -> bool:
    credential = session.query(Credential).filter(Credential.user_id == user_id).one_or_none()
    if credential is None:
        return False
    return secrets_match(credential.secret_hash, secret)


def authenticate_by_display_name(display_name: str, secret: str) -> bool:
    """The display name is personalization. It is never an authentication factor."""
    del display_name, secret
    raise IdentityError("invariant", "The assistant's name is not an authentication factor.")
