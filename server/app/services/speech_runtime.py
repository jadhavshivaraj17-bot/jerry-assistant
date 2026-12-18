"""Real speech. Kokoro speaks. Whisper and Groq listen. Gemini Live is the duplex socket.

Model files download into the cache on first use. Keys stay in the environment.
"""

from __future__ import annotations

import base64
import io
import json
import os
import urllib.request
import wave
from pathlib import Path

KOKORO_MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx"
KOKORO_VOICES_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"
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


def ensure_kokoro_files(folder: Path | None = None, opener=None) -> tuple[Path, Path]:
    root = folder or cache_dir()
    root.mkdir(parents=True, exist_ok=True)
    model = root / "kokoro-v1.0.onnx"
    voices = root / "voices-v1.0.bin"
    if not model.exists():
        _download(KOKORO_MODEL_URL, model, opener)
    if not voices.exists():
        _download(KOKORO_VOICES_URL, voices, opener)
    return model, voices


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
    model, voices = ensure_kokoro_files(folder, opener)
    factory = engine_cls
    if factory is None:
        from kokoro_onnx import Kokoro as factory  # type: ignore
    engine = factory(str(model), str(voices))
    samples, rate = engine.create(spoken, voice=voice or "am_michael", speed=1.0, lang="en-us")
    return pcm_to_wav(samples, int(rate) or 24000)


def transcribe_faster_whisper(pcm, sample_rate: int = 16000, model_size: str = "tiny.en", model_cls=None) -> str:
    """pcm is float32 samples at 16 kHz. faster-whisper reads that array. PyAV is not used."""

    if int(sample_rate) != 16000:
        raise ValueError("faster-whisper expects 16 kHz audio")
    factory = model_cls
    if factory is None:
        from faster_whisper import WhisperModel as factory  # type: ignore
    model = factory(model_size, device="cpu", compute_type="int8")
    segments, _info = model.transcribe(pcm, language="en")
    return " ".join(str(getattr(segment, "text", segment)).strip() for segment in segments).strip()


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
            "User-Agent": "Jerry/0.1 (voice; +https://github.com/jerry-assistant/jerry-assistant)",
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

    def url(self) -> str:
        return f"{GEMINI_LIVE_URL}?key={self.api_key}"

    def setup_message(self) -> dict:
        return {
            "setup": {
                "model": self.model,
                "generationConfig": {"responseModalities": ["AUDIO"]},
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

    def barge_in(self) -> None:
        self.playing = False
        self._send({"realtimeInput": {"activityStart": {}}})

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
