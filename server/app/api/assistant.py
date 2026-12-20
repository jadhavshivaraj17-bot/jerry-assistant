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


class KeysIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gemini: str = ""
    groq: str = ""
    openrouter: str = ""


class NotesSave(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: str = "presentation"
    summary: str = ""


class AudioIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wav_base64: str = ""
    private: bool = True
    platform: str = ""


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

    raw = base64.b64decode(body.wav_base64) if body.wav_base64 else b""
    try:
        from app.services.speech_runtime import transcribe_wav

        text = transcribe_wav(raw)
        return {"provider": "faster_whisper", "stt": "faster_whisper", "text": text}
    except Exception as exc:
        groq_key = (os.environ.get("GROQ_API_KEY") or "").strip()
        if groq_key and raw:
            try:
                from app.services.speech_runtime import transcribe_groq

                return {"provider": "groq_whisper", "stt": "groq_whisper", "text": transcribe_groq(raw)}
            except Exception as groq_exc:
                return {"provider": "device", "stt": "device", "text": "", "reason": groq_exc.__class__.__name__}
        return {"provider": "device", "stt": "device", "text": "", "reason": exc.__class__.__name__}


@router.post("/voice/cascade")
def cascade(body: AudioIn) -> dict:
    import base64

    from app.services.speech_runtime import run_voice_turn

    raw = base64.b64decode(body.wav_base64) if body.wav_base64 else b""
    if body.platform:
        os.environ["JERRY_CLIENT_PLATFORM"] = body.platform
    if not raw:
        return {"stt": "device", "text": "", "reply": "", "audio": None, "tts": "system", "paid": False, "wired": True, "live_ready": bool((os.environ.get("GEMINI_API_KEY") or "").strip())}
    return run_voice_turn(raw, private=body.private)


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


@router.post("/notes")
def save_notes(body: NotesSave) -> dict:
    summary = (body.summary or "").strip()
    project = (body.project or "presentation").strip() or "presentation"
    if not summary:
        return {"ok": False, "saved": False}
    from app.services.fraud import financial_refusal, secret_kind

    if financial_refusal(summary) or secret_kind(summary):
        return {"ok": False, "saved": False, "reason": "financial"}
    saved = store().remember(f"{project}: {summary}", "project", force=True)
    return {"ok": bool(saved.get("ok")), "saved": bool(saved.get("saved")), "project": project, "id": saved.get("id")}


@router.post("/keys")
def set_keys(body: KeysIn) -> dict:
    """Keep keys in this process only. The response never contains a key value."""

    for name, value in (("GEMINI_API_KEY", body.gemini), ("GROQ_API_KEY", body.groq), ("OPENROUTER_API_KEY", body.openrouter)):
        cleaned = (value or "").strip()
        if cleaned:
            os.environ[name] = cleaned
    return {
        "ok": True,
        "gemini": bool((os.environ.get("GEMINI_API_KEY") or "").strip()),
        "groq": bool((os.environ.get("GROQ_API_KEY") or "").strip()),
        "openrouter": bool((os.environ.get("OPENROUTER_API_KEY") or "").strip()),
    }


@router.websocket("/voice/live")
async def voice_live(socket: WebSocket) -> None:
    from app.services.pair_guard import pair_matches

    presented = socket.headers.get("x-jerry-pair") or socket.query_params.get("pair")
    if not pair_matches(presented):
        await socket.close(code=1008)
        return
    await socket.accept()
    from app.services import speech_runtime as speech

    session = speech.live_session_factory() if speech.live_session_factory else speech.open_gemini_live()
    if session is not None:
        session.start_reader()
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


class DraftsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    messages: list[dict] = Field(default_factory=list)
    provider: str = "outlook"
    owner: str = ""
    scheduled: bool = False


@router.post("/drafts/prepare")
def prepare_drafts(body: DraftsIn) -> dict:
    """Apply the weekday draft rules. The phone writes the mailbox draft. Nothing is sent."""

    from datetime import datetime
    from pathlib import Path

    from app.services.reply_drafts import StyleBook, prepare_due

    root = Path(os.environ.get("JERRY_DATA_DIR") or ".jerry")
    root.mkdir(parents=True, exist_ok=True)
    book = StyleBook(root / "style.sqlite")
    try:
        messages = []
        for item in body.messages:
            message = dict(item)
            if body.owner and not message.get("owner"):
                message["owner"] = body.owner
            messages.append(message)
        calls = []

        def poster(method, url, payload):
            calls.append({"method": method, "url": url})
            return {"id": "planned"}

        result = prepare_due(
            book,
            messages,
            provider=body.provider,
            poster=poster,
            now=datetime.now(),
            force=not body.scheduled,
        )
        result["calls"] = calls
        result["sent"] = False
        return result
    finally:
        book.close()


class InstantIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    vocabulary: dict[str, str] = Field(default_factory=dict)


@router.post("/instant")
def instant(body: InstantIn) -> dict:
    from app.services.instant_commands import apply_vocabulary, parse_instant, route_intent

    text = apply_vocabulary(body.text, body.vocabulary)
    action = parse_instant(text)
    return {"intent": route_intent(text), "action": action, "text": text, "model": action is None}


@router.get("/diagnostics")
def diagnostics() -> dict:
    from app.services.instant_commands import latency_summary

    return latency_summary()


class BriefIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    meetings: list[dict] = Field(default_factory=list)
    mail: list[dict] = Field(default_factory=list)
    reminders: list[str] = Field(default_factory=list)
    travel: list[str] = Field(default_factory=list)


@router.post("/brief")
def brief(body: BriefIn) -> dict:
    from app.services.morning import morning_brief

    return morning_brief(meetings=body.meetings, mail=body.mail, reminders=body.reminders, travel=body.travel)


class DocIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str


@router.post("/document")
def document(body: DocIn) -> dict:
    from app.services.local_docs import document_markdown

    return document_markdown(body.path)


class PostIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    title: str
    platform: str
    connected: bool = False


@router.post("/posts/queue")
def posts_queue(body: PostIn) -> dict:
    from app.services.posting import queue_item

    return queue_item(kind=body.kind, title=body.title, platform=body.platform, connected=body.connected)


@router.post("/posts/stop")
def posts_stop() -> dict:
    from app.services.posting import stop_posting

    return stop_posting()


@router.get("/posts")
def posts_view() -> dict:
    from app.services.posting import queue_view

    return {"items": queue_view()}


class OkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    summary: str


@router.post("/ok")
def ok_add(body: OkIn) -> dict:
    from app.services.ok_queue import enqueue

    return enqueue(body.kind, body.summary)


@router.get("/ok")
def ok_view() -> dict:
    from app.services.ok_queue import pending

    return {"items": pending()}


class HintIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transcript: str


@router.post("/hints")
def hints(body: HintIn) -> dict:
    from app.services.meeting_hints import suggest

    return suggest(body.transcript)


class CalendarWriteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str
    title: str
    confirmed: bool = False
    write_scope: bool = False
    send_invite: bool = False
    invite_confirmed: bool = False
    provider: str = "outlook"
    token: str = ""


@router.post("/calendar/write")
def calendar_write(body: CalendarWriteIn) -> dict:
    from app.services.calendar_write import write_event

    calls = []

    def poster(method, url, payload):
        calls.append({"method": method, "url": url})
        return {"id": "planned"}

    result = write_event(
        provider=body.provider,
        action=body.action,
        title=body.title,
        confirmed=body.confirmed,
        write_scope=body.write_scope,
        token=body.token,
        poster=poster,
        send_invite=body.send_invite,
        invite_confirmed=body.invite_confirmed,
    )
    result["calls"] = calls
    result.pop("token", None)
    return result


class TripIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    place: str
    page_text: str = ""


@router.post("/travel/prepare")
def travel_prepare(body: TripIn) -> dict:
    from app.services.travel_prep import prepare_trip

    return prepare_trip(body.place, page_text=body.page_text)


class VideoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connected: dict[str, bool] = Field(default_factory=dict)
    tokens: dict[str, dict] = Field(default_factory=dict)


@router.post("/videos/day")
def videos_day(body: VideoIn) -> dict:
    from app.services.video_day import produce_day

    result = produce_day(connected=body.connected, tokens=body.tokens)
    result.pop("tokens", None)
    return result


class OauthStartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str
    client_id: str
    challenge: str
    state: str
    desktop: bool = True
    organization: bool = False


@router.post("/accounts/authorize")
def accounts_authorize(body: OauthStartIn) -> dict:
    from app.services.account_oauth import authorize_url, redirect_uri

    return {
        "url": authorize_url(
            body.provider,
            client_id=body.client_id,
            challenge=body.challenge,
            state=body.state,
            desktop=body.desktop,
            organization=body.organization,
        ),
        "redirect_uri": redirect_uri(desktop=body.desktop),
    }


class OauthExchangeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str
    client_id: str
    code: str
    verifier: str
    desktop: bool = True
    client_secret: str = ""


@router.post("/accounts/exchange")
def accounts_exchange(body: OauthExchangeIn) -> dict:
    from app.services.account_oauth import exchange_code

    tokens = exchange_code(
        body.provider,
        client_id=body.client_id,
        code=body.code,
        verifier=body.verifier,
        desktop=body.desktop,
        secret=body.client_secret,
    )
    tokens.pop("client_secret", None)
    return tokens


class PublishIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    platform: str
    token: str = ""
    title: str
    video_url: str = ""


@router.post("/posts/publish")
def posts_publish(body: PublishIn) -> dict:
    from app.services.official_post import publish

    result = publish(platform=body.platform, token=body.token, title=body.title, video_url=body.video_url)
    result.pop("token", None)
    return result


class VoiceEnrollIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    samples: list[float]


@router.post("/voice/enroll")
def voice_enroll(body: VoiceEnrollIn) -> dict:
    from app.services.voice_guard import enroll_samples

    return {"enrolled": True, "print": enroll_samples(body.samples)}


@router.post("/voice/pending")
def voice_pending() -> dict:
    from app.services.voice_guard import set_pending_risky

    set_pending_risky(True)
    return {"pending": True}
