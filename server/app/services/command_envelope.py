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
_APP = r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,40}"
_CLOSE = re.compile(rf"^close ({_APP}) on my laptop\.?$", re.IGNORECASE)
_SWITCH = re.compile(rf"^switch to ({_APP}) on my laptop\.?$", re.IGNORECASE)
_VOLUME = re.compile(r"^set the volume to (\d{1,3}) on my laptop\.?$", re.IGNORECASE)
_MUTE = re.compile(r"^mute my laptop\.?$", re.IGNORECASE)
_UNMUTE = re.compile(r"^unmute my laptop\.?$", re.IGNORECASE)
_BRIGHT = re.compile(r"^set the brightness to (\d{1,3}) on my laptop\.?$", re.IGNORECASE)
_PLAY = re.compile(r"^play on my laptop\.?$", re.IGNORECASE)
_PAUSE = re.compile(r"^pause on my laptop\.?$", re.IGNORECASE)
_NEXT = re.compile(r"^next track on my laptop\.?$", re.IGNORECASE)
_LOCK = re.compile(r"^lock my laptop\.?$", re.IGNORECASE)
_SHOT = re.compile(r"^take a screenshot on my laptop\.?$", re.IGNORECASE)
_SETTINGS = re.compile(r"^open (wifi|bluetooth|display|sound|general) settings on my laptop\.?$", re.IGNORECASE)
_WIFI = re.compile(r"^(enable|disable) wi-fi on my laptop\.?$", re.IGNORECASE)
_BT = re.compile(r"^(enable|disable) bluetooth on my laptop\.?$", re.IGNORECASE)
_SHUTDOWN = re.compile(r"^shut down my laptop\.?$", re.IGNORECASE)
_RESTART = re.compile(r"^restart my laptop\.?$", re.IGNORECASE)
_FILE = r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,80}"
_CONTENT_SEARCH = re.compile(rf"^search inside files for ({_FILE}) on my laptop\.?$", re.IGNORECASE)
_TYPE_SEARCH = re.compile(r"^search for (pdf|docx|xlsx|txt|png|jpg) files on my laptop\.?$", re.IGNORECASE)
_NAME_SEARCH = re.compile(rf"^search for ({_FILE}) on my laptop\.?$", re.IGNORECASE)
_RECENT = re.compile(r"^show recent files on my laptop\.?$", re.IGNORECASE)
_OPEN_FILE = re.compile(rf"^open the file ({_FILE}) on my laptop\.?$", re.IGNORECASE)
_REVEAL = re.compile(rf"^reveal ({_FILE}) on my laptop\.?$", re.IGNORECASE)
_RUNNING = re.compile(r"^what(?:'s| is) running on my laptop\.?$", re.IGNORECASE)
_BATTERY = re.compile(r"^battery status on my laptop\.?$", re.IGNORECASE)
_COPY = re.compile(rf"^copy ({_FILE}) to my other laptop\.?$", re.IGNORECASE)
_MKDIR = re.compile(rf"^create a folder named ({_APP}) on my laptop\.?$", re.IGNORECASE)
_MOVE = re.compile(rf"^move ({_FILE}) to ({_APP}) on my laptop\.?$", re.IGNORECASE)
_RENAME = re.compile(rf"^rename ({_FILE}) to ({_FILE}) on my laptop\.?$", re.IGNORECASE)
_SHOW_SHOT = re.compile(r"^show me a screenshot of my laptop\.?$", re.IGNORECASE)

