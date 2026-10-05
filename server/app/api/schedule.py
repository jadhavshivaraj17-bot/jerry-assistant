"""Account reminders, alarms, and calendar events."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.services.identity_service import IdentityService
from app.services.schedule_service import ScheduleService

from .deps import Access, get_access, get_identity, get_session

router = APIRouter(prefix="/v1/schedule")


class ItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str = "reminder"
    title: str
    when: str
    timezone: str = "UTC"
    notes: str | None = None
    important: bool = True


class ItemPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = None
    when: str | None = None
    timezone: str | None = None
    notes: str | None = None
    important: bool | None = None
    status: str | None = None


class EventIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    when: str
    timezone: str = "UTC"


class BriefingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timezone: str = "UTC"


class BriefingChoiceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    spoken: bool
    time: str | None = None


def get_schedule(identity: IdentityService = Depends(get_identity)) -> ScheduleService:
    return ScheduleService(identity)


@router.get("/items")
def list_items(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    schedule: ScheduleService = Depends(get_schedule),
) -> dict:
    return schedule.list_items(session, user_id=access.user.id)


@router.post("/items")
def create_item(
    body: ItemIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    schedule: ScheduleService = Depends(get_schedule),
) -> dict:
    return schedule.create_item(
        session,
        user_id=access.user.id,
        now=utcnow(),
        kind=body.kind,
        title=body.title,
        when=body.when,
        timezone=body.timezone,
        notes=body.notes,
        important=body.important,
        device_id=access.device.id if access.device else None,
    )


@router.put("/items/{item_id}")
def update_item(
    item_id: str,
    body: ItemPatch,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    schedule: ScheduleService = Depends(get_schedule),
) -> dict:
    return schedule.update_item(
        session,
        user_id=access.user.id,
        item_id=item_id,
        now=utcnow(),
        title=body.title,
        when=body.when,
        timezone=body.timezone,
        notes=body.notes,
        important=body.important,
        status=body.status,
    )


@router.delete("/items/{item_id}")
def delete_item(
    item_id: str,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    schedule: ScheduleService = Depends(get_schedule),
) -> dict:
    return schedule.delete_item(session, user_id=access.user.id, item_id=item_id)


@router.get("/calendar")
def list_events(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    schedule: ScheduleService = Depends(get_schedule),
) -> dict:
    return schedule.list_events(session, user_id=access.user.id)


@router.post("/calendar")
def add_event(
    body: EventIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    schedule: ScheduleService = Depends(get_schedule),
) -> dict:
    return schedule.add_event(
        session,
        user_id=access.user.id,
        now=utcnow(),
        title=body.title,
        when=body.when,
        timezone=body.timezone,
        device_id=access.device.id if access.device else None,
    )


@router.post("/briefing")
def briefing(
    body: BriefingIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    schedule: ScheduleService = Depends(get_schedule),
) -> dict:
    return schedule.briefing(session, user_id=access.user.id, now=utcnow(), timezone=body.timezone)


@router.get("/briefing")
def briefing_choice(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    schedule: ScheduleService = Depends(get_schedule),
) -> dict:
    return schedule.briefing_choice(session, user_id=access.user.id)


@router.put("/briefing")
def set_briefing_choice(
    body: BriefingChoiceIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    schedule: ScheduleService = Depends(get_schedule),
) -> dict:
    return schedule.set_briefing_choice(
        session,
        user_id=access.user.id,
        spoken=body.spoken,
        time=body.time,
        now=utcnow(),
    )
