"""Listen-and-suggest notes. Suggestions stay on screen and are never sent."""

from __future__ import annotations


def suggest(transcript: str) -> dict:
    text = (transcript or "").strip()
    hints = []
    lower = text.lower()
    if "deadline" in lower or "due" in lower:
        hints.append("A date was mentioned. Confirm it before anything is scheduled.")
    if "send" in lower or "email" in lower:
        hints.append("A message was mentioned. Jerry can draft it. Nothing is sent.")
    if not hints:
        hints.append("No action suggested.")
    return {"hints": hints, "sent": False, "posted": False}
