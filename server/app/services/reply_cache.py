"""Common spoken replies kept ready for Kokoro. No paid voice."""

from __future__ import annotations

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
        audio = synth(text)
        if not audio:
            return None
        _READY[text] = audio
    return _READY[text]


def clear_cache() -> None:
    _READY.clear()
