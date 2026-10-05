from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.domain import InputChannel, NameSource
from app.models import User
from app.services.identity_service import IdentityService, MutationResult, profile_view

from .deps import current_user, get_identity, get_session

router = APIRouter(prefix="/v1/identity")


class CreateProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = None
    device_id: str | None = None


class ApplyNameIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str
    device_id: str | None = None


class UtteranceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    channel: InputChannel
    device_id: str | None = None


class DeviceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: str | None = None


class SuggestNameIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    personalities: list[str] | None = None
    locale: str | None = None
    rejected: list[str] | None = None
    previous: str | None = None
    current: str | None = None
    count: int = 1


class ValidateNameIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str
    personalities: list[str] | None = None
    locale: str | None = None
    rejected: list[str] | None = None
    current: str | None = None


def respond(result: MutationResult) -> JSONResponse:
    if result.status == "rejected":
        code = {
            "rate_limited": 429,
            "invalid_name": 422,
            "blocked_name": 422,
            "naming_policy": 422,
            "child_restricted": 403,
            "not_authenticated": 401,
            "untrusted_channel": 403,
            "profile_exists": 409,
        }.get(result.reason or "", 400)
    else:
        code = 200
    return JSONResponse(result.as_dict(), status_code=code)


@router.get("/profile")
def get_profile(
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
) -> dict:
    profile = identity.get_profile(session, user_id=user.id)
    return profile_view(profile)


@router.post("/profile")
def create_profile(
    body: CreateProfileIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
) -> JSONResponse:
    result = identity.create_profile(
        session,
        user_id=user.id,
        actor=user.id,
        now=utcnow(),
        display_name=body.display_name,
        name_source=NameSource.USER_TYPED.value if body.display_name else None,
        device_id=body.device_id,
    )
    return respond(result)


@router.post("/name/suggest")
def suggest_name(
    body: SuggestNameIn,
    _user: User = Depends(current_user),
    identity: IdentityService = Depends(get_identity),
) -> dict:
    return identity.suggest_names(
        personalities=body.personalities,
        locale=body.locale,
        rejected=body.rejected,
        previous=body.previous,
        current=body.current,
        count=body.count,
    )


@router.post("/name/validate")
def validate_name(
    body: ValidateNameIn,
    _user: User = Depends(current_user),
    identity: IdentityService = Depends(get_identity),
) -> dict:
    verdict = identity.validate_name(
        body.display_name,
        personalities=body.personalities,
        locale=body.locale,
        rejected=body.rejected,
        current=body.current,
    )
    return verdict.as_dict()


@router.post("/name/apply")
def apply_name(
    body: ApplyNameIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
) -> JSONResponse:
    result = identity.apply_display_name(
        session,
        user_id=user.id,
        new_name=body.display_name,
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=user.id,
        now=utcnow(),
        device_id=body.device_id,
    )
    return respond(result)


@router.post("/name/undo")
def undo_name(
    body: DeviceIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
) -> JSONResponse:
    result = identity.undo_last_rename(
        session,
        user_id=user.id,
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=user.id,
        now=utcnow(),
        device_id=body.device_id,
    )
    return respond(result)


@router.post("/name/revert")
def revert_name(
    body: DeviceIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
) -> JSONResponse:
    result = identity.revert_to_previous(
        session,
        user_id=user.id,
        channel=InputChannel.SETTINGS,
        authenticated=True,
        actor=user.id,
        now=utcnow(),
        device_id=body.device_id,
    )
    return respond(result)


@router.get("/name/history")
def name_history(
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
) -> dict:
    profile = identity.get_profile(session, user_id=user.id)
    rows = identity.list_name_history(session, user_id=user.id)
    return {
        "assistant_id": profile.assistant_id,
        "entries": [
            {
                "previous_name": row.previous_name,
                "new_name": row.new_name,
                "name_source": row.name_source,
                "actor": row.actor,
                "device_id": row.device_id,
                "channel": row.channel,
                "change_kind": row.change_kind,
                "changed_at": row.changed_at.isoformat(timespec="seconds"),
            }
            for row in rows
        ],
    }


@router.post("/utterances")
def utterance(
    body: UtteranceIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
) -> JSONResponse:
    result = identity.handle_utterance(
        session,
        user_id=user.id,
        text=body.text,
        channel=body.channel,
        authenticated=True,
        actor=user.id,
        now=utcnow(),
        device_id=body.device_id,
    )
    return respond(result)
