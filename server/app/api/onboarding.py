from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.domain import InputChannel
from app.models import User
from app.services.onboarding import OnboardingService, OnboardingView

from .deps import current_user, get_identity, get_session

router = APIRouter(prefix="/v1/onboarding")


class StartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    variant: str = "full"
    locale: str = "en"
    device_id: str | None = None
    restart: bool = False


class QuickIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    locale: str = "en"
    device_id: str | None = None


class StepIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str
    value: Any = None
    device_id: str | None = None


class UtteranceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    device_id: str | None = None


def get_onboarding(identity=Depends(get_identity)) -> OnboardingService:
    return OnboardingService(identity)


def respond(view: OnboardingView) -> JSONResponse:
    code = 200
    if view.reason in {"invalid_name", "blocked_name"}:
        code = 422
    elif view.reason == "rate_limited":
        code = 429
    return JSONResponse(view.as_dict(), status_code=code)


@router.get("")
def current(
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    onboarding: OnboardingService = Depends(get_onboarding),
) -> dict:
    return onboarding.current(session, user_id=user.id).as_dict()


@router.post("/start")
def start(
    body: StartIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    onboarding: OnboardingService = Depends(get_onboarding),
) -> dict:
    view = onboarding.start(
        session,
        user_id=user.id,
        actor=user.id,
        now=utcnow(),
        variant=body.variant,
        locale=body.locale,
        device_id=body.device_id,
        restart=body.restart,
    )
    return view.as_dict()


@router.post("/quick")
def quick(
    body: QuickIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    onboarding: OnboardingService = Depends(get_onboarding),
) -> dict:
    view = onboarding.quick(
        session,
        user_id=user.id,
        actor=user.id,
        now=utcnow(),
        locale=body.locale,
        device_id=body.device_id,
    )
    return view.as_dict()


@router.post("/step")
def step(
    body: StepIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    onboarding: OnboardingService = Depends(get_onboarding),
) -> JSONResponse:
    view = onboarding.submit(
        session,
        user_id=user.id,
        actor=user.id,
        now=utcnow(),
        action=body.action,
        value=body.value,
        device_id=body.device_id,
        channel=InputChannel.SETTINGS,
    )
    return respond(view)


@router.post("/utterance")
def utterance(
    body: UtteranceIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    onboarding: OnboardingService = Depends(get_onboarding),
) -> JSONResponse:
    view = onboarding.utter(
        session,
        user_id=user.id,
        actor=user.id,
        now=utcnow(),
        text=body.text,
        device_id=body.device_id,
    )
    return respond(view)
