"""Confirmed calendar create or move. Invite mail is never sent unless separately confirmed."""

from __future__ import annotations

WRITE_SCOPES = (
    "https://www.googleapis.com/auth/calendar.events",
    "https://graph.microsoft.com/Calendars.ReadWrite",
)
MAIL_SCOPES = (
    "https://www.googleapis.com/auth/gmail.compose",
    "https://graph.microsoft.com/Mail.ReadWrite",
)


def plan_write(*, action: str, title: str, confirmed: bool, write_scope: bool, send_invite: bool = False, invite_confirmed: bool = False) -> dict:
    if action not in {"create", "move"}:
        return {"ok": False, "written": False, "sent": False, "speech": "I can create or move a meeting."}
    if not confirmed:
        return {"ok": False, "written": False, "sent": False, "needs_confirmation": True, "speech": f"Confirm before I {action} {title}."}
    if not write_scope:
        return {"ok": False, "written": False, "sent": False, "speech": "Calendar write is off. Nothing was changed."}
    if send_invite and not invite_confirmed:
        return {
            "ok": False,
            "written": False,
            "sent": False,
            "needs_confirmation": True,
            "speech": "Confirm before any invite mail is sent. The meeting was not changed.",
        }
    return {
        "ok": True,
        "written": True,
        "sent": bool(send_invite and invite_confirmed),
        "send_updates": "all" if send_invite and invite_confirmed else "none",
        "speech": f"{title} is ready to {action}. Invite mail was not sent." if not (send_invite and invite_confirmed) else f"{title} was updated and the invite was confirmed.",
        "scopes": list(WRITE_SCOPES),
    }


def write_event(*, provider: str, action: str, title: str, confirmed: bool, write_scope: bool, token: str, poster, send_invite: bool = False, invite_confirmed: bool = False) -> dict:
    """Write through the official calendar API. The token is not returned."""

    plan = plan_write(
        action=action,
        title=title,
        confirmed=confirmed,
        write_scope=write_scope,
        send_invite=send_invite,
        invite_confirmed=invite_confirmed,
    )
    if not plan.get("ok") or not token:
        plan["written"] = False if not token and plan.get("ok") else plan.get("written", False)
        if plan.get("ok") and not token:
            plan["ok"] = False
            plan["speech"] = "Calendar write is allowed, but no calendar token is connected."
        return plan
    if provider == "gmail":
        url = "https://www.googleapis.com/calendar/v3/calendars/primary/events?sendUpdates=" + plan["send_updates"]
    else:
        url = "https://graph.microsoft.com/v1.0/me/events"
    poster("POST" if action == "create" else "PATCH", url, {"summary": title, "subject": title})
    plan["provider"] = provider
    return plan
