from datetime import datetime

from fastapi.testclient import TestClient

from app.main import create_app
from app.services.assistant_local import (
    RecallStore,
    compile_notes,
    notes_from_audio,
    plan_agent,
    plan_display,
    plan_open,
    plan_trip,
    search_files,
    suggest_inbox,
    voice_plan,
)
from app.settings import Settings


def test_voice_stays_free_and_keeps_keys_out_of_the_plan():
    plan = voice_plan({"GEMINI_API_KEY": "secret-gemini", "GROQ_API_KEY": "", "JERRY_TTS_PROVIDER": "elevenlabs"})
    assert plan["paid"] is False
    assert plan["tts"] == "system"
    assert plan["voice"] == "male"
    assert plan["stt"] == "gemini_live"
    assert plan["refused_paid"] == "elevenlabs"
    assert "secret-gemini" not in str(plan)
    local = voice_plan({"JERRY_TTS_PROVIDER": "piper", "JERRY_STT_PROVIDER": "faster_whisper", "JERRY_FASTER_WHISPER": "model"})
    assert local["tts"] == "kokoro"
    assert local["stt"] == "faster_whisper"
    assert local["tts_chain"] == ["kokoro", "system"]
    assert local["voice"] == "am_michael"
    assert local["piper_linked"] is False
    linked = voice_plan({"JERRY_TTS_PROVIDER": "piper", "JERRY_PIPER_BIN": "/opt/piper"})
    assert linked["tts"] == "piper"
    assert "piper" in linked["tts_chain"]


def test_sqlite_memory_searches_and_refuses_a_balance(tmp_path):
    store = RecallStore(str(tmp_path / "recall.sqlite"))
    assert store.remember("The tracker lives on the shared drive")["reason"] == "off"
    store.learning = True
    assert store.remember("what is my bank balance")["reason"] == "financial"
    saved = store.remember("The tracker lives on the shared drive", "project")
    assert saved["ok"] is True
    store.edit(saved["id"], "The tracker folder is shared.")
    assert "shared" in store.search("tracker")[0]["text"]
    assert "tracker" in store.context_block("tracker")
    store.set_paused(True)
    assert store.context_block("tracker") == ""
    store.wipe()
    assert store.rows() == []


def test_display_files_notes_mail_and_travel():
    assert plan_display("connect the laptop to the TV")["command"] == "DisplaySwitch.exe /extend"
    assert "/clone" in plan_display("duplicate")["command"]
    assert "/external" in plan_display("second screen only")["command"]
    assert "/internal" in plan_display("disconnect")["command"]
    cast = plan_display("cast wireless")
    assert cast["wireless"] is True
    assert cast["needs_confirmation"] is True
    paths = [r"D:\work\PSPC tracker.xlsx", r"D:\payroll\wages.xlsx", r"D:\work\Friday deck.pptx", r"D:\work\brief.pdf"]
    hits = search_files("pspc trakcer", paths, ["payroll"])
    assert hits[0]["name"] == "PSPC tracker.xlsx"
    assert search_files("wages", paths, ["payroll"]) == []
    opened = plan_open(hits[0]["path"])
    assert "excel" in opened["command"]
    assert "powerpnt.exe /s" in plan_open(r"D:\work\Friday deck.pptx")["command"]
    assert plan_open(hits[0]["path"])["keys"] == "ctrl+shift+f1"
    assert plan_open(r"D:\payroll\wages.xlsx", ["payroll"])["refused"] is True

    wav = bytearray(44)
    wav[0:4] = b"RIFF"
    wav.extend(b"\x00" * 8)
    calls = {"n": 0}

    def transcribe(_chunk):
        calls["n"] += 1
        if calls["n"] > 1:
            return ""
        return "We decided to ship the tracker. Action: update the deck. The bank balance is 10."

    notes = notes_from_audio(bytes(wav), transcribe, consent=True)
    assert "ship the tracker" in notes["decisions"][0]
    assert "bank balance" not in notes["summary"]
    assert notes_from_audio(bytes(wav), lambda _chunk: "We decided to wait.", consent=False) is None
    assert compile_notes(["We decided to ship."], consent=True)["indicator"] == "Jerry is taking notes"

    mail = suggest_inbox(
        [
            {"subject": "Deck review?", "body": "Can you reply?"},
            {"subject": "Your bank balance", "body": "Open the statement"},
        ]
    )
    assert mail["sends"] is False
    assert mail["needs_confirmation"] is True
    assert "Deck review" in mail["drafts"][0]
    trip = plan_trip("book a flight to Lisbon", datetime(2026, 12, 16, 8))
    assert trip["stops_at_payment"] is True
    assert trip["enters_card"] is False
    assert trip["needs_confirmation"] is True
    assert "Lisbon" in trip["flight_url"]
    assert plan_trip("pay with my credit card")["refused"] is True


