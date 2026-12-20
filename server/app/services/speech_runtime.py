"""Real speech. Kokoro speaks. Whisper and Groq listen. Gemini Live is the duplex socket.

Model files download into the cache on first use. Keys stay in the environment.
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import urllib.request
import wave
from pathlib import Path

KOKORO_MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx"
KOKORO_VOICES_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"
KOKORO_MODEL_SHA256 = "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5"
KOKORO_VOICES_SHA256 = "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"
GEMINI_LIVE_MODEL = os.environ.get("GEMINI_LIVE_MODEL") or "models/gemini-2.5-flash-native-audio-latest"
GEMINI_LIVE_OPTIONS = ("models/gemini-2.5-flash-native-audio-latest", "models/gemini-3.8-live")
GEMINI_LIVE_URL = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
GROQ_STT_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_STT_MODEL = "whisper-large-v3-turbo"

download_progress = {"file": "", "bytes": 0, "total": 0}


def cache_dir() -> Path:
    raw = os.environ.get("JERRY_KOKORO_CACHE") or str(Path.home() / ".cache" / "jerry" / "kokoro")
    path = Path(raw)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _download(url: str, dest: Path, opener=None) -> None:
    download_progress["file"] = dest.name
    download_progress["bytes"] = 0
    download_progress["total"] = 0
    fetch = opener or urllib.request.urlopen
    with fetch(url) as response:
        total = int(response.headers.get("Content-Length") or 0)
        download_progress["total"] = total
        tmp = dest.with_suffix(dest.suffix + ".part")
        got = 0
        with tmp.open("wb") as handle:
            while True:
                block = response.read(1024 * 256)
                if not block:
                    break
                handle.write(block)
                got += len(block)
                download_progress["bytes"] = got
        tmp.replace(dest)


def ensure_kokoro_files(folder: Path | None = None, opener=None, *, verify: bool = True) -> tuple[Path, Path]:
    root = folder or cache_dir()
    root.mkdir(parents=True, exist_ok=True)
    model = root / "kokoro-v1.0.onnx"
    voices = root / "voices-v1.0.bin"
    if not model.exists() or (verify and not _checksum_ok(model, KOKORO_MODEL_SHA256)):
        _download(KOKORO_MODEL_URL, model, opener)
        if verify:
            _require_checksum(model, KOKORO_MODEL_SHA256)
    if not voices.exists() or (verify and not _checksum_ok(voices, KOKORO_VOICES_SHA256)):
        _download(KOKORO_VOICES_URL, voices, opener)
        if verify:
            _require_checksum(voices, KOKORO_VOICES_SHA256)
    return model, voices


def _checksum_ok(path: Path, expected: str) -> bool:
    if not path.is_file():
        return False
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest() == expected


def _require_checksum(path: Path, expected: str) -> None:
    if not _checksum_ok(path, expected):
        path.unlink(missing_ok=True)
        raise RuntimeError("The Kokoro download did not match its checksum.")


def pcm_to_wav(samples, sample_rate: int) -> bytes:
    if hasattr(samples, "clip"):
        clipped = samples.clip(-1, 1)
        ints = (clipped * 32767).astype("int16").tobytes()
    else:
        import array

        ints = array.array("h", (max(-32767, min(32767, int(float(sample) * 32767))) for sample in samples)).tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(int(sample_rate) or 24000)
        handle.writeframes(ints)
    return buf.getvalue()


def synthesize_kokoro(text: str, voice: str = "am_michael", *, folder: Path | None = None, engine_cls=None, opener=None) -> bytes:
    spoken = (text or "").strip() or "Hi sir, how are you?"
    model, voices = ensure_kokoro_files(folder, opener, verify=engine_cls is None)
    factory = engine_cls
    if factory is None:
        from kokoro_onnx import Kokoro as factory  # type: ignore
    engine = factory(str(model), str(voices))
    samples, rate = engine.create(spoken, voice=voice or "am_michael", speed=1.0, lang="en-us")
    return pcm_to_wav(samples, int(rate) or 24000)


def wav_to_mono_float32(data: bytes):
    """Decode a WAV to 16 kHz mono float32. faster-whisper must not see the WAV header."""

    import array
    import io
    import wave

    with wave.open(io.BytesIO(data), "rb") as handle:
        rate = handle.getframerate() or 16000
        channels = max(1, handle.getnchannels())
        width = handle.getsampwidth()
        frames = handle.readframes(handle.getnframes())
    if width != 2:
        raise ValueError("expected 16-bit wav")
    samples = array.array("h")
    samples.frombytes(frames[: len(frames) - (len(frames) % 2)])
    if channels > 1:
        samples = array.array("h", (samples[index] for index in range(0, len(samples), channels)))
    if rate != 16000 and samples:
        out_len = max(1, int(len(samples) * 16000 / rate))
        resampled = array.array("h")
        for index in range(out_len):
            src = min(len(samples) - 1, int(index * rate / 16000))
            resampled.append(samples[src])
        samples = resampled
    floats = [sample / 32768.0 for sample in samples]
    try:
        import numpy as np

        return np.asarray(floats, dtype="float32")
    except ImportError:
        return floats


def pcm16_to_float32(pcm: bytes, sample_rate: int = 16000):
    import array
    import io
    import wave

    if pcm[:4] == b"RIFF":
        return wav_to_mono_float32(pcm)
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) - (len(pcm) % 2)])
    if sample_rate != 16000 and samples:
        out_len = max(1, int(len(samples) * 16000 / sample_rate))
        samples = array.array("h", (samples[min(len(samples) - 1, int(index * sample_rate / 16000))] for index in range(out_len)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16000)
        handle.writeframes(samples.tobytes())
    return wav_to_mono_float32(buf.getvalue())


def transcribe_faster_whisper(pcm, sample_rate: int = 16000, model_size: str = "tiny.en", model_cls=None) -> str:
    """pcm is float32 samples at 16 kHz. faster-whisper reads that array. PyAV is not used."""

    if isinstance(pcm, (bytes, bytearray)):
        pcm = pcm16_to_float32(bytes(pcm), sample_rate)
        sample_rate = 16000
    if int(sample_rate) != 16000:
        raise ValueError("faster-whisper expects 16 kHz audio")
    factory = model_cls
    if factory is None:
        from faster_whisper import WhisperModel as factory  # type: ignore
    model = factory(model_size, device="cpu", compute_type="int8")
    segments, _info = model.transcribe(pcm, language="en")
    return " ".join(str(getattr(segment, "text", segment)).strip() for segment in segments).strip()


def transcribe_wav(data: bytes, model_cls=None) -> str:
    return transcribe_faster_whisper(wav_to_mono_float32(data), 16000, model_cls=model_cls)


def transcribe_groq(wav: bytes, api_key: str = "", poster=None) -> str:
    key = (api_key or os.environ.get("GROQ_API_KEY") or "").strip()
    if not key:
        raise RuntimeError("GROQ_API_KEY is not set")
    boundary = "jerry-whisper"
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\n{GROQ_STT_MODEL}\r\n"
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"speech.wav\"\r\n"
        f"Content-Type: audio/wav\r\n\r\n"
    ).encode() + wav + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(
        GROQ_STT_URL,
        data=body,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": "Jerry/0.1 (voice; jerry-assistant)",
        },
        method="POST",
    )
    send = poster or urllib.request.urlopen
    with send(request) as response:
        payload = json.loads(response.read().decode())
    return str(payload.get("text") or "").strip()


class GeminiLiveSession:
    """BidiGenerateContent. A new user turn while audio is playing is the barge-in."""

    def __init__(self, api_key: str = "", model: str = "") -> None:
        self.api_key = (api_key or os.environ.get("GEMINI_API_KEY") or "").strip()
        self.model = model or GEMINI_LIVE_MODEL
        self.socket = None
        self.playing = False
        self.sent: list[dict] = []
        self.inbox: list[dict] = []
        self._reader = None

    def url(self) -> str:
        return f"{GEMINI_LIVE_URL}?key={self.api_key}"

    def setup_message(self) -> dict:
        return {
            "setup": {
                "model": self.model,
                "generationConfig": {"responseModalities": ["AUDIO"]},
                "outputAudioTranscription": {},
                "realtimeInputConfig": {"automaticActivityDetection": {}},
            }
        }

    def connect(self, socket) -> None:
        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEY is not set")
        self.socket = socket
        self._send(self.setup_message())

    def send_pcm(self, pcm: bytes) -> None:
        if self.playing:
            self.barge_in()
        self._send({"realtimeInput": {"audio": {"data": base64.b64encode(pcm).decode(), "mimeType": "audio/pcm;rate=16000"}}})

    def end_turn(self) -> None:
        """Tell Gemini the user stopped. The reader, not this call, collects the reply."""

        self._send({"realtimeInput": {"audioStreamEnd": True}})

    def barge_in(self) -> None:
        self.playing = False
        self._send({"realtimeInput": {"activityStart": {}}})

    def start_reader(self) -> None:
        import threading

        if self._reader is not None or self.socket is None:
            return

        def _read() -> None:
            while self.socket is not None:
                try:
                    raw = self.socket.recv()
                except Exception:
                    break
                if not raw:
                    break
                try:
                    payload = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if isinstance(payload, dict):
                    self.absorb(payload)

        self._reader = threading.Thread(target=_read, daemon=True)
        self._reader.start()

    def absorb(self, payload: dict) -> None:
        audio, text = _live_parts(payload)
        if audio or text:
            self.inbox.append({"audio": audio, "text": text})
            if audio:
                self.playing = True

    def take(self, timeout: float = 0.0) -> dict:
        import time

        deadline = time.time() + max(0.0, timeout)
        while not self.inbox and time.time() < deadline:
            time.sleep(0.02)
        base = {"provider": "gemini_live", "stt": "gemini_live", "audio": None, "text": "", "accepted": True}
        if not self.inbox:
            return base
        item = self.inbox.pop(0)
        base.update(item)
        return base

    def mark_playing(self) -> None:
        self.playing = True

    def _send(self, message: dict) -> None:
        self.sent.append(message)
        if self.socket is not None:
            self.socket.send(json.dumps(message))


def capture_wasapi(seconds: float = 2.0, mic: bool = True, audio_module=None) -> dict:
    """Windows loopback plus the microphone. Other systems report that capture is unavailable."""

    module = audio_module
    if module is None:
        try:
            import pyaudiowpatch as module  # type: ignore
        except ImportError:
            return {"ok": False, "method": "wasapi_loopback", "mic": mic, "frames": 0, "reason": "pyaudiowpatch is not installed"}
    pa = module.PyAudio()
    try:
        host = pa.get_host_api_info_by_type(module.paWASAPI)
        speakers = pa.get_device_info_by_index(host["defaultOutputDevice"])
        loop = speakers if speakers.get("isLoopbackDevice") else None
        if loop is None:
            for index in range(pa.get_device_count()):
                info = pa.get_device_info_by_index(index)
                if info.get("isLoopbackDevice") and speakers["name"] in info["name"]:
                    loop = info
                    break
        if loop is None:
            return {"ok": False, "method": "wasapi_loopback", "mic": mic, "frames": 0, "reason": "No loopback device"}
        rate = int(loop["defaultSampleRate"])
        stream = pa.open(
            format=module.paInt16,
            channels=max(1, int(loop["maxInputChannels"] or 1)),
            rate=rate,
            input=True,
            frames_per_buffer=1024,
            input_device_index=loop["index"],
        )
        frames = []
        for _ in range(max(1, int(seconds * rate / 1024))):
            frames.append(stream.read(1024, exception_on_overflow=False))
        stream.stop_stream()
        stream.close()
        return {"ok": True, "method": "wasapi_loopback", "mic": mic, "frames": len(frames), "sample_rate": rate, "pcm": b"".join(frames)}
    finally:
        pa.terminate()


live_session_factory = None
notes_recorder = None


def _live_parts(payload: dict) -> tuple[str | None, str]:
    content = payload.get("serverContent") or {}
    spoken = content.get("outputAudioTranscription") or content.get("outputTranscription") or {}
    text = str(spoken.get("text") or "") if isinstance(spoken, dict) else ""
    parts = ((content.get("modelTurn") or {}).get("parts") or [])
    audio = None
    for part in parts:
        if not isinstance(part, dict) or part.get("thought"):
            continue
        inline = part.get("inlineData") or part.get("inline_data") or {}
        mime = str(inline.get("mimeType") or inline.get("mime_type") or "")
        if inline.get("data") and (not mime or mime.startswith("audio")):
            audio = str(inline["data"])
        elif not text and part.get("text"):
            text = str(part["text"])
    return audio, text


def live_reply(message: dict, *, session: GeminiLiveSession | None = None) -> dict:
    """One client frame. gemini_live is reported only when a live socket is connected."""

    if message.get("barge"):
        if session is not None:
            session.barge_in()
        connected = session is not None
        return {
            "event": "barge",
            "stop_playback": True,
            "provider": "gemini_live" if connected else "device",
            "stt": "gemini_live" if connected else "device",
            "audio": None,
            "text": "",
        }
    raw = message.get("pcm") or ""
    try:
        pcm = base64.b64decode(raw) if raw else b""
    except Exception:
        pcm = b""
    if session is None:
        return {
            "provider": "faster_whisper",
            "stt": "faster_whisper",
            "audio": None,
            "text": "",
            "reason": "gemini live is not connected",
        }
    if message.get("end") or message.get("silence"):
        session.end_turn()
    elif pcm:
        session.send_pcm(pcm)
    wait = 0.8 if message.get("end") or message.get("silence") else 0.0
    return session.take(wait)


class _SocketAdapter:
    def __init__(self, socket) -> None:
        self.socket = socket

    def send(self, text: str) -> None:
        self.socket.send(text)

    def recv(self):
        return self.socket.recv(timeout=8)


def open_gemini_live(model: str = "") -> GeminiLiveSession | None:
    """Open the Google live socket when a key and the websockets package are present."""

    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not key:
        return None
    try:
        from websockets.sync.client import connect
    except ImportError:
        return None
    session = GeminiLiveSession(api_key=key, model=model)
    try:
        sock = connect(
            session.url(),
            open_timeout=8,
            additional_headers={"User-Agent": "Jerry/0.1 (voice; jerry-assistant)"},
        )
    except Exception:
        return None
    session.connect(_SocketAdapter(sock))
    return session


class NotesRecorder:
    """Start and stop loopback capture, then transcribe, summarise, and save."""

    def __init__(self, capture=None, transcribe=None, save=None) -> None:
        import threading

        self._threading = threading
        self.capture = capture or (lambda seconds=0.5, mic=True: capture_wasapi(seconds=seconds, mic=mic))
        self.transcribe = transcribe or _transcribe_pcm
        self.save = save or (lambda note: None)
        self.running = False
        self._pcm = bytearray()
        self._thread = None

    def start(self) -> dict:
        if self.running:
            return {"ok": True, "running": True, "method": "wasapi_loopback"}
        first = self.capture(seconds=0.5, mic=True) or {}
        self._pcm = bytearray(first.get("pcm") or b"")
        self.running = bool(first.get("ok"))
        if self.running:
            self._thread = self._threading.Thread(target=self._pump, daemon=True)
            self._thread.start()
        return {
            "ok": bool(first.get("ok")),
            "running": self.running,
            "method": first.get("method") or "wasapi_loopback",
            "reason": first.get("reason", ""),
        }

    def _pump(self) -> None:
        import time

        while self.running:
            chunk = self.capture(seconds=0.5, mic=True) or {}
            data = chunk.get("pcm") or b""
            if data:
                self._pcm.extend(data)
            if not chunk.get("ok"):
                break
            time.sleep(0.05)

    def stop(self) -> dict:
        self.running = False
        thread = self._thread
        if thread is not None and thread is not self._threading.current_thread():
            thread.join(timeout=1.5)
        self._thread = None
        pcm = bytes(self._pcm)
        self._pcm = bytearray()
        text = ""
        if pcm:
            try:
                text = str(self.transcribe(pcm) or "").strip()
            except Exception as exc:
                return {"ok": False, "saved": False, "summary": "", "provider": "faster_whisper", "reason": exc.__class__.__name__}
        from app.services.assistant_local import compile_notes

        note = compile_notes([text], consent=True) if text else None
        if note:
            self.save(note)
        return {
            "ok": True,
            "saved": note is not None,
            "summary": (note or {}).get("summary", ""),
            "actions": (note or {}).get("actions", []),
            "decisions": (note or {}).get("decisions", []),
            "project": (note or {}).get("project", "presentation"),
            "provider": "faster_whisper",
            "method": "wasapi_loopback",
        }


def _transcribe_pcm(pcm: bytes) -> str:
    try:
        return transcribe_faster_whisper(pcm)
    except Exception:
        return ""


def active_notes() -> NotesRecorder:
    global notes_recorder
    if notes_recorder is None:
        notes_recorder = NotesRecorder()
    return notes_recorder


_VOICE_LIMIT = 280


def spoken_reply(text: str, *, detail: bool = False) -> str:
    """One or two spoken sentences. Markdown is not read aloud."""

    cleaned = re.sub(r"```.*?```", " ", text or "", flags=re.S)
    cleaned = re.sub(r"[#*_`>\[\]]", " ", cleaned)
    cleaned = re.sub(r"\s+([.!?])", r"\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return ""
    if not detail:
        parts = re.split(r"(?<=[.!?])\s+", cleaned)
        cleaned = " ".join(parts[:2]).strip()
    return cleaned[:_VOICE_LIMIT]


def answer_with_free_models(prompt: str, *, private: bool = True, poster=None) -> str:
    """Gemini, then an OpenRouter free model, then Groq. Private mode stays on this machine."""

    from app.services.fraud import FINANCIAL_REFUSAL, financial_refusal, secret_kind

    if financial_refusal(prompt) or secret_kind(prompt):
        return FINANCIAL_REFUSAL
    from app.services.instant_commands import scrub_for_cloud

    prompt = scrub_for_cloud(prompt)
    if private:
        from app.services.local_llm import answer_private

        return spoken_reply(answer_private(prompt, platform=str(os.environ.get("JERRY_CLIENT_PLATFORM") or "")))
    send = poster or _post_json
    prompt = (
        "Reply in one or two short spoken sentences. No markdown and no lists, unless the person asked for detail.\n"
        + scrub_for_cloud(prompt)
    )
    gemini_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if gemini_key and not private:
        for model in ("gemini-3.1-flash-lite", "gemini-3.8-flash", "gemini-3.5-flash"):
            text = send(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}",
                {"contents": [{"parts": [{"text": prompt}]}]},
                {},
            )
            if text:
                return text
    openrouter_key = (os.environ.get("OPENROUTER_API_KEY") or "").strip()
    if openrouter_key:
        from app.services.studio import openrouter_models

        for model in openrouter_models()[:4] or ["openrouter/auto"]:
            text = send(
                "https://openrouter.ai/api/v1/chat/completions",
                {"model": model, "messages": [{"role": "user", "content": prompt}]},
                {"Authorization": f"Bearer {openrouter_key}"},
            )
            if text:
                return text
    groq_key = (os.environ.get("GROQ_API_KEY") or "").strip()
    if groq_key:
        text = send(
            "https://api.groq.com/openai/v1/chat/completions",
            {"model": "llama-3.1-8b-instant", "messages": [{"role": "user", "content": prompt}]},
            {"Authorization": f"Bearer {groq_key}", "User-Agent": "Jerry/0.1 (voice; jerry-assistant)"},
        )
        if text:
            return text
    return ""


def _post_json(url: str, body: dict, headers: dict) -> str:
    import urllib.request

    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "Jerry/0.1", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            payload = json.loads(response.read().decode())
    except Exception:
        return ""
    if "candidates" in payload:
        parts = (((payload.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
        return " ".join(str(part.get("text") or "") for part in parts if isinstance(part, dict) and not part.get("thought")).strip()
    choices = payload.get("choices") or []
    if choices and isinstance(choices[0], dict):
        return str(((choices[0].get("message") or {}).get("content")) or "").strip()
    return ""


def run_voice_turn(wav: bytes, *, private: bool = True, transcribe=None, reply_fn=None, speaker=None, groq=None) -> dict:
    """STT, a free text reply, then Kokoro. Groq Whisper is the STT fallback."""

    text = ""
    stt = "device"
    reason = ""
    try:
        samples = wav_to_mono_float32(wav) if wav[:4] == b"RIFF" else pcm16_to_float32(wav)
        text = str((transcribe or transcribe_faster_whisper)(samples) or "").strip()
        if text:
            stt = "faster_whisper"
    except Exception as exc:
        reason = exc.__class__.__name__
    if not text and (groq is not None or (os.environ.get("GROQ_API_KEY") or "").strip()):
        try:
            text = str((groq or transcribe_groq)(wav) or "").strip()
            if text:
                stt = "groq_whisper"
                reason = ""
        except Exception as exc:
            reason = exc.__class__.__name__
    reply = ""
    if text:
        from app.services.instant_commands import apply_vocabulary, parse_instant

        text = apply_vocabulary(text)
        instant = parse_instant(text)
        if text.strip().lower() in {"yes", "yes do it", "confirm"}:
            from app.services.voice_guard import accept_live_yes

            checked = accept_live_yes(text, wav)
            if checked.get("checked"):
                reply = str(checked.get("speech") or "Confirmed.")
                instant = {"kind": "voice_id", "speech": reply, "confirm": False, "ok": checked["ok"]}
        if instant is not None:
            reply = str(instant.get("speech") or "")
        else:
            raw_reply = str((reply_fn or answer_with_free_models)(text, private=private) or "")
            detail = "detail" in text.lower() or "explain" in text.lower()
            reply = spoken_reply(raw_reply, detail=detail)
    audio = None
    if reply:
        try:
            from app.services.reply_cache import cached_reply

            synth = speaker or synthesize_kokoro
            spoken = cached_reply(reply, synth) or synth(reply)
            audio = base64.b64encode(spoken).decode()
        except Exception:
            audio = None
    return {
        "stt": stt,
        "text": text,
        "reply": reply,
        "audio": audio,
        "tts": "kokoro" if audio else "system",
        "voice": "am_michael",
        "paid": False,
        "live_ready": bool((os.environ.get("GEMINI_API_KEY") or "").strip()),
        "reason": reason,
        "wired": True,
    }


def run_cascade(pcm, *, private: bool, quota, reply: str, groq_wav: bytes = b"", synthesize=None, local=None, groq=None, live=None) -> dict:
    from app.services.assistant_local import route_speech

    chosen = route_speech(private=private, quota=quota, groq=groq is not None, live_ready=live is not None)
    transcript = ""
    if chosen["stt"].startswith("gemini") and live is not None:
        transcript = live(pcm)
    elif chosen["stt"] == "groq_whisper" and groq is not None:
        transcript = groq(groq_wav or b"")
    elif local is not None:
        transcript = local(pcm)
    speaker = synthesize or synthesize_kokoro
    audio = speaker(reply, voice=chosen["voice"])
    return {**chosen, "transcript": transcript, "audio_wav": audio}
