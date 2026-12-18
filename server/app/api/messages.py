"""Inbox, drafts, and confirmed sends. Secrets are not on this API."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.services.identity_service import IdentityService
from app.services.message_service import MessageService

from .deps import Access, get_access, get_identity, get_session

router = APIRouter(prefix="/v1/messages")


class ConnectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str
    address: str
    host: str | None = None


class IngestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    sender: str
    body: str
    recipient: str | None = None
    subject: str | None = None


class DraftIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    recipient: str
    body: str
    subject: str | None = None
    channel: str = "user_text"


class ReplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channel: str = "user_text"


class SendIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmed: bool = False
    recipient: str
    body: str


def get_messages(identity: IdentityService = Depends(get_identity)) -> MessageService:
    return MessageService(identity)


@router.get("/policy")
def policy(
    access: Access = Depends(get_access),
    messages: MessageService = Depends(get_messages),
) -> dict:
    del access
    return messages.policy()


@router.get("/accounts")
def list_accounts(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    messages: MessageService = Depends(get_messages),
) -> dict:
    return messages.list_accounts(session, user_id=access.user.id)


@router.post("/accounts")
def connect(
    body: ConnectIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    messages: MessageService = Depends(get_messages),
) -> dict:
    return messages.connect(
        session,
        user_id=access.user.id,
        provider=body.provider,
        address=body.address,
        host=body.host,
        now=utcnow(),
    )


@router.post("/accounts/{account_id}/ready")
def mark_ready(
    account_id: str,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    messages: MessageService = Depends(get_messages),
) -> dict:
    return messages.mark_ready(session, user_id=access.user.id, account_id=account_id)


@router.get("/inbox")
def list_inbox(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    messages: MessageService = Depends(get_messages),
) -> dict:
    return messages.list_inbox(session, user_id=access.user.id)


@router.post("/inbox")
def ingest(
    body: IngestIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    messages: MessageService = Depends(get_messages),
) -> dict:
    return messages.ingest(
        session,
        user_id=access.user.id,
        kind=body.kind,
        sender=body.sender,
        body=body.body,
        recipient=body.recipient,
        subject=body.subject,
        now=utcnow(),
    )


@router.post("/summary")
def summarize(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    messages: MessageService = Depends(get_messages),
) -> dict:
    return messages.summarize(session, user_id=access.user.id)


@router.get("/drafts")
def list_drafts(
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    messages: MessageService = Depends(get_messages),
) -> dict:
    return messages.list_drafts(session, user_id=access.user.id)


@router.post("/drafts")
def draft(
    body: DraftIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    messages: MessageService = Depends(get_messages),
) -> dict:
    return messages.draft(
        session,
        user_id=access.user.id,
        kind=body.kind,
        recipient=body.recipient,
        body=body.body,
        subject=body.subject,
        channel=body.channel,
        now=utcnow(),
    )


@router.post("/inbox/{item_id}/reply")
def draft_reply(
    item_id: str,
    body: ReplyIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    messages: MessageService = Depends(get_messages),
) -> dict:
    return messages.draft_reply(
        session,
        user_id=access.user.id,
        item_id=item_id,
        channel=body.channel,
        now=utcnow(),
    )


@router.post("/drafts/{draft_id}/mark-done")
def mark_done(
    draft_id: str,
    body: SendIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    messages: MessageService = Depends(get_messages),
) -> dict:
    return messages.confirm_send(
        session,
        user_id=access.user.id,
        draft_id=draft_id,
        recipient=body.recipient,
        body=body.body,
        confirmed=body.confirmed,
        now=utcnow(),
    )


class DeviceSentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient: str
    body: str


@router.post("/drafts/{draft_id}/device-sent")
def mark_device_sent(
    draft_id: str,
    body: DeviceSentIn,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    messages: MessageService = Depends(get_messages),
) -> dict:
    return messages.mark_device_sent(
        session,
        user_id=access.user.id,
        draft_id=draft_id,
        recipient=body.recipient,
        body=body.body,
        now=utcnow(),
    )


@router.post("/drafts/{draft_id}/cancel")
def cancel(
    draft_id: str,
    access: Access = Depends(get_access),
    session: Session = Depends(get_session),
    messages: MessageService = Depends(get_messages),
) -> dict:
    return messages.cancel(session, user_id=access.user.id, draft_id=draft_id)
