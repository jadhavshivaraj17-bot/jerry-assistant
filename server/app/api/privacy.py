"""Export, reset, erasure, and privacy-safe counts."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.services.identity_service import IdentityService
from app.services.privacy_service import PrivacyService, load_failures

from .deps import Access, get_access, get_identity, get_session

router = APIRouter(prefix="/v1/privacy")


class ConfirmIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmation: str


class EventIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event: str
    detail: str | None = None


def get_privacy(identity: IdentityService = Depends(get_identity)) -> PrivacyService:
    return PrivacyService(identity)


@router.get("/export")
def export_data(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    privacy: PrivacyService = Depends(get_privacy),
) -> dict:
    return privacy.export(session, user_id=access.user.id, now=utcnow())


@router.post("/reset-personality")
def reset_personality(
    body: ConfirmIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    privacy: PrivacyService = Depends(get_privacy),
) -> dict:
    return privacy.reset_personality(session, user_id=access.user.id, confirmation=body.confirmation, now=utcnow())


@router.post("/reset-everything")
def reset_everything(
    body: ConfirmIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    privacy: PrivacyService = Depends(get_privacy),
) -> dict:
    return privacy.reset_everything(session, user_id=access.user.id, confirmation=body.confirmation, now=utcnow())


@router.post("/erase")
def erase(
    body: ConfirmIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    privacy: PrivacyService = Depends(get_privacy),
) -> dict:
    return privacy.erase(session, user_id=access.user.id, confirmation=body.confirmation, now=utcnow())


@router.post("/events")
def events(
    body: EventIn,
    _access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    privacy: PrivacyService = Depends(get_privacy),
) -> dict:
    return privacy.record_event(session, event=body.event, detail=body.detail, now=utcnow())


@router.get("/failures")
def failures() -> dict:
    return load_failures()
