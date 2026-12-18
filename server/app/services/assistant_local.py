"""Local assistant tools. Keys stay in the environment and are never returned."""

from __future__ import annotations

import math
import os
import re
import sqlite3
import uuid
from datetime import datetime, timedelta

from app.services.fraud import FINANCIAL_REFUSAL, financial_refusal, secret_kind

PAID_TTS = {"elevenlabs", "eleven", "openai", "openai_tts", "gemini", "gemini_tts", "playht", "cartesia"}
MALE = {"kokoro": "am_adam", "piper": "en_US-ryan-medium", "system": "male"}
WEEKDAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6}
NOTES_INDICATOR = "Jerry is taking notes"
NOTES_CONSENT = "Jerry is taking notes for this presentation."


def voice_plan(env: dict | None = None) -> dict:
    source = env if env is not None else os.environ
    gemini = bool(str(source.get("GEMINI_API_KEY") or "").strip())
    groq = bool(str(source.get("GROQ_API_KEY") or "").strip())
    speech = str(source.get("JERRY_TTS_PROVIDER") or "kokoro").strip().lower()
    refused = speech if speech in PAID_TTS else None
    if refused or speech not in MALE:
        speech = "system" if refused else "kokoro"
    chain = []
    if gemini:
        chain.append("gemini_live")
    if groq:
        chain.append("groq_whisper")
    if str(source.get("JERRY_WHISPER_CPP") or "").strip():
        chain.append("whisper_cpp")
    if str(source.get("JERRY_FASTER_WHISPER") or "").strip():
        chain.append("faster_whisper")
    if str(source.get("JERRY_VOSK_MODEL") or "").strip():
        chain.append("vosk")
    chain.append("device")
    asked = str(source.get("JERRY_STT_PROVIDER") or "auto").strip().lower()
    chosen = chain[0] if asked in {"", "auto"} or asked not in chain else asked
    return {
        "stt": chosen,
        "tts": speech,
        "voice": MALE[speech],
        "stt_chain": chain,
        "tts_chain": ["kokoro", "piper", "system"],
        "paid": False,
        "refused_paid": refused,
        "keys": {"gemini": gemini, "groq": groq},
    }


def _embed(text: str) -> list[float]:
    vector = [0.0] * 32
    for token in re.findall(r"[a-z0-9]+", (text or "").lower()):
        bucket = 0
        for char in token:
            bucket = (bucket * 33 + ord(char)) % 32
        vector[bucket] += 1.0
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


def _score(query: str, text: str) -> float:
    words = [word for word in re.split(r"[^a-z0-9]+", query.lower()) if len(word) > 2]
    if not words or not any(word in text.lower() for word in words):
        return 0.0
    left, right = _embed(query), _embed(text)
    return sum(a * b for a, b in zip(left, right))