def test_voice_picker_preview_fallback_and_saved_choice(tmp_path):
    from app.services.assistant_local import VoicePrefs, clone_voice, preview_voice, resolve_tts

    jerry = resolve_tts("kokoro", "am_michael")
    assert jerry["label"] == "Jerry"
    assert jerry["voice"] == "am_michael"
    assert resolve_tts("kokoro", "am_michael", ready={"edge", "system"})["engine"] == "system"
    assert resolve_tts("edge", "en-US-GuyNeural")["engine"] == "kokoro"
    assert resolve_tts("edge", "en-US-GuyNeural", ready={"kokoro", "edge", "system"})["voice"] == "en-US-GuyNeural"
    assert resolve_tts("elevenlabs", "rachel")["engine"] == "system"
    preview = preview_voice("edge", "en-US-GuyNeural", "Hello there. How are you?", ready={"kokoro", "edge", "system"})
    assert preview["paid"] is False
    assert preview["engine"] == "edge"
    assert preview["sentences"] == ["Hello there.", "How are you?"]
    assert "unofficial" in preview["note"].lower()
    assert clone_voice(consent=False, source="own")["allowed"] is False
    assert clone_voice(consent=True, source="celebrity")["allowed"] is False
    assert clone_voice(consent=True, source="own")["allowed"] is True

    VoicePrefs.shared = VoicePrefs()
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'voices.db'}"))
    with TestClient(app) as client:
        catalog = client.get("/api/assistant/voices")
        ids = [row["id"] for row in catalog.json()["voices"]]
        assert ids[:4] == ["am_michael", "am_adam", "bm_george", "bm_lewis"]
        assert "en-US-AndrewNeural" in ids
        import app.services.speech_runtime as speech

        speech.synthesize_kokoro = lambda text, voice="am_michael", **_kwargs: b"RIFF" + b"\x00" * 40
        heard = client.post("/api/assistant/voice/preview", json={"engine": "kokoro", "voice": "bm_george", "text": "Good evening."})
        assert heard.json()["voice"] == "bm_george"
        assert heard.json()["audio"].startswith("UklG")
        saved = client.post("/api/assistant/voice/choice", json={"engine": "kokoro", "voice": "bm_george"})
        assert saved.json()["engine"] == "kokoro"
        assert saved.json()["voice"] == "bm_george"
        skipped = client.post("/api/assistant/voice/choice", json={"engine": "piper", "voice": "en_US-ryan-medium"})
        assert skipped.json()["engine"] == "kokoro"
        again = client.get("/api/assistant/voice")
        assert again.json()["choice"]["voice"] == "am_michael"
        assert "elevenlabs" not in again.text.lower()
    VoicePrefs.shared = None


def test_speech_runtime_speaks_listens_and_chunks_on_frames(tmp_path):
    import io
    import wave

    from app.services.speech_runtime import GeminiLiveSession, pcm_to_wav, transcribe_faster_whisper, transcribe_groq

    wav = pcm_to_wav([0.0, 0.2, -0.2, 0.0], 16000)
    assert wav[:4] == b"RIFF"
    with wave.open(io.BytesIO(wav), "rb") as handle:
        assert handle.getnframes() == 4
    chunks = __import__("app.services.assistant_local", fromlist=["chunk_wav"]).chunk_wav(wav, 2)
    assert len(chunks) == 2
    with wave.open(io.BytesIO(chunks[0]), "rb") as handle:
        assert handle.getnframes() >= 1

    class _Segment:
        def __init__(self, text):
            self.text = text

    class _Model:
        def __init__(self, *_args, **_kwargs):
            pass

        def transcribe(self, pcm, language="en"):
            assert language == "en"
            return [_Segment("hello jerry")], None

    assert transcribe_faster_whisper([0.0, 0.1], model_cls=_Model) == "hello jerry"
    captured = {}

    class _Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'{"text":"hello from groq"}'

    def poster(request):
        captured["url"] = request.full_url
        captured["auth"] = request.headers["Authorization"]
        captured["agent"] = request.headers["User-agent"]
        captured["body"] = request.data
        return _Response()

    assert transcribe_groq(wav, api_key="groq-test", poster=poster) == "hello from groq"
    assert b"whisper-large-v3-turbo" in captured["body"]
    assert captured["auth"] == "Bearer groq-test"
    assert captured["agent"].startswith("Jerry/")
    assert "groq-test" not in captured["url"]

    live = GeminiLiveSession(api_key="gem-test")

    class _Socket:
        def __init__(self):
            self.messages = []

        def send(self, raw):
            self.messages.append(raw)

    socket = _Socket()
    live.connect(socket)
    live.mark_playing()
    live.send_pcm(b"\x00\x00")
    assert any("activityStart" in message for message in socket.messages)
    assert "gem-test" not in str(live.sent)

    class _Engine:
        def __init__(self, model, voices):
            self.model = model

        def create(self, text, voice="am_michael", speed=1.0, lang="en-us"):
            return [0.0, 0.5], 24000

    model = tmp_path / "kokoro-v1.0.onnx"
    voices = tmp_path / "voices-v1.0.bin"
    model.write_bytes(b"onnx")
    voices.write_bytes(b"voices")
    from app.services.speech_runtime import synthesize_kokoro

    spoken = synthesize_kokoro("Hello", folder=tmp_path, engine_cls=_Engine)
    assert spoken[:4] == b"RIFF"


