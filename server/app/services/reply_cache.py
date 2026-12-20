"""Common spoken replies kept ready for Kokoro. No paid voice."""

from __future__ import annotations

import os
from pathlib import Path

COMMON = (
    "Hi sir, how are you? What can I do for you?",
    "Done.",
    "I will not send it.",
    "Please confirm.",
)

_READY: dict[str, bytes] = {}


def cached_reply(text: str, synth) -> bytes | None:
    if text not in COMMON:
        return None
    if text not in _READY:
        stored = _cache_file(text)
        if stored.is_file():
            _READY[text] = stored.read_bytes()
        else:
            audio = synth(text)
            if not audio:
                return None
            _READY[text] = audio
            try:
                stored.parent.mkdir(parents=True, exist_ok=True)
                stored.write_bytes(audio)
            except OSError:
                pass
    return _READY[text]


def _cache_file(text: str) -> Path:
    root = Path(os.environ.get("JERRY_DATA_DIR") or ".jerry") / "reply-cache"
    safe = "".join(ch if ch.isalnum() else "_" for ch in text)[:48]
    return root / f"{safe}.wav"


def clear_cache() -> None:
    _READY.clear()
    root = Path(os.environ.get("JERRY_DATA_DIR") or ".jerry") / "reply-cache"
    if root.is_dir():
        for item in root.glob("*.wav"):
            item.unlink()
