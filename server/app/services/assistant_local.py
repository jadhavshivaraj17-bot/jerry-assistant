"""Local assistant tools. Keys stay in the environment and are never returned."""

from __future__ import annotations

import io
import math
import os
import re
import sqlite3
import uuid
import wave
from datetime import datetime, timedelta

from app.services.fraud import FINANCIAL_REFUSAL, financial_refusal, secret_kind

PAID_TTS = {"elevenlabs", "eleven", "openai", "openai_tts", "gemini", "gemini_tts", "playht", "cartesia"}
MALE = {
    "kokoro": "am_michael",
    "edge": "en-GB-RyanNeural",
    "chatterbox": "default",
    "piper": "en_US-ryan-medium",
    "system": "male",
}
TTS_ORDER = ("kokoro", "system")
# Ids checked against Kokoro VOICES.md / voices/*.pt and edge-tts --list-voices.
VOICES = (
    {"engine": "kokoro", "id": "am_michael", "label": "Jerry", "online": False, "license": "Apache-2.0"},
    {"engine": "kokoro", "id": "am_adam", "label": "Adam", "online": False, "license": "Apache-2.0"},
    {"engine": "kokoro", "id": "bm_george", "label": "George", "online": False, "license": "Apache-2.0"},
    {"engine": "kokoro", "id": "bm_lewis", "label": "Lewis", "online": False, "license": "Apache-2.0"},
    {"engine": "edge", "id": "en-GB-RyanNeural", "label": "Ryan", "online": True, "license": "unofficial-edge"},
    {"engine": "edge", "id": "en-US-GuyNeural", "label": "Guy", "online": True, "license": "unofficial-edge"},
    {"engine": "edge", "id": "en-US-AndrewNeural", "label": "Andrew", "online": True, "license": "unofficial-edge"},
    {"engine": "edge", "id": "en-IN-PrabhatNeural", "label": "Prabhat", "online": True, "license": "unofficial-edge"},
    {"engine": "edge", "id": "en-AU-WilliamNeural", "label": "William", "online": True, "license": "unofficial-edge"},
    {"engine": "chatterbox", "id": "default", "label": "Expressive", "online": False, "license": "MIT"},
    {"engine": "piper", "id": "en_US-ryan-medium", "label": "Piper Ryan", "online": False, "license": "MIT-code-CC-BY-NC-SA-voice"},
    {"engine": "system", "id": "male", "label": "Device male", "online": False, "license": "platform"},
)
WEEKDAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6}
NOTES_INDICATOR = "Jerry is taking notes"
NOTES_CONSENT = "Jerry is taking notes for this presentation."


def voice_plan(env: dict | None = None) -> dict:
    source = env if env is not None else os.environ
    gemini = bool(str(source.get("GEMINI_API_KEY") or "").strip())
    groq = bool(str(source.get("GROQ_API_KEY") or "").strip())
    speech = str(source.get("JERRY_TTS_PROVIDER") or "kokoro").strip().lower()
    edge = str(source.get("JERRY_EDGE_TTS") or "").strip().lower() in {"1", "true", "on"}
    chatter = str(source.get("JERRY_CHATTERBOX") or "").strip().lower() in {"1", "true", "on"}
    piper = bool(str(source.get("JERRY_PIPER_BIN") or "").strip())
    refused = speech if speech in PAID_TTS else None
    order = ["kokoro"]
    if edge:
        order.append("edge")
    if chatter:
        order.append("chatterbox")
    if piper:
        order.append("piper")
    order.append("system")
    if refused or speech not in order:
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
        "tts_chain": order,
        "edge_enabled": edge,
        "piper_linked": False,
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

    def remember(self, text: str, kind: str = "fact", *, force: bool = False) -> dict:
        clean = (text or "").strip()
        if not clean:
            return {"ok": False, "saved": False, "reason": "empty"}
        if financial_refusal(clean) or secret_kind(clean):
            return {"ok": False, "saved": False, "reason": "financial", "speech": FINANCIAL_REFUSAL}
        if not force and (not self.learning or self.paused):
            return {"ok": False, "saved": False, "reason": "off"}
        row_id = uuid.uuid4().hex[:12]
        self._db.execute(
            "insert into memories (id, kind, text, created) values (?, ?, ?, ?)",
            (row_id, kind, clean, datetime.now().isoformat(timespec="seconds")),
        )
        self._db.commit()
        return {"ok": True, "saved": True, "id": row_id}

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
            "command": "Win+K ms-settings-connectabledevices:devicediscovery",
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