def test_agent_holds_the_gate_and_the_api_hides_keys(tmp_path):
    plan = plan_agent("pull the PSPC tracker and next slide", [r"D:\work\PSPC tracker.xlsx"])
    assert plan["pending"][0]["tool"] == "files"
    assert plan_agent("pay my bank balance")["refused"] is True
    assert plan_agent("stop")["stopped"] is True

    RecallStore.shared = RecallStore(str(tmp_path / "api.sqlite"))
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'app.db'}"))
    with TestClient(app) as client:
        heard = client.get("/api/assistant/voice")
        assert heard.status_code == 200
        assert heard.json()["paid"] is False
        assert "GEMINI_API_KEY" not in heard.text
        client.post("/api/assistant/memory/learning", json={"learning": True})
        saved = client.post("/api/assistant/memory", json={"text": "The tracker is shared.", "kind": "project"})
        assert saved.json()["ok"] is True
        refused = client.post("/api/assistant/memory", json={"text": "my bank balance", "kind": "fact"})
        assert refused.json()["reason"] == "financial"
        found = client.get("/api/assistant/memory", params={"q": "tracker"})
        assert "shared" in found.json()["context"]
        display = client.post("/api/assistant/display", json={"text": "extend the screen"})
        assert display.json()["command"] == "DisplaySwitch.exe /extend"
        mail = client.post("/api/assistant/mail/suggest", json={"messages": [{"subject": "Hello?", "body": "Free tomorrow?"}]})
        assert mail.json()["sends"] is False
    RecallStore.shared = None


def test_live_socket_and_notes_use_the_assistant_routes(tmp_path):
    import base64
    import json

    import app.services.speech_runtime as speech
    from app.services.speech_runtime import GeminiLiveSession, NotesRecorder, live_reply

    class Fake:
        def __init__(self):
            self.sent = []
            self.left = 1

        def send(self, text):
            self.sent.append(text)

        def recv(self):
            if self.left <= 0:
                raise TimeoutError()
            self.left -= 1
            return json.dumps(
                {
                    "serverContent": {
                        "outputAudioTranscription": {"text": "hello"},
                        "modelTurn": {"parts": [{"inlineData": {"mimeType": "audio/pcm", "data": base64.b64encode(b"RIFF").decode()}}, {"thought": True, "text": "thinking"}]},
                    }
                }
            )

    session = GeminiLiveSession(api_key="gem-test")
    socket = Fake()
    session.connect(socket)
    session.absorb(json.loads(socket.recv()))
    bare = live_reply({"pcm": base64.b64encode(b"\x00\x01").decode()}, session=None)
    assert bare["provider"] == "faster_whisper"
    assert bare["stt"] != "gemini_live"
    heard = live_reply({"pcm": base64.b64encode(b"\x00\x01").decode()}, session=session)
    assert heard["provider"] == "gemini_live"
    assert heard["audio"]
    assert heard["text"] == "hello"
    assert "thinking" not in heard["text"]
    ended = live_reply({"end": True}, session=session)
    assert ended["provider"] == "gemini_live"
    assert any("audioStreamEnd" in item for item in socket.sent)
    barge = live_reply({"barge": True}, session=session)
    assert barge["stop_playback"] is True
    assert "gem-test" not in json.dumps(session.sent)

    saved = []
    speech.notes_recorder = NotesRecorder(
        capture=lambda seconds=0.5, mic=True: {"ok": True, "pcm": b"pcm-bytes", "method": "wasapi_loopback"},
        transcribe=lambda pcm: "We decided to keep the notes.",
        save=saved.append,
    )
    live = GeminiLiveSession(api_key="gem-test")
    live.connect(Fake())
    live.absorb(json.loads(live.socket.recv()))
    speech.live_session_factory = lambda: live
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'live.db'}"))
    try:
        with TestClient(app) as client:
            with client.websocket_connect("/api/assistant/voice/live") as ws:
                ws.send_json({"pcm": base64.b64encode(b"\x00\x01").decode()})
                got = ws.receive_json()
                assert got["provider"] == "gemini_live"
                assert got["stt"] == "gemini_live"
                assert got["audio"]
            started = client.post("/api/assistant/notes/start")
            assert started.json()["running"] is True
            stopped = client.post("/api/assistant/notes/stop")
            body = stopped.json()
            assert body["saved"] is True
            assert "decided" in body["summary"]
            assert "pcm" not in body
            assert saved
    finally:
        speech.live_session_factory = None
        if speech.notes_recorder is not None:
            speech.notes_recorder.stop()
        speech.notes_recorder = None