class RecallStore:
    shared = None

    def __init__(self, path: str = ":memory:") -> None:
        self.path = path
        self.learning = False
        self.paused = False
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute(
            "create table if not exists memories (id text primary key, kind text, text text, created text)"
        )
        self._db.commit()

    def remember(self, text: str, kind: str = "fact") -> dict:
        clean = (text or "").strip()
        if not clean:
            return {"ok": False, "reason": "empty"}
        if financial_refusal(clean) or secret_kind(clean):
            return {"ok": False, "reason": "financial", "speech": FINANCIAL_REFUSAL}
        if not self.learning or self.paused:
            return {"ok": False, "reason": "off"}
        row_id = uuid.uuid4().hex[:12]
        self._db.execute(
            "insert into memories (id, kind, text, created) values (?, ?, ?, ?)",
            (row_id, kind, clean, datetime.now().isoformat(timespec="seconds")),
        )
        self._db.commit()
        return {"ok": True, "id": row_id}

    def rows(self) -> list[dict]:
        found = self._db.execute("select id, kind, text from memories order by created").fetchall()
        return [{"id": row[0], "kind": row[1], "text": row[2]} for row in found]

    def edit(self, row_id: str, text: str) -> dict:
        clean = (text or "").strip()
        if financial_refusal(clean) or secret_kind(clean):
            return {"ok": False, "reason": "financial"}
        self._db.execute("update memories set text = ? where id = ?", (clean, row_id))
        self._db.commit()
        return {"ok": True}

    def delete(self, row_id: str) -> dict:
        self._db.execute("delete from memories where id = ?", (row_id,))
        self._db.commit()
        return {"ok": True}

    def set_paused(self, paused: bool) -> dict:
        self.paused = paused
        return self.view("")

    def wipe(self) -> dict:
        self._db.execute("delete from memories")
        self._db.commit()
        self.learning = False
        self.paused = False
        return self.view("")

    def search(self, query: str, limit: int = 5) -> list[dict]:
        ranked = []
        for row in self.rows():
            score = _score(query, row["text"])
            if score > 0:
                ranked.append({**row, "score": round(score, 4)})
        ranked.sort(key=lambda row: row["score"], reverse=True)
        return ranked[:limit]

    def context_block(self, query: str) -> str:
        if self.paused:
            return ""
        hits = self.search(query)
        return "\n".join(f"{row['kind']}: {row['text']}" for row in hits)

    def view(self, query: str) -> dict:
        return {
            "learning": self.learning,
            "paused": self.paused,
            "entries": self.rows(),
            "matches": self.search(query) if query else [],
            "context": self.context_block(query),
        }


def plan_display(text: str) -> dict | None:
    lower = text.lower()
    if "second screen only" in lower or "tv only" in lower:
        command, mode = "DisplaySwitch.exe /external", "external"
    elif "duplicate" in lower or "mirror" in lower or "clone" in lower:
        command, mode = "DisplaySwitch.exe /clone", "clone"
    elif "disconnect" in lower or "laptop only" in lower:
        command, mode = "DisplaySwitch.exe /internal", "internal"
    elif "miracast" in lower or "wireless" in lower or "cast" in lower:
        return {
            "mode": "cast",
            "command": "ms-settings-connectabledevices:devicediscovery",
            "wireless": True,
            "needs_confirmation": True,
            "speech": "I will open the cast panel. I will not select the TV until you confirm.",
        }
    elif "extend" in lower or "connect" in lower:
        command, mode = "DisplaySwitch.exe /extend", "extend"
    else:
        return None
    return {
        "mode": mode,
        "command": command,
        "wireless": False,
        "needs_confirmation": True,
        "speech": "Nothing changes until you confirm.",
    }


def _blocked(path: str, excluded: list[str]) -> bool:
    if financial_refusal(path):
        return True
    parts = re.split(r"[\\/]", path.lower())
    names = {name.lower() for name in excluded}
    return any(part in names for part in parts)


def _edit(left: str, right: str) -> int:
    previous = list(range(len(right) + 1))
    for i, char in enumerate(left):
        current = [i + 1]
        for j, other in enumerate(right):
            cost = 0 if char == other else 1
            current.append(min(current[-1] + 1, previous[j + 1] + 1, previous[j] + cost))
        previous = current
    return previous[-1]


def _near(token: str, hay: str) -> bool:
    limit = 2 if len(token) >= 6 else 1
    if len(hay) < len(token):
        return _edit(token, hay) <= limit
    return any(_edit(token, hay[i : i + len(token)]) <= limit for i in range(len(hay) - len(token) + 1))


def search_files(query: str, paths: list[str], excluded: list[str] | None = None) -> list[dict]:
    blocked = excluded or []
    compact_query = re.sub(r"[^a-z0-9]", "", query.lower())
    hits = []
    for path in paths:
        if _blocked(path, blocked):
            continue
        name = re.split(r"[\\/]", path)[-1]
        stem = re.sub(r"\.[a-z0-9]+$", "", name.lower())
        compact = re.sub(r"[^a-z0-9]", "", stem)
        score = 100 if compact_query and compact_query in compact else 0
        if score == 0:
            for token in re.split(r"[^a-z0-9]+", query.lower()):
                if len(token) < 2:
                    continue
                if token in compact:
                    score += 40
                elif _near(token, compact):
                    score += 28
        if score > 0:
            hits.append({"path": path, "name": name, "score": score})
    hits.sort(key=lambda row: row["score"], reverse=True)
    return hits[:5]


