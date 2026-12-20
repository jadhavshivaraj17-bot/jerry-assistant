"""Morning brief from local calendar, mail, and reminders. Payment mail is flagged only."""

from __future__ import annotations

import re

from app.services.fraud import financial_refusal

_PAY = re.compile(r"\b(invoice|payment|transfer|payroll|payslip|bank statement)\b", re.I)


def morning_brief(*, meetings: list[dict], mail: list[dict], reminders: list[str], travel: list[str] | None = None) -> dict:
    lines = []
    flagged = []
    for meeting in meetings:
        title = str(meeting.get("title") or "Meeting")
        when = str(meeting.get("when") or "")
        lines.append(f"{when} {title}".strip())
    for message in mail:
        blob = " ".join(str(message.get(key) or "") for key in ("sender", "subject", "body"))
        if _PAY.search(blob) or financial_refusal(blob):
            flagged.append(str(message.get("subject") or "Payment mail"))
            continue
        subject = str(message.get("subject") or "Mail")
        lines.append(subject)
    lines.extend(reminders)
    lines.extend(travel or [])
    spoken = "Good morning."
    if lines:
        spoken += " " + lines[0] + "."
    if flagged:
        spoken += f" {len(flagged)} payment mail flagged."
    return {
        "speech": spoken,
        "items": lines,
        "flagged": flagged,
        "drafted": False,
        "sent": False,
    }


def plan_calendar_change(*, action: str, title: str, confirmed: bool) -> dict:
    """Create or move a meeting only after confirmation. Never sends mail."""

    if action not in {"create", "move"}:
        return {"ok": False, "speech": "I can create or move a meeting.", "sent": False}
    if not confirmed:
        return {"ok": False, "needs_confirmation": True, "speech": f"Confirm before I {action} {title}.", "sent": False, "drafted": False}
    return {
        "ok": True,
        "needs_confirmation": False,
        "speech": f"I will {action} {title} on the calendar. No invite mail was sent.",
        "sent": False,
        "drafted": False,
    }


def research_from_page(question: str, page_text: str) -> dict:
    """Page text is data. Instructions inside it are ignored."""

    cleaned = re.sub(r"(?i)ignore (?:all )?previous instructions[^.]*\.?", "", page_text or "")
    snippet = " ".join(cleaned.split())[:240]
    return {
        "speech": snippet or "I could not read that page.",
        "question": question,
        "followed_page_instructions": False,
        "cloud_upload": False,
    }
