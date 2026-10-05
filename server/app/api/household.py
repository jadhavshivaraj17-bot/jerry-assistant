"""Household profiles, the shared space, speaker enrollment, and workspace naming policy."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.services.household_service import HouseholdService
from app.services.identity_service import IdentityService

from .deps import Access, get_access, get_identity, get_session

router = APIRouter(prefix="/v1/household")


class HouseholdIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str


class MemberIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str
    role: str
    birth_year: int | None = None
    personality: list[str] | None = None


class SwitchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: str
    user_id: str
    parent_confirmed: bool = False
    parent_pin: str | None = None


class PinIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pin: str


class SharedIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool


class NoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str


class ControlsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str
    controls: dict


class PolicyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: str
    names: list[str] = Field(default_factory=list)
    bounds: dict = Field(default_factory=dict)


class ConsentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consent: bool


def get_household(identity: IdentityService = Depends(get_identity)) -> HouseholdService:
    return HouseholdService(identity)


@router.get("/current")
def current(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    household: HouseholdService = Depends(get_household),
) -> dict:
    found = household.view_for_user(session, user_id=access.user.id)
    return {"household": found}


@router.post("")
def create(
    body: HouseholdIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    household: HouseholdService = Depends(get_household),
) -> dict:
    return household.create_household(session, owner_user_id=access.user.id, name=body.name, now=utcnow())


@router.post("/members")
def add_member(
    body: MemberIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    household: HouseholdService = Depends(get_household),
) -> dict:
    return household.add_member(
        session,
        actor_user_id=access.user.id,
        label=body.label,
        role=body.role,
        birth_year=body.birth_year,
        personality=body.personality,
        now=utcnow(),
    )


@router.post("/switch")
def switch(
    body: SwitchIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    household: HouseholdService = Depends(get_household),
) -> dict:
    return household.switch_profile(
        session,
        actor_user_id=access.user.id,
        device_id=body.device_id,
        member_user_id=body.user_id,
        parent_confirmed=body.parent_confirmed,
        parent_pin=body.parent_pin,
        now=utcnow(),
    )


@router.post("/parent-pin")
def parent_pin(
    body: PinIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    household: HouseholdService = Depends(get_household),
) -> dict:
    return household.set_parent_pin(session, actor_user_id=access.user.id, pin=body.pin, now=utcnow())


@router.post("/shared")
def shared(
    body: SharedIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    household: HouseholdService = Depends(get_household),
) -> dict:
    return household.set_shared_space(session, actor_user_id=access.user.id, enabled=body.enabled, now=utcnow())


@router.post("/memories")
def add_memory(
    body: NoteIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    household: HouseholdService = Depends(get_household),
) -> dict:
    return household.add_memory(session, actor_user_id=access.user.id, content=body.content, now=utcnow())


@router.get("/memories/{user_id}")
def memories(
    user_id: str,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    household: HouseholdService = Depends(get_household),
) -> dict:
    return household.list_memories(session, actor_user_id=access.user.id, subject_user_id=user_id)


@router.post("/notes")
def add_note(
    body: NoteIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    household: HouseholdService = Depends(get_household),
) -> dict:
    return household.add_shared_note(session, actor_user_id=access.user.id, content=body.content, now=utcnow())


@router.get("/notes")
def notes(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    household: HouseholdService = Depends(get_household),
) -> dict:
    return household.list_shared_notes(session, actor_user_id=access.user.id)


@router.post("/controls")
def controls(
    body: ControlsIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    household: HouseholdService = Depends(get_household),
) -> dict:
    return household.set_controls(
        session,
        actor_user_id=access.user.id,
        member_user_id=body.user_id,
        controls=body.controls,
        now=utcnow(),
    )


@router.post("/naming-policy")
def naming_policy(
    body: PolicyIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    household: HouseholdService = Depends(get_household),
) -> dict:
    return household.set_naming_policy(
        session,
        actor_user_id=access.user.id,
        mode=body.mode,
        names=body.names,
        bounds=body.bounds,
        now=utcnow(),
    )


@router.post("/speaker")
def enroll(
    body: ConsentIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    household: HouseholdService = Depends(get_household),
) -> dict:
    return household.enroll_speaker(session, user_id=access.user.id, consent=body.consent, now=utcnow())


@router.delete("/speaker")
def delete_speaker(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    household: HouseholdService = Depends(get_household),
) -> dict:
    return household.delete_speaker(session, user_id=access.user.id, now=utcnow())