def test_cascade_without_a_gemini_key_reports_the_device(tmp_path, monkeypatch):
    import base64

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'cascade.db'}"))
    with TestClient(app) as client:
        ready = client.get("/api/assistant/voice")
        assert ready.status_code == 200
        assert ready.json()["live_ready"] is False
        assert "GEMINI_API_KEY" not in ready.text
        heard = client.post("/api/assistant/voice/cascade", json={"wav_base64": base64.b64encode(b"RIFFjunk").decode(), "private": True})
        body = heard.json()
        assert body["live_ready"] is False
        assert body["stt"] == "device"
        assert body["stt"] != "gemini_live"


def test_a_real_wav_is_float32_before_whisper():
    import math
    import struct
    import wave
    from io import BytesIO

    from app.services.speech_runtime import run_voice_turn, wav_to_mono_float32

    buf = BytesIO()
    with wave.open(buf, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16000)
        handle.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(index / 8))) for index in range(1600)))
    wav = buf.getvalue()
    samples = wav_to_mono_float32(wav)
    assert len(samples) == 1600
    assert float(samples[0]) == samples[0] / 1

    def transcribe(pcm, sample_rate=16000, model_size="tiny.en", model_cls=None):
        assert len(pcm) == 1600
        assert abs(float(pcm[10])) <= 1
        return "hello there"

    turned = run_voice_turn(wav, private=False, transcribe=transcribe, reply_fn=lambda text, private=False: f"I heard {text}", speaker=lambda text: b"RIFF" + b"\x00" * 16)
    assert turned["stt"] == "faster_whisper"
    assert turned["text"] == "hello there"
    assert turned["reply"] == "I heard hello there"
    assert turned["audio"]
    assert turned["tts"] == "kokoro"


def test_openrouter_discovery_reads_a_mocked_catalog(monkeypatch):
    from app.services.studio import refresh_openrouter_models, remember_free_models

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    remember_free_models([])

    class _Body:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            import json

            return json.dumps(
                {
                    "data": [
                        {"id": "acme/chat:free", "architecture": {"modality": "text->text"}, "pricing": {"prompt": "0", "completion": "0"}},
                        {"id": "google/lyria-3-pro", "architecture": {"modality": "text->audio"}, "pricing": {"prompt": "0", "completion": "0"}},
                    ]
                }
            ).encode()

    names = refresh_openrouter_models(lambda request, timeout=8: _Body())
    assert names == ["acme/chat:free"]
    remember_free_models([])


def test_pairing_token_blocks_keys_until_it_matches(tmp_path, monkeypatch):
    monkeypatch.setenv("JERRY_PAIR_TOKEN", "pair-secret")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'jerry.db'}"))
    with TestClient(app) as client:
        denied = client.post("/api/assistant/keys", json={"gemini": "secret-value"})
        assert denied.status_code == 401
        assert "secret-value" not in denied.text
        allowed = client.post(
            "/api/assistant/keys",
            json={"gemini": "secret-value"},
            headers={"X-Jerry-Pair": "pair-secret"},
        )
        assert allowed.status_code == 200
        assert allowed.json()["gemini"] is True
        assert "secret-value" not in allowed.text
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


def test_notes_save_even_when_learning_is_off():
    book = RecallStore(":memory:")
    book.learning = False
    saved = book.remember("site visit: slab done", "project", force=True)
    assert saved["saved"] is True
    assert book.rows()[0]["text"] == "site visit: slab done"


def test_spoken_replies_are_short_and_private_mode_stays_local():
    from app.services.speech_runtime import GeminiLiveSession, answer_with_free_models, spoken_reply

    assert GeminiLiveSession(api_key="k").setup_message()["setup"]["outputAudioTranscription"] == {}
    spoken = spoken_reply("## Hello\n\nThis is **one**. This is two. This is three.")
    assert spoken == "Hello This is one. This is two."
    calls = []
    text = answer_with_free_models("what is the weather", private=True, poster=lambda *args: calls.append(args) or "long")
    assert calls == []
    assert "I heard you" not in text
    assert "local model" in text.lower()
    assert len(text) < 280
    from app.services.local_llm import NEED_LAPTOP, answer_private

    class _Body:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"message":{"content":"It is clear. Bring a coat."}}'

    heard = answer_private("what is the weather", opener=lambda request, timeout=4: _Body())
    assert "coat" in heard
    assert answer_private("what is the weather", platform="android") == NEED_LAPTOP
