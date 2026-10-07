"""Pilot routes. Tokens are not accepted. Confirmation words start empty."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.services.identity_service import IdentityService
from app.services.integrations import oauth_plan
from app.services.pilot import PilotService

from .deps import Access, get_access, get_identity, get_session

router = APIRouter(prefix="/v1/pilot")


class CvIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str


class AutoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool
    confirmation: str = ""
    confirmation_channel: str = "typed"
    device_unlocked: bool = True
    untrusted_text: str = ""


class FlagIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool


class ApplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmation: str = ""
    confirmation_channel: str = "typed"
    device_unlocked: bool = True
    untrusted_text: str = ""


class BrandIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company: str


class AccountIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str
    label: str = ""


class PostIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str
    text: str = ""
    confirmation: str = ""
    confirmation_channel: str = "typed"
    device_unlocked: bool = True
    untrusted_text: str = ""


class TaskIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: str
    action: str
    title: str = ""


class ConnectorIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    endpoint: str = ""


class InboundIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str


class CallIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    number: str
    goal: str


class PlaceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmation: str = ""
    callee_consent: bool = False
    confirmation_channel: str = "typed"
    device_unlocked: bool = True
    untrusted_text: str = ""


class LimitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cents: int


class LineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    qty: int
    cents: int


class OrderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = "Order"
    lines: list[LineIn]


class RegionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    region: str = ""


class DailyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cents: int


class ResultIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str = ""
    url: str = ""


class OAuthPlanIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str
    client_id: str
    redirect_uri: str
    state: str = ""


class PhoneInboundIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    From: str = ""
    Body: str = ""


def get_pilot() -> PilotService:
    return PilotService()


def _typed(body) -> dict:
    return {
        "confirmation_channel": body.confirmation_channel,
        "device_unlocked": body.device_unlocked,
        "untrusted_text": body.untrusted_text,
    }


@router.get("")
def state(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.state(session, profile=profile)


@router.post("/cv")
def cv(
    body: CvIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.save_cv(session, profile=profile, text=body.text, now=utcnow())


@router.post("/auto-apply")
def auto_apply(
    body: AutoIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.set_auto_apply(session, profile=profile, enabled=body.enabled, confirmation=body.confirmation, **_typed(body))


@router.post("/browser")
def browser(
    body: FlagIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.set_browser(session, profile=profile, enabled=body.enabled)


@router.post("/jobs/search")
def search(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.search_jobs(session, profile=profile, now=utcnow())


@router.post("/jobs/{job_id}/draft")
def draft_job(
    job_id: str,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.draft_application(session, profile=profile, job_id=job_id, now=utcnow())


@router.post("/applications/{application_id}/apply")
def apply(
    application_id: str,
    body: ApplyIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.apply(session, profile=profile, application_id=application_id, confirmation=body.confirmation, **_typed(body))


@router.post("/brand")
def brand(
    body: BrandIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.save_brand(session, profile=profile, company=body.company, now=utcnow())


@router.post("/brand/{brand_id}/posts")
def posts(
    brand_id: str,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.plan_posts(session, profile=profile, brand_id=brand_id, now=utcnow())


@router.post("/accounts")
def accounts(
    body: AccountIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.connect_account(session, profile=profile, provider=body.provider, label=body.label, now=utcnow())


@router.post("/posts/{post_id}")
def review_post(
    post_id: str,
    body: PostIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.review_post(
        session,
        profile=profile,
        post_id=post_id,
        action=body.action,
        text=body.text,
        confirmation=body.confirmation,
        now=utcnow(),
        **_typed(body),
    )


@router.post("/tasks")
def add_task(
    body: TaskIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.add_task(session, profile=profile, role=body.role, action=body.action, title=body.title, now=utcnow())


@router.post("/tasks/run")
def run_tasks(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.run_tasks(session, profile=profile)


@router.post("/connectors")
def connectors(
    body: ConnectorIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.add_connector(session, profile=profile, kind=body.kind, endpoint=body.endpoint, now=utcnow())


@router.post("/connectors/{connector_id}/inbound")
def inbound(
    connector_id: str,
    body: InboundIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.inbound(session, profile=profile, connector_id=connector_id, text=body.text, now=utcnow())


@router.post("/calls")
def draft_call(
    body: CallIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.draft_call(session, profile=profile, number=body.number, goal=body.goal, now=utcnow())


@router.post("/calls/{call_id}/place")
def place_call(
    call_id: str,
    body: PlaceIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.place_call(
        session,
        profile=profile,
        call_id=call_id,
        confirmation=body.confirmation,
        callee_consent=body.callee_consent,
        **_typed(body),
    )


@router.post("/recording")
def recording(
    body: AutoIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.set_recording(session, profile=profile, enabled=body.enabled, confirmation=body.confirmation, **_typed(body))


@router.post("/limit")
def limit(
    body: LimitIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.set_limit(session, profile=profile, cents=body.cents)


@router.post("/orders")
def order(
    body: OrderIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.prepare_order(
        session,
        profile=profile,
        title=body.title,
        lines=[line.model_dump() for line in body.lines],
        now=utcnow(),
    )


@router.post("/orders/{order_id}/buy")
def buy(
    order_id: str,
    body: ApplyIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.buy(session, profile=profile, order_id=order_id, confirmation=body.confirmation, **_typed(body))


@router.post("/region")
def region(
    body: RegionIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.set_region(session, profile=profile, region=body.region)


@router.post("/inbound-calls")
def inbound_calls(
    body: FlagIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.set_inbound(session, profile=profile, enabled=body.enabled)


@router.post("/daily-limit")
def daily_limit(
    body: DailyIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.set_daily_limit(session, profile=profile, cents=body.cents)


@router.post("/oauth/plan")
def oauth(
    body: OAuthPlanIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
) -> dict:
    identity.get_profile(session, user_id=access.user.id)
    return oauth_plan(body.provider, client_id=body.client_id, redirect_uri=body.redirect_uri, state=body.state)


@router.post("/posts/{post_id}/result")
def post_result(
    post_id: str,
    body: ResultIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.record_post_result(session, profile=profile, post_id=post_id, status=body.status, url=body.url)


@router.post("/calls/inbound")
def call_inbound(
    body: PhoneInboundIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.take_inbound(session, profile=profile, form={"From": body.From, "Body": body.Body}, now=utcnow())


@router.post("/calls/{call_id}/hangup")
def hangup(
    call_id: str,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    identity: IdentityService = Depends(get_identity),
    pilot: PilotService = Depends(get_pilot),
) -> dict:
    profile = identity.get_profile(session, user_id=access.user.id)
    return pilot.hangup(session, profile=profile, call_id=call_id)
