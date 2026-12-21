"""External-agent handoff. Purchases stay unconfirmed until the owner says so."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.services.handoff import create_handoff, list_handoffs

from .deps import Access, get_access, get_session

router = APIRouter(prefix="/v1/tasks")


class HandoffIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    utterance: str
    confirmed: bool = False


@router.post("/handoff")
def create(
    body: HandoffIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
) -> dict:
    return create_handoff(
        session,
        user_id=access.user.id,
        kind=body.kind,
        utterance=body.utterance,
        confirmed=body.confirmed,
        now=utcnow(),
    )


@router.get("/handoff")
def listing(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
) -> dict:
    return list_handoffs(session, user_id=access.user.id)
