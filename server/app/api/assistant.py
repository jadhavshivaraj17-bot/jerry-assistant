"""Local assistant routes. No key value is accepted or returned."""

from __future__ import annotations

import json
import os

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ConfigDict, Field

from app.services.assistant_local import (
    VoicePrefs,
    VOICES,
    clone_voice,
    plan_agent,
    plan_display,
    plan_open,
    plan_trip,
    preview_voice,
    RecallStore,
    search_files,
    suggest_inbox,
    voice_plan,
)

router = APIRouter(prefix="/api/assistant")


class MemoryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    kind: str = "fact"


class MemoryEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str


class PauseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    paused: bool


class LearnIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    learning: bool


class SearchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    paths: list[str] = Field(default_factory=list)
    excluded: list[str] = Field(default_factory=list)


class OpenIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    excluded: list[str] = Field(default_factory=list)


class PreviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    engine: str = "kokoro"
    voice: str = "am_michael"
    text: str = ""


class ChoiceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    engine: str
    voice: str


class AudioIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wav_base64: str = ""
    private: bool = True


class CloneIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consent: bool = False
    source: str = ""


class TextIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    files: list[str] = Field(default_factory=list)


class MailIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    messages: list[dict] = Field(default_factory=list)
    method: str = "graph"


def store() -> RecallStore:
    if RecallStore.shared is None:
        path = os.environ.get("JERRY_RECALL_PATH") or ":memory:"
        if os.environ.get("PYTEST_CURRENT_TEST") and not os.environ.get("JERRY_RECALL_PATH"):
            path = ":memory:"
        RecallStore.shared = RecallStore(path)
    return RecallStore.shared


def _prefs() -> VoicePrefs:
    if VoicePrefs.shared is None:
        VoicePrefs.shared = VoicePrefs()
    return VoicePrefs.shared


@router.get("/voice")
def voice() -> dict:
    plan = voice_plan()
    plan["live_ready"] = bool((plan.get("keys") or {}).get("gemini"))
    plan["choice"] = _prefs().view()
    return plan


@router.get("/voices")
def voices() -> dict:
    return {"voices": list(VOICES), "order": ["kokoro", "edge", "chatterbox", "piper", "system"], "paid": False}


@router.post("/voice/preview")
def preview(body: PreviewIn) -> dict:
    return preview_voice(body.engine, body.voice, body.text)


@router.post("/voice/listen")
def listen(body: AudioIn) -> dict:
    import base64

    from app.services.speech_runtime import transcribe_faster_whisper

    raw = base64.b64decode(body.wav_base64) if body.wav_base64 else b""
    try:
        text = transcribe_faster_whisper(raw)
        return {"provider": "faster_whisper", "text": text}
    except Exception as exc:
        return {"provider": "device", "text": "", "reason": exc.__class__.__name__}


@router.post("/voice/cascade")
def cascade(body: AudioIn) -> dict:
    import base64

    from app.services.assistant_local import VoiceQuota, route_speech
    from app.services.speech_runtime import transcribe_faster_whisper

    route = route_speech(private=body.private, quota=VoiceQuota(), live_ready=False)
    route["wired"] = True
    route["live_ready"] = bool((os.environ.get("GEMINI_API_KEY") or "").strip())
    route["text"] = ""
    if not body.wav_base64:
        return route
    try:
        raw = base64.b64decode(body.wav_base64)
        route["text"] = transcribe_faster_whisper(raw)
        route["stt"] = "faster_whisper"
    except Exception as exc:
        route["stt"] = "device"
        route["reason"] = exc.__class__.__name__
    return route


@router.post("/notes/capture")
def notes_capture() -> dict:
    from app.services.speech_runtime import capture_wasapi

    heard = capture_wasapi(seconds=1.0, mic=True)
    heard.pop("pcm", None)
    return heard


@router.post("/notes/start")
def notes_start() -> dict:
    from app.services.speech_runtime import active_notes

    return active_notes().start()


@router.post("/notes/stop")
def notes_stop() -> dict:
    from app.services.speech_runtime import active_notes

    return active_notes().stop()


@router.websocket("/voice/live")
async def voice_live(socket: WebSocket) -> None:
    await socket.accept()
    from app.services import speech_runtime as speech

    session = speech.live_session_factory() if speech.live_session_factory else speech.open_gemini_live()
    try:
        while True:
            raw = await socket.receive_text()
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if not isinstance(message, dict):
                continue
            await socket.send_json(speech.live_reply(message, session=session))
    except WebSocketDisconnect:
        return


@router.post("/voice/choice")
def choose(body: ChoiceIn) -> dict:
    return _prefs().choose(body.engine, body.voice)


@router.post("/voice/clone")
def clone(body: CloneIn) -> dict:
    return clone_voice(consent=body.consent, source=body.source)


@router.get("/memory")
def view_memory(q: str = "") -> dict:
    return store().view(q)


@router.post("/memory/learning")
def learning(body: LearnIn) -> dict:
    book = store()
    book.learning = body.learning
    return book.view("")


@router.post("/memory")
def add_memory(body: MemoryIn) -> dict:
    return store().remember(body.text, body.kind)


@router.patch("/memory/{row_id}")
def edit_memory(row_id: str, body: MemoryEdit) -> dict:
    return store().edit(row_id, body.text)


@router.delete("/memory/{row_id}")
def delete_memory(row_id: str) -> dict:
    return store().delete(row_id)


@router.post("/memory/pause")
def pause_memory(body: PauseIn) -> dict:
    return store().set_paused(body.paused)


@router.delete("/memory")
def wipe_memory() -> dict:
    return store().wipe()


@router.post("/display")
def display(body: TextIn) -> dict:
    planned = plan_display(body.text)
    return planned or {"mode": "", "needs_confirmation": False}


@router.post("/files/search")
def files(body: SearchIn) -> dict:
    return {"hits": search_files(body.query, body.paths, body.excluded)}


@router.post("/files/open")
def open_file(body: OpenIn) -> dict:
    return plan_open(body.path, body.excluded)


@router.post("/mail/suggest")
def mail(body: MailIn) -> dict:
    return suggest_inbox(body.messages, body.method)


@router.post("/travel/plan")
def travel(body: TextIn) -> dict:
    return plan_trip(body.text)


@router.post("/agent/plan")
def agent(body: TextIn) -> dict:
    return plan_agent(body.text, body.files)
