from __future__ import annotations

import re
import secrets

from sqlalchemy.orm import Session

from app.models import AssistantProfile

ASSISTANT_ID_RE = re.compile(r"^JRY-[0-9A-F]{4}-[0-9A-F]{4}$")


def generate_assistant_id(session: Session) -> str:
    """Server-only allocator. Callers cannot supply this value."""
    for _ in range(8):
        candidate = f"JRY-{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}"
        if ASSISTANT_ID_RE.fullmatch(candidate) is None:
            continue
        taken = (
            session.query(AssistantProfile.assistant_id)
            .filter(AssistantProfile.assistant_id == candidate)
            .first()
        )
        if taken is None:
            return candidate
    raise RuntimeError("Could not allocate an assistant_id.")
