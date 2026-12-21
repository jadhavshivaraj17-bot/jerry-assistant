"""Zoom and Teams attendance. Listen and suggest unless a meeting opts in."""

from __future__ import annotations

import re

from app.services.fraud import financial_refusal

FALLBACK = "We will come back to you shortly after analysing this issue or risk."
_SECRET = re.compile(r"(?i)\b(password|passcode|otp|one-time code|cvv|cvc)\b")
_ZOOM = re.compile(r"(?:/j/|confno=)(\d+)")


class MeetingBook:
    def __init__(self) -> None:
        self.history: dict[str, list[dict]] = {}

    def parse_link(self, raw: str) -> dict | None:
        url = raw.strip()
        lower = url.lower()
        if "zoom.us" in lower or lower.startswith("zoommtg:"):
            found = _ZOOM.search(url)
            meeting_id = found.group(1) if found else ""
            web = f"https://zoom.us/wc/join/{meeting_id}" if meeting_id else url
            return {"platform": "zoom", "join_url": url, "web_url": web, "mode": "listen"}
        if "teams.microsoft.com" in lower or "teams.live.com" in lower:
            return {"platform": "teams", "join_url": url, "web_url": url, "mode": "listen"}
        return None

    def remember(self, project: str, platform: str, lines: list[str], notes: str = "") -> None:
        self.history.setdefault(project, []).append(
            {"project": project, "platform": platform, "lines": list(lines), "notes": notes}
        )

    def project_history(self, project: str) -> list[dict]:
        return list(self.history.get(project, []))

    def draft(self, *, project: str, question: str, rules: list[str], live_replies: bool = False) -> dict:
        if financial_refusal(question) or _SECRET.search(question):
            return {"text": FALLBACK, "needs_confirmation": True, "unsure": True, "refused": True}
        grounded = []
        for note in self.project_history(project):
            blob = "\n".join(note["lines"]) + "\n" + note.get("notes", "")
            if _shares(question, blob):
                grounded.append(note)
        if not grounded and not rules:
            return {
                "text": FALLBACK,
                "needs_confirmation": not live_replies,
                "unsure": True,
                "refused": False,
            }
        bits = []
        if rules:
            bits.append("Rules: " + "; ".join(rules) + ".")
        for note in grounded:
            bits.append(note["notes"] or "\n".join(note["lines"]))
        text = " ".join(bit for bit in bits if bit.strip())
        return {
            "text": text or FALLBACK,
            "needs_confirmation": not live_replies,
            "unsure": not text,
            "refused": False,
        }


def _shares(question: str, source: str) -> bool:
    words = [word for word in re.split(r"[^a-z0-9]+", question.lower()) if len(word) > 3]
    hay = source.lower()
    return any(word in hay for word in words)
