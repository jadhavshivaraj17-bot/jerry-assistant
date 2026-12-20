"""Local voice check before a risky yes. This is not a cloud speaker model."""

from __future__ import annotations

import math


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
