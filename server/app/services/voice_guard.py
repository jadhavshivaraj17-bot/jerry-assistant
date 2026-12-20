"""Local voice check before a risky yes. This is not a cloud speaker model."""

from __future__ import annotations

import json
import math
import os
from pathlib import Path

_PENDING = False


def voice_print(samples: list[float]) -> dict:
    if not samples:
        return {"energy": 0.0, "crossings": 0}
    energy = math.sqrt(sum(value * value for value in samples) / len(samples))
    crossings = 0
    for left, right in zip(samples, samples[1:]):
        if (left >= 0) != (right >= 0):
            crossings += 1
    return {"energy": round(energy, 6), "crossings": crossings}


def same_voice(enrolled: dict, heard: dict, *, energy_tol: float = 0.08, crossing_tol: int = 40) -> bool:
    if not enrolled or not heard:
        return False
    if abs(float(enrolled.get("energy") or 0) - float(heard.get("energy") or 0)) > energy_tol:
        return False
    return abs(int(enrolled.get("crossings") or 0) - int(heard.get("crossings") or 0)) <= crossing_tol


def accept_risky_yes(said: str, *, enrolled: dict | None, heard: dict | None) -> dict:
    """A spoken yes for delete, buy, or install needs the enrolled voice. Mail is never sent."""

    text = (said or "").strip().lower()
    if text not in {"yes", "yes do it", "confirm"}:
        return {"ok": False, "speech": "I need a yes.", "sent": False}
    if enrolled is None:
        return {"ok": False, "speech": "Voice ID is not enrolled. Nothing was done.", "sent": False}
    if not same_voice(enrolled, heard or {}):
        return {"ok": False, "speech": "That voice did not match. Nothing was done.", "sent": False}
    return {"ok": True, "speech": "Confirmed.", "sent": False}


def _enroll_path() -> Path:
    root = Path(os.environ.get("JERRY_DATA_DIR") or ".jerry")
    root.mkdir(parents=True, exist_ok=True)
    return root / "voice-id.json"


def enroll_samples(samples: list[float]) -> dict:
    printed = voice_print(samples)
    _enroll_path().write_text(json.dumps(printed), encoding="utf-8")
    return printed


def load_enrollment() -> dict | None:
    path = Path(os.environ.get("JERRY_DATA_DIR") or ".jerry") / "voice-id.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def set_pending_risky(pending: bool) -> None:
    global _PENDING
    _PENDING = pending


def pending_risky() -> bool:
    return _PENDING


def accept_live_yes(said: str, wav: bytes) -> dict:
    """A spoken yes on the live microphone is accepted only for the enrolled voice when a risky action is waiting."""

    if not _PENDING:
        return {"ok": True, "speech": "", "sent": False, "checked": False}
    samples = _wav_samples(wav)
    heard = voice_print(samples)
    result = accept_risky_yes(said, enrolled=load_enrollment(), heard=heard)
    result["checked"] = True
    if result["ok"]:
        set_pending_risky(False)
    return result


def _wav_samples(wav: bytes) -> list[float]:
    if len(wav) < 46 or wav[:4] != b"RIFF":
        return []
    import struct

    pcm = wav[44:]
    values = []
    for index in range(0, len(pcm) - 1, 2):
        sample = struct.unpack_from("<h", pcm, index)[0]
        values.append(sample / 32768.0)
    return values