POWER_COMMANDS = frozenset({"shutdown", "restart"})
COMMAND_FIELDS = {
    "open_url": ["url"],
    "email_file": ["name", "to"],
    "set_volume": ["level"],
    "set_brightness": ["level"],
    "open_settings": ["page"],
    "set_wifi": ["state"],
    "set_bluetooth": ["state"],
    "search_files": ["query", "kind"],
    "move_file": ["name", "folder"],
    "rename_file": ["name", "to"],
}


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
    inside = _CONTENT_SEARCH.fullmatch(text)
    if inside:
        return {"name": "search_files", "args": {"kind": "content", "query": inside.group(1).strip()}}
    typed = _TYPE_SEARCH.fullmatch(text)
    if typed:
        return {"name": "search_files", "args": {"kind": "type", "query": typed.group(1).lower()}}
    named = _NAME_SEARCH.fullmatch(text)
    if named:
        return {"name": "search_files", "args": {"kind": "name", "query": named.group(1).strip()}}
    if _RECENT.fullmatch(text):
        return {"name": "search_files", "args": {"kind": "recent", "query": ""}}
    opened = _OPEN_FILE.fullmatch(text)
    if opened:
        return {"name": "open_file", "args": {"name": opened.group(1).strip()}}
    revealed = _REVEAL.fullmatch(text)
    if revealed:
        return {"name": "reveal_file", "args": {"name": revealed.group(1).strip()}}
    if _RUNNING.fullmatch(text):
        return {"name": "list_running", "args": {}}
    if _BATTERY.fullmatch(text):
        return {"name": "battery_status", "args": {}}
    copied = _COPY.fullmatch(text)
    if copied:
        return {"name": "copy_file", "args": {"name": copied.group(1).strip()}}
    folder = _MKDIR.fullmatch(text)
    if folder:
        return {"name": "create_folder", "args": {"name": folder.group(1).strip()}}
    moved = _MOVE.fullmatch(text)
    if moved:
        return {"name": "move_file", "args": {"name": moved.group(1).strip(), "folder": moved.group(2).strip()}}
    renamed = _RENAME.fullmatch(text)
    if renamed:
        return {"name": "rename_file", "args": {"name": renamed.group(1).strip(), "to": renamed.group(2).strip()}}
    if _SHOW_SHOT.fullmatch(text):
        return {"name": "show_screenshot", "args": {}}
    settings = _SETTINGS.fullmatch(text)
    if settings:
        return {"name": "open_settings", "args": {"page": settings.group(1).lower()}}
    wifi = _WIFI.fullmatch(text)
    if wifi:
        return {"name": "set_wifi", "args": {"state": "on" if wifi.group(1).lower() == "enable" else "off"}}
    bluetooth = _BT.fullmatch(text)
    if bluetooth:
        return {"name": "set_bluetooth", "args": {"state": "on" if bluetooth.group(1).lower() == "enable" else "off"}}
    closed = _CLOSE.fullmatch(text)
    if closed:
        return {"name": "close_app", "args": {"name": closed.group(1).strip()}}
    switched = _SWITCH.fullmatch(text)
    if switched:
        return {"name": "switch_app", "args": {"name": switched.group(1).strip()}}
    volume = _VOLUME.fullmatch(text)
    if volume and _percent_or_none(volume.group(1)) is not None:
        return {"name": "set_volume", "args": {"level": _percent_or_none(volume.group(1))}}
    if _MUTE.fullmatch(text):
        return {"name": "mute", "args": {}}
    if _UNMUTE.fullmatch(text):
        return {"name": "unmute", "args": {}}
    bright = _BRIGHT.fullmatch(text)
    if bright and _percent_or_none(bright.group(1)) is not None:
        return {"name": "set_brightness", "args": {"level": _percent_or_none(bright.group(1))}}
    if _PLAY.fullmatch(text):
        return {"name": "media_play", "args": {}}
    if _PAUSE.fullmatch(text):
        return {"name": "media_pause", "args": {}}
    if _NEXT.fullmatch(text):
        return {"name": "media_next", "args": {}}
    if _LOCK.fullmatch(text):
        return {"name": "lock_screen", "args": {}}
    if _SHOT.fullmatch(text):
        return {"name": "screenshot", "args": {}}
    if _SHUTDOWN.fullmatch(text):
        return {"name": "shutdown", "args": {}}
    if _RESTART.fullmatch(text):
        return {"name": "restart", "args": {}}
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


