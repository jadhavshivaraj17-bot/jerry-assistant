"""Tasks Jerry can describe but not finish yet.

Food orders, flight bookings, other bots, and meetings wait here. Confirming
a purchase records consent only. Nothing is ordered, paid, or sent.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy.orm import Session

from app.errors import IdentityError
from app.models import TaskHandoff
from app.services.fraud import financial_refusal

PURCHASE_KINDS = frozenset({"food", "flight_book", "shopping_buy"})
KNOWN_KINDS = PURCHASE_KINDS | frozenset({"flight_lookup", "bots", "meeting", "generic"})


def create_handoff(
    session: Session,
    *,
    user_id: str,
    kind: str,
    utterance: str,
    confirmed: bool,
    now: datetime,
) -> dict:
    label = (kind or "generic").strip().lower()
    if label not in KNOWN_KINDS:
        raise IdentityError("invalid_action", "That task kind is not available.")
    text = (utterance or "").strip()
    if not text:
        raise IdentityError("invalid_action", "Say what to hand off.")
    if financial_refusal(text) or label in {"bank", "card", "investment"}:
        raise IdentityError(
            "invalid_action",
            "I don't access banking, cards, investments, or financial accounts.",
        )
    needs = label in PURCHASE_KINDS
    if needs and not confirmed:
        status = "pending_confirmation"
        message = "Waiting for a typed confirmation. Nothing was ordered or sent."
    elif needs and confirmed:
        status = "accepted"
        message = "Confirmed for a later agent. Nothing was ordered, booked, or sent."
    else:
        status = "pending"
        message = "Queued for a later agent. Nothing was sent."
    row = TaskHandoff(
        id=str(uuid.uuid4()),
        user_id=user_id,
        kind=label,
        utterance=text[:500],
        status=status,
        needs_confirmation=needs,
        confirmed=bool(confirmed) and needs,
        delegated=False,
        created_at=now,
    )
    session.add(row)
    session.flush()
    return _view(row, message)


def list_handoffs(session: Session, *, user_id: str) -> dict:
    rows = (
        session.query(TaskHandoff)
        .filter(TaskHandoff.user_id == user_id)
        .order_by(TaskHandoff.created_at.asc())
        .all()
    )
    return {"tasks": [_view(row, "") for row in rows]}


def _view(row: TaskHandoff, message: str) -> dict:
    return {
        "id": row.id,
        "kind": row.kind,
        "status": row.status,
        "needs_confirmation": row.needs_confirmation,
        "confirmed": row.confirmed,
        "delegated": False,
        "utterance": row.utterance,
        "message": message,
    }