_FINANCIAL_PARTS = {"payroll", "payslip", "payslips", "salary", "wages", "banking", "bank", "statement", "statements", "payment"}


def _blocked(path: str, excluded: list[str]) -> bool:
    if financial_refusal(path):
        return True
    blob = path.lower().replace("_", " ").replace("-", " ")
    names = {name.lower() for name in excluded} | _FINANCIAL_PARTS
    return any(name in blob for name in names)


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
    if len(hits) > 1 and hits[1]["score"] == hits[0]["score"]:
        return [row for row in hits if row["score"] == hits[0]["score"]][:3]
    return hits[:5]


def plan_open(path: str, excluded: list[str] | None = None) -> dict:
    if _blocked(path, excluded or []):
        return {"refused": True, "needs_confirmation": False, "command": "", "speech": FINANCIAL_REFUSAL, "kind": "refused"}
    name = re.split(r"[\\/]", path)[-1].lower()
    keys = ""
    if name.endswith((".xlsx", ".xls")):
        kind, command, keys = "sheet", f'cmd /c start "" /MAX excel "{path}"', "ctrl+shift+f1"
    elif name.endswith(".pdf"):
        kind, command, keys = "pdf", f'cmd /c start "" /MAX "{path}"', "f11"
    elif name.endswith((".pptx", ".ppt")):
        kind, command = "slideshow", f'powerpnt.exe /s "{path}"'
    else:
        kind, command = "file", f'cmd /c start "" "{path}"'
    return {
        "refused": False,
        "needs_confirmation": True,
        "command": command,
        "keys": keys,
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
    try:
        with wave.open(io.BytesIO(data), "rb") as source:
            params = source.getparams()
            frames = source.readframes(source.getnframes())
            count = source.getnframes()
    except wave.Error:
        return [data]
    width = params.sampwidth * params.nchannels
    parts = max(1, pieces)
    if width <= 0 or count < 1:
        return [data]
    per = max(1, count // parts)
    chunks = []
    for start in range(0, count, per):
        piece = frames[start * width : (start + per) * width]
        if not piece:
            continue
        buf = io.BytesIO()
        with wave.open(buf, "wb") as target:
            target.setparams(params)
            target.writeframes(piece)
        chunks.append(buf.getvalue())
    return chunks or [data]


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


def trip_place(text: str) -> str:
    raw = text or ""
    found = re.search(r"\b(?:to|in)\s+([A-Za-z][A-Za-z .'-]{0,60})", raw)
    source = found.group(1) if found else raw
    place = re.split(
        r"\b(?:and|book|books|flight|flights|hotel|hotels|on|next|this|tomorrow|today|tonight|week|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
        source,
        maxsplit=1,
        flags=re.I,
    )[0]
    place = place.strip(" .")
    return place or "the destination"


def plan_trip(text: str, now: datetime | None = None) -> dict:
    if financial_refusal(text) or secret_kind(text):
        return {"refused": True, "speech": FINANCIAL_REFUSAL, "stops_at_payment": True, "enters_card": False, "reminders": []}
    place = trip_place(text)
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


class VoicePrefs:
    shared = None

    def __init__(self) -> None:
        self.engine = "kokoro"
        self.voice = "am_michael"
        self.label = "Jerry"

    def choose(self, engine: str, voice: str) -> dict:
        saved = resolve_tts(engine, voice)
        self.engine = saved["engine"]
        self.voice = saved["voice"]
        self.label = saved["label"]
        return self.view()

    def view(self) -> dict:
        return {"engine": self.engine, "voice": self.voice, "label": self.label, "paid": False}


def _known(engine: str, voice: str) -> dict | None:
    for row in VOICES:
        if row["engine"] == engine and row["id"] == voice:
            return row
    return None


def resolve_tts(engine: str, voice: str, ready: set[str] | None = None) -> dict:
    available = ready if ready is not None else {"kokoro", "system"}
    asked = (engine or "").strip().lower()
    if asked in PAID_TTS:
        row = _known("system", "male")
        return {"engine": "system", "voice": "male", "label": row["label"], "paid": False, "refused_paid": asked}
    order = [asked] + [item for item in TTS_ORDER if item != asked]
    for candidate in order:
        if candidate not in available:
            continue
        if candidate == asked:
            row = _known(candidate, voice)
            if row is not None:
                return {"engine": row["engine"], "voice": row["id"], "label": row["label"], "paid": False, "refused_paid": None}
        row = next(item for item in VOICES if item["engine"] == candidate)
        return {"engine": row["engine"], "voice": row["id"], "label": row["label"], "paid": False, "refused_paid": None}
    return {"engine": "system", "voice": "male", "label": "Device male", "paid": False, "refused_paid": None}


def split_sentences(text: str) -> list[str]:
    parts = [part.strip() for part in re.split(r"(?<=[.!?])\s+", text or "") if part.strip()]
    return parts or ["Hi sir, how are you? What can I do for you?"]


def preview_voice(engine: str, voice: str, text: str, ready: set[str] | None = None, speaker=None) -> dict:
    saved = resolve_tts(engine, voice, ready)
    row = _known(saved["engine"], saved["voice"])
    note = "Unofficial online voice." if row and row["online"] else "On-device voice."
    if saved["engine"] == "piper":
        note = "Piper is GPL-3.0 and is not linked. It runs only as a separate program."
    spoken = text.strip() or "Hi sir, how are you? What can I do for you?"
    audio = None
    if saved["engine"] == "kokoro":
        try:
            from app.services.speech_runtime import synthesize_kokoro

            wav = (speaker or synthesize_kokoro)(spoken, voice=saved["voice"])
            import base64

            audio = base64.b64encode(wav).decode()
            note = "Spoken with Kokoro."
        except Exception as exc:
            note = f"Kokoro did not speak yet: {exc.__class__.__name__}"
    return {**saved, "sentences": split_sentences(spoken), "note": note, "audio": audio, "mime": "audio/wav"}


def clone_voice(*, consent: bool, source: str) -> dict:
    kind = (source or "").strip().lower()
    if not consent:
        return {"allowed": False, "speech": "Cloning stays off until you confirm this is your voice or one you may use."}
    if kind not in {"own", "consented"}:
        return {"allowed": False, "speech": "Jerry will not clone a celebrity or someone else's voice."}
    return {"allowed": True, "speech": "A short sample can tune Chatterbox on this laptop."}


class VoiceQuota:
    def __init__(self) -> None:
        self.gemini_live = 20
        self.gemini_duplex = 5
        self.groq_seconds = 7200
        self.active = "kokoro"

    def take_gemini(self, duplex: bool = False) -> bool:
        if duplex:
            if self.gemini_duplex <= 0:
                return False
            self.gemini_duplex -= 1
            self.gemini_live = max(0, self.gemini_live - 1)
            return True
        if self.gemini_live <= 0:
            return False
        self.gemini_live -= 1
        return True

    def label(self) -> str:
        return (
            f"Gemini Live {self.gemini_live} left, duplex {self.gemini_duplex} left, "
            f"Groq audio {self.groq_seconds // 60} min left. Speaking with {self.active}."
        )


def route_speech(*, private: bool, quota: VoiceQuota, local_whisper: bool = True, groq: bool = False, duplex: bool = False, live_ready: bool = False) -> dict:
    if live_ready and not private and quota.take_gemini(duplex):
        stt = "gemini_live_duplex" if duplex else "gemini_live"
    elif local_whisper:
        stt = "faster_whisper"
    elif groq and quota.groq_seconds > 0:
        stt = "groq_whisper"
    else:
        stt = "device"
    text_model = "openrouter_free_nolog" if private else "gemini_flash"
    quota.active = "kokoro"
    notice = ("Private mode is on. " if private else "A cloud model may see this turn. ") + quota.label()
    return {"stt": stt, "text_model": text_model, "tts": "kokoro", "voice": "am_michael", "notice": notice, "paid": False}


def private_notice(kind: str, enabled: bool = True) -> str:
    if enabled and kind in {"email", "notes"}:
        return f"Private mode is on. This {kind} stays on the laptop or a no-log free model. Gemini does not see it."
    return f"Private mode is off for this {kind}. Gemini free tier may be reviewed by people."


_PAYMENT = re.compile(r"\b(transfer|pay|payment|send money|wire)\b|\b\d+\s*aed\b", re.I)


def plan_agent(text: str, files: list[str] | None = None) -> dict:
    if financial_refusal(text) or secret_kind(text) or _PAYMENT.search(text or ""):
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