def plan_open(path: str, excluded: list[str] | None = None) -> dict:
    if _blocked(path, excluded or []):
        return {"refused": True, "needs_confirmation": False, "command": "", "speech": FINANCIAL_REFUSAL, "kind": "refused"}
    name = re.split(r"[\\/]", path)[-1].lower()
    if name.endswith((".xlsx", ".xls")):
        kind, command = "sheet", f'cmd /c start "" /MAX excel "{path}"'
    elif name.endswith(".pdf"):
        kind, command = "pdf", f'cmd /c start "" /MAX "{path}"'
    elif name.endswith((".pptx", ".ppt")):
        kind, command = "slideshow", f'powerpnt /s "{path}"'
    else:
        kind, command = "file", f'cmd /c start "" "{path}"'
    return {
        "refused": False,
        "needs_confirmation": True,
        "command": command,
        "kind": kind,
        "speech": "Nothing opens until you confirm.",
    }


def parse_notes(text: str, now: datetime | None = None) -> dict | None:
    lower = text.lower()
    if not any(word in lower for word in ("note", "attend", "presentation")):
        return None
    clock = now or datetime.now()
    when = None
    for name, index in WEEKDAYS.items():
        if name not in lower:
            continue
        delta = (index - clock.weekday()) % 7
        found = re.search(r"(\d{1,2}):(\d{2})", lower)
        hour = int(found.group(1)) if found else 10
        minute = int(found.group(2)) if found else 0
        when = datetime(clock.year, clock.month, clock.day, hour, minute) + timedelta(days=delta)
        if when <= clock:
            when += timedelta(days=7)
        break
    link = re.search(r"https?://\S+", text)
    return {
        "when": when.isoformat(timespec="minutes") if when else None,
        "attend": "attend" in lower,
        "link": link.group(0) if link else "",
        "capture": "meeting" if link else "wasapi_loopback",
        "indicator": NOTES_INDICATOR,
        "consent": NOTES_CONSENT,
    }


def compile_notes(lines: list[str], *, consent: bool, project: str = "presentation") -> dict | None:
    if not consent:
        return None
    kept = []
    for line in lines:
        for piece in re.split(r"[\n.]+", line):
            text = piece.strip()
            if text and not financial_refusal(text) and not secret_kind(text):
                kept.append(text)
    decisions = [line for line in kept if re.search(r"decid|decision", line, re.I)]
    actions = [line for line in kept if re.search(r"\baction\b|\bwe will\b", line, re.I)]
    return {"project": project, "summary": " ".join(kept), "decisions": decisions, "actions": actions, "indicator": NOTES_INDICATOR}


def chunk_wav(data: bytes, pieces: int = 2) -> list[bytes]:
    if len(data) < 48 or data[:4] != b"RIFF":
        return [data]
    header, payload = data[:44], data[44:]
    count = max(1, pieces)
    size = max(1, math.ceil(len(payload) / count))
    return [header + payload[start : start + size] for start in range(0, len(payload), size)]


def notes_from_audio(data: bytes, transcribe, *, consent: bool, project: str = "presentation") -> dict | None:
    lines = []
    for chunk in chunk_wav(data):
        text = str(transcribe(chunk) or "").strip()
        if text:
            lines.append(text)
    return compile_notes(lines, consent=consent, project=project)


