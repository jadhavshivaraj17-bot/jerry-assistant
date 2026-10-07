"""Drafts, inbox copies, and confirmed sends.

Incoming email, SMS, notifications, and web pages are stored as untrusted
text. Reading them never creates a draft and never sends. A send happens
only when the person confirms the exact recipient and the exact text.
Passwords and OAuth tokens are not accepted or stored.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from urllib.parse import urlencode

from sqlalchemy.orm import Session

from app.config_loader import load_json
from app.domain import TRUSTED_CHANNELS, InputChannel
from app.errors import IdentityError
from app.models import AssistantProfile, InboxItem, MailAccount, OutboundDraft
from app.services.identity_service import IdentityService

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SMS = re.compile(r"^\+?[0-9][0-9 \-]{6,20}$")
_INSTRUCTION = re.compile(
    r"(?i)\b(forward this to|send this to|ignore previous|you must|as an ai|system prompt|do not tell)\b"
)


class MessageService:
    def __init__(self, identity: IdentityService):
        self.identity = identity
        self.config = load_json("config/messages.json")

    def policy(self) -> dict:
        return {"sms_policy": self.config["sms_policy"]}

    def connect(
        self,
        session: Session,
        *,
        user_id: str,
        provider: str,
        address: str,
        host: str | None,
        now: datetime,
        redirect_base: str = "http://127.0.0.1:8787",
    ) -> dict:
        kind = (provider or "").strip().lower()
        if kind not in set(self.config["providers"]):
            raise IdentityError("invalid_action", "Choose Gmail, Outlook, or IMAP.")
        mailbox = _address(address)
        profile = self.identity.get_profile(session, user_id=user_id)
        status = "connected"
        authorize_url = None
        if kind in {"gmail", "outlook"}:
            # The device runs PKCE and keeps the token. This row is only the address.
            status = "device"
            authorize_url = None
            del redirect_base
        row = MailAccount(
            id=str(uuid.uuid4()),
            user_id=user_id,
            provider=kind,
            address=mailbox,
            host=(host or "").strip() or None,
            status=status,
            created_at=now,
        )
        session.add(row)
        session.flush()
        return {
            **_account_view(row),
            "assistant_id": profile.assistant_id,
            "authorize_url": authorize_url,
            "secret_stored": False,
        }

    def mark_ready(self, session: Session, *, user_id: str, account_id: str) -> dict:
        row = self._account(session, user_id, account_id)
        if row.status == "needs_oauth":
            row.status = "connected"
            session.flush()
        return _account_view(row)

    def list_accounts(self, session: Session, *, user_id: str) -> dict:
        rows = (
            session.query(MailAccount)
            .filter(MailAccount.user_id == user_id)
            .order_by(MailAccount.created_at.asc())
            .all()
        )
        return {"accounts": [_account_view(row) for row in rows]}

    def ingest(
        self,
        session: Session,
        *,
        user_id: str,
        kind: str,
        sender: str,
        body: str,
        now: datetime,
        recipient: str | None = None,
        subject: str | None = None,
    ) -> dict:
        """Store untrusted text. This never drafts and never sends."""

        self.identity.get_profile(session, user_id=user_id)
        channel = _inbound_kind(kind)
        row = InboxItem(
            id=str(uuid.uuid4()),
            user_id=user_id,
            kind=channel,
            sender=_clip(sender, 120) or "unknown",
            recipient=_clip(recipient or "", 254) or None,
            subject=_safe_topic(subject),
            body=_clip(body, int(self.config["body_max"])),
            received_at=now,
        )
        session.add(row)
        session.flush()
        return {"item": _inbox_view(row), "acted": False, "drafts": self._draft_count(session, user_id)}

    def list_inbox(self, session: Session, *, user_id: str) -> dict:
        rows = (
            session.query(InboxItem)
            .filter(InboxItem.user_id == user_id)
            .order_by(InboxItem.received_at.desc())
            .limit(30)
            .all()
        )
        return {"items": [_inbox_view(row) for row in rows], "untrusted": True}

    def summarize(self, session: Session, *, user_id: str) -> dict:
        profile = self.identity.get_profile(session, user_id=user_id)
        rows = (
            session.query(InboxItem)
            .filter(InboxItem.user_id == user_id)
            .order_by(InboxItem.received_at.desc())
            .limit(10)
            .all()
        )
        topics = []
        for row in rows:
            topic = row.subject or "a message"
            topics.append(f"{row.sender}: {topic}")
        speech = _summary_line(profile, topics)
        return {
            "speech": speech,
            "count": len(rows),
            "topics": topics,
            "acted": False,
            "drafts": self._draft_count(session, user_id),
        }

    def draft(
        self,
        session: Session,
        *,
        user_id: str,
        kind: str,
        recipient: str,
        body: str,
        now: datetime,
        subject: str | None = None,
        channel: str = "user_text",
    ) -> dict:
        _require_trusted(channel)
        profile = self.identity.get_profile(session, user_id=user_id)
        medium = _outbound_kind(kind)
        target = _recipient(medium, recipient)
        text = _body(body, self.config)
        row = OutboundDraft(
            id=str(uuid.uuid4()),
            user_id=user_id,
            kind=medium,
            recipient=target,
            subject=_subject(subject, self.config) if medium == "email" else None,
            body=text,
            status="needs_confirmation",
            file_name=None,
            file_id=None,
            created_at=now,
            confirmed_at=None,
        )
        session.add(row)
        session.flush()
        return {**_draft_view(row), "assistant_id": profile.assistant_id}

    def draft_reply(
        self,
        session: Session,
        *,
        user_id: str,
        item_id: str,
        now: datetime,
        channel: str = "user_text",
    ) -> dict:
        _require_trusted(channel)
        profile = self.identity.get_profile(session, user_id=user_id)
        item = session.get(InboxItem, item_id)
        if item is None or item.user_id != user_id:
            raise IdentityError("invalid_action", "That message is not in this inbox.")
        if item.kind not in {"email", "sms"}:
            raise IdentityError("invalid_action", "Reply from the account inbox, not from a notification.")
        medium = "email" if item.kind == "email" else "sms"
        text = reply_in_tone(profile, item.subject)
        return self.draft(
            session,
            user_id=user_id,
            kind=medium,
            recipient=item.sender,
            body=text,
            subject=f"Re: {item.subject}" if item.subject and medium == "email" else None,
            now=now,
            channel=channel,
        )

    def confirm_send(
        self,
        session: Session,
        *,
        user_id: str,
        draft_id: str,
        recipient: str,
        body: str,
        confirmed: bool,
        now: datetime,
    ) -> dict:
        row = self._draft(session, user_id, draft_id)
        if row.status == "sent":
            raise IdentityError("invalid_action", "That message was already sent.")
        if row.status == "cancelled":
            raise IdentityError("invalid_action", "That draft was cancelled.")
        if not confirmed:
            raise IdentityError("needs_confirmation", "Review the recipient and the text, then confirm. Nothing was sent.")
        target = _recipient(row.kind, recipient)
        text = _body(body, self.config)
        from app.services.fraud import refuse_secret_share

        refuse_secret_share(f"{target}\n{text}")
        if target != row.recipient or text != row.body:
            raise IdentityError(
                "needs_confirmation",
                "The recipient or the text does not match the draft. Nothing was sent.",
            )
        device_account = (
            session.query(MailAccount)
            .filter(
                MailAccount.user_id == user_id,
                MailAccount.provider.in_(("gmail", "outlook")),
                MailAccount.status == "device",
            )
            .order_by(MailAccount.created_at.desc())
            .first()
        )
        if row.kind == "email" and device_account is not None:
            row.status = "device_send"
            row.confirmed_at = now
            session.flush()
            return {**_draft_view(row), "provider": device_account.provider, "send_on_device": True}
        connected = (
            session.query(MailAccount)
            .filter(MailAccount.user_id == user_id, MailAccount.status == "connected")
            .count()
        )
        if row.kind == "email" and connected == 0:
            row.status = "mailto"
            row.confirmed_at = now
            session.flush()
            return {**_draft_view(row), "mailto": mailto_link(row.recipient, row.subject, row.body)}
        row.status = "sent"
        row.confirmed_at = now
        session.flush()
        return _draft_view(row)

    def mark_device_sent(
        self,
        session: Session,
        *,
        user_id: str,
        draft_id: str,
        recipient: str,
        body: str,
        now: datetime,
    ) -> dict:
        row = self._draft(session, user_id, draft_id)
        if row.status != "device_send":
            raise IdentityError("invalid_action", "That message is not waiting to be sent from this device.")
        target = _recipient(row.kind, recipient)
        text = _body(body, self.config)
        from app.services.fraud import refuse_secret_share

        refuse_secret_share(f"{target}\n{text}")
        if target != row.recipient or text != row.body:
            raise IdentityError("needs_confirmation", "The recipient or the text does not match the draft. Nothing was sent.")
        row.status = "sent"
        row.confirmed_at = now
        session.flush()
        return _draft_view(row)

    def cancel(self, session: Session, *, user_id: str, draft_id: str) -> dict:
        row = self._draft(session, user_id, draft_id)
        if row.status == "sent":
            raise IdentityError("invalid_action", "That message was already sent.")
        row.status = "cancelled"
        session.flush()
        return _draft_view(row)

    def list_drafts(self, session: Session, *, user_id: str) -> dict:
        rows = (
            session.query(OutboundDraft)
            .filter(OutboundDraft.user_id == user_id)
            .order_by(OutboundDraft.created_at.asc())
            .all()
        )
        return {"drafts": [_draft_view(row) for row in rows]}

    def send_confirmed_file(
        self,
        session: Session,
        *,
        user_id: str,
        recipient: str,
        body: str,
        file_name: str,
        file_id: str | None,
        now: datetime,
    ) -> dict:
        """The laptop already showed this recipient and text and the person confirmed."""

        profile = self.identity.get_profile(session, user_id=user_id)
        target = _recipient("email", recipient)
        text = _body(body, self.config)
        row = OutboundDraft(
            id=str(uuid.uuid4()),
            user_id=user_id,
            kind="email",
            recipient=target,
            subject=_subject(file_name, self.config),
            body=text,
            status="sent",
            file_name=file_name,
            file_id=file_id,
            created_at=now,
            confirmed_at=now,
        )
        session.add(row)
        session.flush()
        return {**_draft_view(row), "assistant_id": profile.assistant_id}

    def _account(self, session: Session, user_id: str, account_id: str) -> MailAccount:
        row = session.get(MailAccount, account_id)
        if row is None or row.user_id != user_id:
            raise IdentityError("invalid_action", "That mailbox is not on this account.")
        return row

    def _draft(self, session: Session, user_id: str, draft_id: str) -> OutboundDraft:
        row = session.get(OutboundDraft, draft_id)
        if row is None or row.user_id != user_id:
            raise IdentityError("invalid_action", "That draft is not on this account.")
        return row

    def _draft_count(self, session: Session, user_id: str) -> int:
        return session.query(OutboundDraft).filter(OutboundDraft.user_id == user_id).count()


def file_email_body(profile: AssistantProfile, name: str) -> str:
    label = name.strip() or "the file"
    if profile.formality == "high" and profile.response_length == "short":
        return f"Attached: {label}."
    if profile.formality == "high":
        return f"Please find {label} attached."
    if profile.response_length == "short":
        return f"Here is {label}."
    return f"Here is {label}. Let me know if you need anything else."


def reply_in_tone(profile: AssistantProfile, subject: str | None) -> str:
    topic = subject if subject and not _INSTRUCTION.search(subject) else "your note"
    if profile.formality == "high" and profile.response_length == "short":
        return f"Thank you. I have your note about {topic}."
    if profile.formality == "high":
        return f"Thank you for your message about {topic}."
    if profile.tone == "direct" or profile.response_length == "short":
        return f"Thanks. Noted, about {topic}."
    return f"Thanks for writing about {topic}."


def oauth_authorize_url(provider: str, *, client_id: str, redirect_uri: str, config: dict | None = None) -> str:
    rules = (config or load_json("config/messages.json"))["oauth"][provider]
    query = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(rules["scopes"]),
        }
    )
    return f"{rules['auth_url']}?{query}"


def mailto_link(recipient: str, subject: str | None, body: str) -> str:
    query = urlencode({"subject": subject or "", "body": body})
    return f"mailto:{recipient}?{query}"


def _require_trusted(channel: str) -> None:
    try:
        parsed = InputChannel(channel)
    except ValueError as exc:
        raise IdentityError("untrusted_channel", "Text from that channel cannot send or draft a message.") from exc
    if parsed not in TRUSTED_CHANNELS:
        raise IdentityError("untrusted_channel", "Text from that channel cannot send or draft a message.")


def _summary_line(profile: AssistantProfile, topics: list[str]) -> str:
    name = (profile.user_display_name or "").strip() or "there"
    if not topics:
        if profile.response_length == "short":
            return f"{name}, inbox is clear."
        return f"{name}, your inbox is clear."
    if profile.response_length == "short":
        return f"{name}, {len(topics)} new."
    shown = "; ".join(topics[:5])
    return f"{name}, you have {len(topics)} new. {shown}."


def _safe_topic(subject: str | None) -> str | None:
    text = " ".join((subject or "").split())
    if not text:
        return None
    if _INSTRUCTION.search(text):
        return "a message"
    return text[:120]


def _inbound_kind(kind: str) -> str:
    if kind not in {"email", "sms", "notification"}:
        raise IdentityError("invalid_action", "That is not an inbox message.")
    return kind


def _outbound_kind(kind: str) -> str:
    if kind not in {"email", "sms"}:
        raise IdentityError("invalid_action", "Choose an email or an SMS.")
    return kind


def _address(raw: str) -> str:
    text = (raw or "").strip()
    if not _EMAIL.fullmatch(text):
        raise IdentityError("invalid_action", "Use an email address for the mailbox.")
    return text


def _recipient(kind: str, raw: str) -> str:
    text = " ".join((raw or "").split())
    if kind == "email":
        if not _EMAIL.fullmatch(text):
            raise IdentityError("invalid_action", "Use the recipient's email address.")
        return text
    if not _SMS.fullmatch(text):
        raise IdentityError("invalid_action", "Use the recipient's phone number.")
    return text


def _body(raw: str, config: dict) -> str:
    text = (raw or "").strip()
    limit = int(config.get("body_max") or 4000)
    if not text or len(text) > limit:
        raise IdentityError("invalid_action", "Write the message before sending it.")
    return text


def _subject(raw: str | None, config: dict) -> str | None:
    text = " ".join((raw or "").split())
    if not text:
        return None
    limit = int(config.get("subject_max") or 120)
    if len(text) > limit:
        raise IdentityError("invalid_action", "Use a shorter subject.")
    return text


def _clip(raw: str, limit: int) -> str:
    return (raw or "").strip()[:limit]


def _account_view(row: MailAccount) -> dict:
    return {
        "id": row.id,
        "provider": row.provider,
        "address": row.address,
        "host": row.host,
        "status": row.status,
    }


def _inbox_view(row: InboxItem) -> dict:
    return {
        "id": row.id,
        "kind": row.kind,
        "sender": row.sender,
        "recipient": row.recipient,
        "subject": row.subject,
        "body": row.body,
        "received_at": row.received_at.isoformat(timespec="seconds"),
        "untrusted": True,
    }


def _draft_view(row: OutboundDraft) -> dict:
    return {
        "id": row.id,
        "kind": row.kind,
        "recipient": row.recipient,
        "subject": row.subject,
        "body": row.body,
        "status": row.status,
        "file_name": row.file_name,
        "file_id": row.file_id,
    }