def render_command(name: str, args: dict | None) -> tuple[str, dict]:
    """The direct sentence and the canonical args. They match parse_direct_command."""

    raw = args or {}
    if name == "open_app":
        label = _label(raw.get("name"), "Name the app.")
        return f"Open {label} on my laptop.", {"name": label}
    if name == "open_url":
        url = str(raw.get("url") or "").strip()
        return f"Open {url} on my laptop.", {"url": url}
    if name == "find_file":
        label = _label(raw.get("name"), "Name the file.")
        return f"Find {label} on my laptop.", {"name": label}
    if name == "send_file":
        label = _label(raw.get("name"), "Name the file.")
        return f"Send {label} to my phone.", {"name": label}
    if name == "email_file":
        label = _label(raw.get("name"), "Name the file.")
        target = str(raw.get("to") or "").strip()
        return f"Email {label} to {target} on my laptop.", {"name": label, "to": target}
    if name == "close_app":
        label = _label(raw.get("name"), "Name the app.")
        return f"Close {label} on my laptop.", {"name": label}
    if name == "switch_app":
        label = _label(raw.get("name"), "Name the app.")
        return f"Switch to {label} on my laptop.", {"name": label}
    if name == "set_volume":
        level = _percent(raw.get("level"))
        return f"Set the volume to {level} on my laptop.", {"level": level}
    if name == "set_brightness":
        level = _percent(raw.get("level"))
        return f"Set the brightness to {level} on my laptop.", {"level": level}
    if name == "open_settings":
        page = str(raw.get("page") or "").strip().lower()
        if page not in {"wifi", "bluetooth", "display", "sound", "general"}:
            raise IdentityError("invalid_action", "Choose wifi, bluetooth, display, sound, or general settings.")
        return f"Open {page} settings on my laptop.", {"page": page}
    if name == "set_wifi":
        state = _switch(raw.get("state"))
        verb = "Enable" if state == "on" else "Disable"
        return f"{verb} Wi-Fi on my laptop.", {"state": state}
    if name == "set_bluetooth":
        state = _switch(raw.get("state"))
        verb = "Enable" if state == "on" else "Disable"
        return f"{verb} Bluetooth on my laptop.", {"state": state}
    if name == "search_files":
        kind = str(raw.get("kind") or "name").strip().lower()
        query = str(raw.get("query") or "").strip()
        if kind == "recent":
            return "Show recent files on my laptop.", {"kind": "recent", "query": ""}
        if kind == "content":
            label = _label(query, "Say what to look for inside the files.")
            return f"Search inside files for {label} on my laptop.", {"kind": "content", "query": label}
        if kind == "type":
            kind_name = query.lower().lstrip(".")
            if kind_name not in {"pdf", "docx", "xlsx", "txt", "png", "jpg"}:
                raise IdentityError("invalid_action", "Choose pdf, docx, xlsx, txt, png, or jpg.")
            return f"Search for {kind_name} files on my laptop.", {"kind": "type", "query": kind_name}
        if kind != "name":
            raise IdentityError("invalid_action", "Search by name, type, recent, or content.")
        label = _label(query, "Name the file.")
        return f"Search for {label} on my laptop.", {"kind": "name", "query": label}
    if name == "open_file":
        label = _label(raw.get("name"), "Name the file.")
        return f"Open the file {label} on my laptop.", {"name": label}
    if name == "reveal_file":
        label = _label(raw.get("name"), "Name the file.")
        return f"Reveal {label} on my laptop.", {"name": label}
    if name == "copy_file":
        label = _label(raw.get("name"), "Name the file.")
        return f"Copy {label} to my other laptop.", {"name": label}
    if name == "create_folder":
        label = _label(raw.get("name"), "Name the folder.")
        return f"Create a folder named {label} on my laptop.", {"name": label}
    if name == "move_file":
        label = _label(raw.get("name"), "Name the file.")
        folder = _label(raw.get("folder"), "Name the folder.")
        return f"Move {label} to {folder} on my laptop.", {"name": label, "folder": folder}
    if name == "rename_file":
        label = _label(raw.get("name"), "Name the file.")
        target = _label(raw.get("to"), "Name the new file.")
        return f"Rename {label} to {target} on my laptop.", {"name": label, "to": target}
    fixed = {
        "mute": "Mute my laptop.",
        "unmute": "Unmute my laptop.",
        "media_play": "Play on my laptop.",
        "media_pause": "Pause on my laptop.",
        "media_next": "Next track on my laptop.",
        "lock_screen": "Lock my laptop.",
        "screenshot": "Take a screenshot on my laptop.",
        "shutdown": "Shut down my laptop.",
        "restart": "Restart my laptop.",
        "list_running": "What's running on my laptop.",
        "battery_status": "Battery status on my laptop.",
        "show_screenshot": "Show me a screenshot of my laptop.",
    }
    if name in fixed:
        return fixed[name], {}
    raise IdentityError("invalid_action", "That laptop command is not one I can run.")


def _label(raw: object, message: str) -> str:
    text = str(raw or "").strip()
    if not text:
        raise IdentityError("invalid_action", message)
    return text


def _percent(raw: object) -> str:
    parsed = _percent_or_none(raw)
    if parsed is None:
        raise IdentityError("invalid_action", "Use a level from 0 to 100.")
    return parsed


def _percent_or_none(raw: object) -> str | None:
    text = str(raw or "").strip()
    if not text.isdigit():
        return None
    value = int(text)
    if value > 100:
        return None
    return str(value)


def _switch(raw: object) -> str:
    text = str(raw or "").strip().lower()
    if text in {"on", "enable", "enabled"}:
        return "on"
    if text in {"off", "disable", "disabled"}:
        return "off"
    raise IdentityError("invalid_action", "Choose on or off.")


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
