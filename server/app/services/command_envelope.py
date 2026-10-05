"""Signed command envelope. The bearer token is the HMAC key for this request."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from datetime import datetime

from app.domain import TRUSTED_CHANNELS, InputChannel
from app.errors import IdentityError

_OPEN_APP = re.compile(r"^open ([a-zA-Z0-9][a-zA-Z0-9 ._-]{0,40}) on my laptop\.?$", re.IGNORECASE)
_OPEN_URL = re.compile(r"^open (https?://\S+) on my laptop\.?$", re.IGNORECASE)
_FIND = re.compile(
    r"^find (?:the file )?([a-zA-Z0-9][a-zA-Z0-9 ._-]{0,80}) on my laptop\.?$",
    re.IGNORECASE,
)
_SEND = re.compile(r"^send ([a-zA-Z0-9][a-zA-Z0-9 ._-]{0,80}) to my phone\.?$", re.IGNORECASE)
_EMAIL_FILE = re.compile(
    r"^email ([a-zA-Z0-9][a-zA-Z0-9 ._-]{0,80}) to ([^@\s]+@[^@\s]+\.[^@\s]+) on my laptop\.?$",
    re.IGNORECASE,
)


def canonical_envelope(body: dict) -> str:
    args = body.get("args") if isinstance(body.get("args"), dict) else {}
    encoded = json.dumps(args, sort_keys=True, separators=(",", ":"))
    parts = [
        str(body.get("command_id") or ""),
        str(body.get("name") or ""),
        encoded,
        str(body.get("source_device_id") or ""),
        str(body.get("target_device_id") or ""),
        str(body.get("channel") or ""),
        str(body.get("nonce") or ""),
        str(body.get("issued_at") or ""),
        str(body.get("utterance") or ""),
    ]
    return "|".join(parts)


def sign_envelope(token: str, body: dict) -> str:
    digest = hmac.new(token.encode("utf-8"), canonical_envelope(body).encode("utf-8"), hashlib.sha256)
    return digest.hexdigest()


def verify_envelope(token: str, body: dict) -> None:
    supplied = str(body.get("signature") or "")
    if not supplied:
        raise IdentityError("not_authenticated", "The command envelope is not signed.")
    expected = sign_envelope(token, body)
    if not hmac.compare_digest(supplied, expected):
        raise IdentityError("not_authenticated", "The command signature does not match.")


def parse_direct_command(utterance: str) -> dict | None:
    text = (utterance or "").strip()
    app = _OPEN_APP.fullmatch(text)
    if app:
        return {"name": "open_app", "args": {"name": app.group(1).strip()}}
    url = _OPEN_URL.fullmatch(text)
    if url:
        return {"name": "open_url", "args": {"url": url.group(1).strip()}}
    found = _FIND.fullmatch(text)
    if found:
        return {"name": "find_file", "args": {"name": found.group(1).strip()}}
    sent = _SEND.fullmatch(text)
    if sent:
        return {"name": "send_file", "args": {"name": sent.group(1).strip()}}
    mailed = _EMAIL_FILE.fullmatch(text)
    if mailed:
        return {
            "name": "email_file",
            "args": {"name": mailed.group(1).strip(), "to": mailed.group(2).strip()},
        }
    return None


def require_trusted_channel(channel: str) -> InputChannel:
    try:
        parsed = InputChannel(channel)
    except ValueError as exc:
        raise IdentityError("untrusted_channel", "This channel cannot run a laptop command.") from exc
    if parsed not in TRUSTED_CHANNELS:
        raise IdentityError("untrusted_channel", "Text from that channel cannot run a laptop command.")
    return parsed


def issued_at_is_fresh(raw: str, now: datetime, *, window_seconds: int = 600) -> None:
    try:
        stamp = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise IdentityError("invalid_action", "The command time is not a timestamp.") from exc
    if stamp.tzinfo is not None:
        stamp = stamp.replace(tzinfo=None)
    delta = abs((now - stamp).total_seconds())
    if delta > window_seconds:
        raise IdentityError("invalid_action", "That command is too old to run.")