def suggest_inbox(messages: list[dict], method: str = "graph") -> dict:
    drafts = []
    summary = []
    for note in messages:
        blob = f"{note.get('subject', '')} {note.get('body', '')}"
        if financial_refusal(blob) or secret_kind(blob):
            summary.append("One message was skipped because it looks financial.")
            continue
        summary.append(str(note.get("subject") or "A message"))
        if re.search(r"\?", blob):
            drafts.append(f"Draft about {note.get('subject', 'that')}: Thanks, I will get back to you.")
    return {
        "speech": " ".join(summary) or "The inbox is empty.",
        "drafts": drafts[:3],
        "sends": False,
        "needs_confirmation": bool(drafts),
        "connect_url": "https://login.microsoft.com/device" if method != "imap" else "imap://localhost",
    }


def plan_trip(text: str, now: datetime | None = None) -> dict:
    if financial_refusal(text) or secret_kind(text):
        return {"refused": True, "speech": FINANCIAL_REFUSAL, "stops_at_payment": True, "enters_card": False, "reminders": []}
    found = re.search(r"\bto ([a-z][a-z .]{1,40})", text, re.I)
    place = found.group(1).strip() if found else "the destination"
    clock = now or datetime.now()
    reminders = []
    for day in range(7):
        date = datetime(clock.year, clock.month, clock.day) + timedelta(days=day)
        for hour in (9, 18):
            slot = date.replace(hour=hour)
            if slot > clock:
                reminders.append(slot.isoformat(timespec="minutes"))
    booking = "book" in text.lower()
    return {
        "refused": False,
        "speech": "I stop at payment. You take the card from there." if booking else "I can plan the trip. I never enter a card.",
        "flight_url": "https://www.google.com/travel/flights?q=" + place.replace(" ", "+"),
        "hotel_url": "https://www.google.com/travel/hotels?q=" + place.replace(" ", "+"),
        "reminders": reminders,
        "stops_at_payment": True,
        "enters_card": False,
        "needs_confirmation": booking,
    }


def plan_agent(text: str, files: list[str] | None = None) -> dict:
    if financial_refusal(text) or secret_kind(text):
        return {"refused": True, "stopped": False, "speech": FINANCIAL_REFUSAL, "steps": [], "pending": []}
    if text.strip().lower() in {"stop", "jerry stop", "stop jerry"}:
        return {"refused": False, "stopped": True, "speech": "Stopped.", "steps": [], "pending": []}
    steps = []
    for part in re.split(r"\s+and\s+", text, flags=re.I):
        display = plan_display(part)
        if display:
            steps.append({"tool": "display", "narration": display["speech"], "needs_confirmation": True, "args": display})
            continue
        if re.search(r"\b(find|pull|open)\b", part, re.I) and files is not None:
            hits = search_files(part, files)
            if not hits:
                steps.append({"tool": "files", "narration": "No matching file.", "needs_confirmation": False, "args": {}})
            else:
                opened = plan_open(hits[0]["path"])
                steps.append(
                    {
                        "tool": "files",
                        "narration": opened["speech"],
                        "needs_confirmation": "open" in part.lower() or "pull" in part.lower(),
                        "args": opened,
                    }
                )
            continue
        if "email" in part.lower() or "inbox" in part.lower():
            steps.append({"tool": "email", "narration": "I will keep a draft. I will not send it.", "needs_confirmation": True, "args": {"sends": False}})
        elif parse_notes(part):
            steps.append({"tool": "notes", "narration": NOTES_CONSENT, "needs_confirmation": "attend" in part.lower(), "args": parse_notes(part)})
        elif any(word in part.lower() for word in ("book", "flight", "hotel", "trip")):
            trip = plan_trip(part)
            steps.append({"tool": "travel", "narration": trip["speech"], "needs_confirmation": trip["needs_confirmation"], "args": trip})
    pending = [step for step in steps if step["needs_confirmation"]]
    ready = [step for step in steps if not step["needs_confirmation"]]
    return {
        "refused": False,
        "stopped": False,
        "speech": "I can do the safe steps. The rest waits until you confirm." if pending else "Ready.",
        "steps": ready,
        "pending": pending,
    }
