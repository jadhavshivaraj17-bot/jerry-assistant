from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.models import User
from app.services.voice_profile import VoiceProfileService
from app.services.wake_phrase import WakePhraseService

from .deps import current_user, get_identity, get_session

router = APIRouter(prefix="/v1/identity")


class WakeCheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phrase: str
    style: str | None = None


class WakeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    style: str
    phrase: str | None = None
    accept_risk: bool = False
    device_id: str | None = None


class VoiceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    voice_id: str | None = None
    speed: float | None = None
    pitch: float | None = None
    tone: str | None = None
    formality: str | None = None
    humor_level: str | None = None
    response_length: str | None = None
    device_id: str | None = None


class PronunciationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    utterance: str = ""
    pronunciation: str | None = None
    device_id: str | None = None


def get_voices(identity=Depends(get_identity)) -> VoiceProfileService:
    return VoiceProfileService(identity)


def get_wakes() -> WakePhraseService:
    return WakePhraseService()


@router.post("/wake/check")
def check_wake(body: WakeCheckIn, _user: User = Depends(current_user), wakes: WakePhraseService = Depends(get_wakes)) -> dict:
    return wakes.assess(body.phrase, style=body.style).as_dict()


@router.post("/wake/options")
def wake_options(
    body: WakeCheckIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    identity=Depends(get_identity),
    wakes: WakePhraseService = Depends(get_wakes),
) -> dict:
    name = body.phrase
    if not name:
        profile = identity.get_profile(session, user_id=user.id)
        name = profile.display_name or ""
    return wakes.options(name)


@router.post("/wake")
def set_wake(
    body: WakeIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    voices: VoiceProfileService = Depends(get_voices),
) -> JSONResponse:
    result = voices.set_wake(
        session,
        user_id=user.id,
        actor=user.id,
        now=utcnow(),
        style=body.style,
        phrase=body.phrase,
        accept_risk=body.accept_risk,
        device_id=body.device_id,
    )
    code = 422 if result.get("status") == "rejected" or result.get("ok") is False else 200
    if result.get("blocked"):
        code = 422
    return JSONResponse(result, status_code=code)


@router.post("/voice")
def set_voice(
    body: VoiceIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    voices: VoiceProfileService = Depends(get_voices),
) -> dict:
    return voices.set_voice(
        session,
        user_id=user.id,
        actor=user.id,
        now=utcnow(),
        device_id=body.device_id,
        voice_id=body.voice_id,
        speed=body.speed,
        pitch=body.pitch,
        tone=body.tone,
        formality=body.formality,
        humor_level=body.humor_level,
        response_length=body.response_length,
    )


@router.get("/voice/preview")
def preview_voice(
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    voices: VoiceProfileService = Depends(get_voices),
) -> dict:
    return voices.preview(session, user_id=user.id)


@router.post("/voice/pronunciation")
def pronunciation(
    body: PronunciationIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    voices: VoiceProfileService = Depends(get_voices),
) -> dict:
    return voices.pronunciation(
        session,
        user_id=user.id,
        actor=user.id,
        now=utcnow(),
        utterance=body.utterance,
        pronunciation=body.pronunciation,
        device_id=body.device_id,
    )
