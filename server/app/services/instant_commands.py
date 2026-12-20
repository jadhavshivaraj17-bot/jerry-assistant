"""Zero-model command grammar, intent routing, vocabulary, and local latency logs."""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

from app.services.fraud import financial_refusal, redact_for_log

_SAMPLES: list[dict] = []


def apply_vocabulary(text: str, words: dict[str, str] | None = None) -> str:
    """Replace misheard words with the local dictionary. Longer keys win."""

    updated = text or ""
    for wrong, right in sorted((words or {}).items(), key=lambda item: len(item[0]), reverse=True):
        if not wrong:
            continue
        updated = re.sub(rf"(?i)\b{re.escape(wrong)}\b", right, updated)
    return updated


def load_vocabulary(path: str | Path) -> dict[str, str]:
    file = Path(path)
    if not file.is_file():
        return {}
    data = json.loads(file.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {}
    return {str(key): str(value) for key, value in data.items()}


def scrub_for_cloud(text: str) -> str:
    """Remove secrets before a prompt leaves this machine."""

    return redact_for_log(text or "")


def route_intent(text: str) -> str:
    """Rules first: command, question, or task. No model call."""

    lower = (text or "").strip().lower()
    if not lower:
        return "command"
    if parse_instant(lower) is not None:
        return "command"
    if lower.endswith("?") or re.match(r"^(what|when|where|who|why|how|is|are|can|do|does)\b", lower):
        return "question"
    return "task"


def parse_instant(text: str, *, now: datetime | None = None, clap_enabled: bool = False) -> dict | None:
    """Return a local action for a common command. None means the model may answer."""

    started = time.perf_counter()
    clock = now or datetime.now()
    lower = re.sub(r"\s+", " ", (text or "").strip().lower())
    lower = re.sub(r"^(?:please |jerry,? )", "", lower)
    result = _match(lower, clock, clap_enabled=clap_enabled)
    if result is None:
        result = _fuzzy(lower, clock, clap_enabled=clap_enabled)
    elapsed_ms = (time.perf_counter() - started) * 1000
    if result is not None:
        result["elapsed_ms"] = round(elapsed_ms, 3)
        result["route"] = "instant"
        record_latency("instant", elapsed_ms)
    return result


def _match(lower: str, clock: datetime, *, clap_enabled: bool) -> dict | None:
    if financial_refusal(lower):
        return {"kind": "financial", "speech": financial_refusal(lower), "confirm": False}
    if clap_enabled and lower in {"clap clap", "double clap"}:
        return {"kind": "wake", "speech": "Yes?", "confirm": False}
    if re.fullmatch(r"(?:what(?:'s| is) the time|what time is it|time)", lower):
        return {"kind": "time", "speech": clock.strftime("It is %-I:%M %p.").replace(" 0", " "), "confirm": False}
    if re.fullmatch(r"(?:what(?:'s| is) the date|what day is it|date)", lower):
        return {"kind": "date", "speech": clock.strftime("Today is %A, %-d %B %Y."), "confirm": False}
    timer = re.fullmatch(r"(?:set a |start a )?(\d+)\s*(second|minute|hour)s? timer", lower)
    if timer:
        return {"kind": "timer", "speech": f"Timer set for {timer.group(1)} {timer.group(2)}s.", "amount": int(timer.group(1)), "unit": timer.group(2), "confirm": False}
    reminder = re.fullmatch(r"remind me to (.+)", lower)
    if reminder:
        return {"kind": "reminder", "speech": f"I will remind you to {reminder.group(1)}.", "text": reminder.group(1), "confirm": False}
    if lower in {"mute", "mute the volume", "volume mute"}:
        return {"kind": "mute", "speech": "Muted.", "confirm": False}
    volume = re.fullmatch(r"(?:set )?volume(?: to)? (\d{1,3})", lower)
    if volume:
        level = max(0, min(100, int(volume.group(1))))
        return {"kind": "volume", "speech": f"Volume {level}.", "level": level, "confirm": False}
    if lower in {"lock", "lock the screen", "lock the phone", "lock the laptop"}:
        return {"kind": "lock", "speech": "Locking.", "confirm": False}
    if lower in {"pause", "pause the music", "pause music"}:
        return {"kind": "media", "speech": "Paused.", "action": "pause", "confirm": False}
    if lower in {"play", "resume", "play music"}:
        return {"kind": "media", "speech": "Playing.", "action": "play", "confirm": False}
    if lower in {"next", "next track", "next song"}:
        return {"kind": "media", "speech": "Next.", "action": "next", "confirm": False}
    if lower in {"battery", "battery level", "how much battery"}:
        return {"kind": "battery", "speech": "Battery status is on this device.", "confirm": False}
    if lower in {"wi-fi", "wifi", "wi-fi status", "wifi status"}:
        return {"kind": "wifi", "speech": "Wi-Fi status is on this device.", "confirm": False}
    opened = re.fullmatch(r"open (youtube|linkedin|gmail|calendar)", lower)
    if opened:
        sites = {
            "youtube": "https://www.youtube.com",
            "linkedin": "https://www.linkedin.com",
            "gmail": "https://mail.google.com",
            "calendar": "https://calendar.google.com",
        }
        name = opened.group(1)
        return {"kind": "open", "speech": f"Opening {name}.", "url": sites[name], "confirm": False}
    site = re.fullmatch(r"open (https?://\S+|www\.\S+)", lower)
    if site:
        url = site.group(1)
        if not url.startswith("http"):
            url = "https://" + url
        return {"kind": "open", "speech": "Opening that page.", "url": url, "confirm": False}
    search = re.fullmatch(r"search(?: for)? (.+)", lower)
    if search:
        query = search.group(1).strip()
        return {"kind": "search", "speech": f"Searching for {query}.", "query": query, "url": "https://www.google.com/search?q=" + query.replace(" ", "+"), "confirm": False}
    app = re.fullmatch(r"open (?:the )?app (.+)", lower)
    if app:
        return {"kind": "open_app", "speech": f"Opening {app.group(1)}.", "app": app.group(1), "confirm": False}
    call = re.fullmatch(r"call (.+)", lower)
    if call:
        return {"kind": "call", "speech": f"I can call {call.group(1)} after you confirm.", "who": call.group(1), "confirm": True}
    if lower in {"stop posting", "jerry stop posting", "jerry, stop posting"}:
        return {"kind": "stop_posting", "speech": "Posting is stopped.", "confirm": False}
    if lower in {"morning brief", "morning briefing", "good morning brief"}:
        return {"kind": "brief", "speech": "Here is the morning brief.", "confirm": False}
    return None


_FUZZY = (
    "what time is it",
    "what is the date",
    "what day is it",
    "mute the volume",
    "lock the screen",
    "pause the music",
    "open youtube",
    "open linkedin",
    "battery level",
    "wifi status",
    "stop posting",
    "morning brief",
)


def _fuzzy(lower: str, clock: datetime, *, clap_enabled: bool) -> dict | None:
    """Near-miss phrasing. RapidFuzz is MIT. A weak score stays unmatched."""

    if len(lower) < 6 or len(lower) > 40:
        return None
    try:
        from rapidfuzz import fuzz, process
    except ImportError:
        return None
    hit = process.extractOne(lower, _FUZZY, scorer=fuzz.ratio)
    if hit is None or hit[1] < 86:
        return None
    matched = _match(hit[0], clock, clap_enabled=clap_enabled)
    if matched is None:
        return None
    matched["fuzzy"] = True
    matched["heard"] = lower
    return matched


def _latency_path() -> Path:
    root = Path(os.environ.get("JERRY_DATA_DIR") or ".jerry")
    root.mkdir(parents=True, exist_ok=True)
    return root / "latency.json"


def record_latency(route: str, elapsed_ms: float) -> None:
    _SAMPLES.append({"route": route, "ms": float(elapsed_ms)})
    if len(_SAMPLES) > 500:
        del _SAMPLES[: len(_SAMPLES) - 500]
    try:
        _latency_path().write_text(json.dumps(_SAMPLES[-500:]), encoding="utf-8")
    except OSError:
        return


def latency_summary() -> dict:
    grouped: dict[str, list[float]] = {}
    for sample in _SAMPLES:
        grouped.setdefault(sample["route"], []).append(sample["ms"])
    summary = {}
    for route, values in grouped.items():
        ordered = sorted(values)
        summary[route] = {
            "count": len(ordered),
            "p50": _percentile(ordered, 0.50),
            "p95": _percentile(ordered, 0.95),
        }
    return {"routes": summary, "targets_ms": {"instant": 500, "question": 3000}, "telemetry": False}


def _percentile(ordered: list[float], fraction: float) -> float:
    if not ordered:
        return 0.0
    index = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * fraction))))
    return round(ordered[index], 3)


def clear_latency() -> None:
    _SAMPLES.clear()
    try:
        path = _latency_path()
        if path.exists():
            path.unlink()
    except OSError:
        return


def load_latency() -> None:
    path = Path(os.environ.get("JERRY_DATA_DIR") or ".jerry") / "latency.json"
    if not path.is_file():
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    if isinstance(data, list):
        _SAMPLES.clear()
        _SAMPLES.extend(item for item in data if isinstance(item, dict))
