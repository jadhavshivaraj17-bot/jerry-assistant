"""Reminders, alarms, and calendar events stored on the account.

A row created on the phone is the same row the laptop lists. The device
calendar is not read here; the client asks before it touches that.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime

from sqlalchemy.orm import Session

from app.config_loader import load_json
from app.errors import IdentityError
from app.models import AssistantProfile, CalendarEvent, ScheduleItem
from app.services.briefing import briefing_line
from app.services.identity_service import IdentityService
from app.services.when_text import WhenError, local_date, parse_when

_KINDS = {"reminder", "alarm"}


class ScheduleService:
    def __init__(self, identity: IdentityService) -> None:
        self.identity = identity
        self.config = load_json("config/schedule.json")

    def list_items(self, session: Session, *, user_id: str) -> dict:
        profile = self.identity.get_profile(session, user_id=user_id)
        rows = (
            session.query(ScheduleItem)
            .filter(ScheduleItem.user_id == user_id, ScheduleItem.status != "cancelled")
            .order_by(ScheduleItem.due_at.asc(), ScheduleItem.id.asc())
            .all()
        )
        return {"assistant_id": profile.assistant_id, "items": [_item_view(row) for row in rows]}

    def create_item(
        self,
        session: Session,
        *,
        user_id: str,
        now: datetime,
        kind: str,
        title: str,
        when: str,
        timezone: str,
        notes: str | None = None,
        important: bool = True,
        device_id: str | None = None,
    ) -> dict:
        profile = self.identity.get_profile(session, user_id=user_id)
        item = ScheduleItem(
            id=str(uuid.uuid4()),
            user_id=user_id,
            assistant_id=profile.assistant_id,
            kind=_kind(kind),
            title=_title(title, self.config),
            notes=_notes(notes),
            when_text=_when_text(when, self.config),
            due_at=_due(when, now=now, zone=timezone),
            timezone=_zone_name(timezone),
            status="scheduled",
            important=bool(important),
            source_device_id=device_id,
            version=1,
            created_at=now,
            updated_at=now,
        )
        session.add(item)
        session.flush()
        return _item_view(item)

    def update_item(
        self,
        session: Session,
        *,
        user_id: str,
        item_id: str,
        now: datetime,
        title: str | None = None,
        when: str | None = None,
        timezone: str | None = None,
        notes: str | None = None,
        important: bool | None = None,
        status: str | None = None,
    ) -> dict:
        item = self._owned(session, user_id, item_id)
        if title is not None:
            item.title = _title(title, self.config)
        if when is not None:
            zone = timezone or item.timezone
            item.when_text = _when_text(when, self.config)
            item.due_at = _due(when, now=now, zone=zone)
            item.timezone = _zone_name(zone)
        elif timezone is not None:
            item.timezone = _zone_name(timezone)
        if notes is not None:
            item.notes = _notes(notes)
        if important is not None:
            item.important = bool(important)
        if status is not None:
            if status not in {"scheduled", "done"}:
                raise IdentityError("invalid_action", "Mark it scheduled or done.")
            item.status = status
        item.version += 1
        item.updated_at = now
        session.flush()
        return _item_view(item)

    def delete_item(self, session: Session, *, user_id: str, item_id: str) -> dict:
        item = self._owned(session, user_id, item_id)
        session.delete(item)
        session.flush()
        return {"deleted": True, "id": item_id}

    def list_events(self, session: Session, *, user_id: str) -> dict:
        profile = self.identity.get_profile(session, user_id=user_id)
        rows = (
            session.query(CalendarEvent)
            .filter(CalendarEvent.user_id == user_id)
            .order_by(CalendarEvent.starts_at.asc(), CalendarEvent.id.asc())
            .all()
        )
        return {"assistant_id": profile.assistant_id, "events": [_event_view(row) for row in rows]}

    def add_event(
        self,
        session: Session,
        *,
        user_id: str,
        now: datetime,
        title: str,
        when: str,
        timezone: str,
        device_id: str | None = None,
    ) -> dict:
        profile = self.identity.get_profile(session, user_id=user_id)
        event = CalendarEvent(
            id=str(uuid.uuid4()),
            user_id=user_id,
            assistant_id=profile.assistant_id,
            title=_title(title, self.config),
            when_text=_when_text(when, self.config),
            starts_at=_due(when, now=now, zone=timezone),
            timezone=_zone_name(timezone),
            source_device_id=device_id,
            created_at=now,
            updated_at=now,
        )
        session.add(event)
        session.flush()
        return _event_view(event)

    def briefing(self, session: Session, *, user_id: str, now: datetime, timezone: str) -> dict:
        profile = self.identity.get_profile(session, user_id=user_id)
        zone = _zone_name(timezone)
        today = local_date(now, zone).date()
        titles: list[str] = []
        for row in (
            session.query(ScheduleItem)
            .filter(ScheduleItem.user_id == user_id, ScheduleItem.status == "scheduled", ScheduleItem.important.is_(True))
            .order_by(ScheduleItem.due_at.asc())
            .all()
        ):
            if local_date(row.due_at, row.timezone).date() == today:
                titles.append(row.title)
        for row in session.query(CalendarEvent).filter(CalendarEvent.user_id == user_id).order_by(CalendarEvent.starts_at.asc()).all():
            if local_date(row.starts_at, row.timezone).date() == today:
                titles.append(row.title)
        hour = local_date(now, zone).hour
        speech = briefing_line(
            user_name=profile.user_display_name,
            count=len(titles),
            titles=titles,
            formality=profile.formality,
            humor=profile.humor_level,
            length=profile.response_length,
            tone=profile.tone,
            hour=hour,
        )
        preference = briefing_preference(profile)
        return {"speech": speech, "count": len(titles), "titles": titles, "timezone": zone, "briefing": preference}

    def briefing_choice(self, session: Session, *, user_id: str) -> dict:
        profile = self.identity.get_profile(session, user_id=user_id)
        return briefing_preference(profile)

    def set_briefing_choice(self, session: Session, *, user_id: str, spoken: bool, time: str | None, now: datetime) -> dict:
        profile = self.identity.get_profile(session, user_id=user_id)
        when = None
        if spoken:
            when = _clock_time(time)
        modes = dict(profile.modes or {})
        modes["briefing"] = {"spoken": bool(spoken), "time": when}
        profile.modes = modes
        profile.version += 1
        profile.updated_at = now
        session.flush()
        return briefing_preference(profile)

    def _owned(self, session: Session, user_id: str, item_id: str) -> ScheduleItem:
        item = session.get(ScheduleItem, item_id)
        if item is None or item.user_id != user_id:
            raise IdentityError("invalid_action", "That reminder is not on this account.")
        return item


def _due(when: str, *, now: datetime, zone: str) -> datetime:
    try:
        return parse_when(when, now=now, zone=zone or "UTC")
    except WhenError as exc:
        raise IdentityError("invalid_action", str(exc)) from exc


def _zone_name(zone: str) -> str:
    label = (zone or "UTC").strip() or "UTC"
    try:
        parse_when("in 1 minute", now=datetime(2026, 1, 1, 0, 0, 0), zone=label)
    except WhenError as exc:
        raise IdentityError("invalid_action", str(exc)) from exc
    return label


_CLOCK = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def briefing_preference(profile) -> dict:
    modes = profile.modes if isinstance(profile.modes, dict) else {}
    raw = modes.get("briefing") if isinstance(modes, dict) else None
    if not isinstance(raw, dict) or "spoken" not in raw:
        return {"asked": False, "spoken": False, "time": None}
    return {"asked": True, "spoken": bool(raw.get("spoken")), "time": raw.get("time")}


def _clock_time(raw: str | None) -> str:
    text = (raw or "").strip()
    if not _CLOCK.fullmatch(text):
        raise IdentityError("invalid_action", "Choose a time like 07:30.")
    return text


def _kind(kind: str) -> str:
    if kind not in _KINDS:
        raise IdentityError("invalid_action", "Choose a reminder or an alarm.")
    return kind


def _title(title: str, config: dict) -> str:
    text = " ".join((title or "").split())
    limit = int(config.get("title_max") or 120)
    if not text or len(text) > limit:
        raise IdentityError("invalid_action", "Give it a short title.")
    return text


def _notes(notes: str | None) -> str | None:
    if notes is None:
        return None
    text = str(notes).strip()
    if len(text) > 500:
        raise IdentityError("invalid_action", "Keep the note under 500 characters.")
    return text or None


def _when_text(when: str, config: dict) -> str:
    text = " ".join((when or "").split())
    if not text or len(text) > int(config.get("when_max") or 80):
        raise IdentityError("invalid_action", "Say when, like tomorrow at 8.")
    return text


def _item_view(row: ScheduleItem) -> dict:
    return {
        "id": row.id,
        "kind": row.kind,
        "title": row.title,
        "notes": row.notes,
        "when": row.when_text,
        "due_at": row.due_at.isoformat(timespec="seconds"),
        "timezone": row.timezone,
        "status": row.status,
        "important": row.important,
        "source_device_id": row.source_device_id,
        "version": row.version,
    }


def _event_view(row: CalendarEvent) -> dict:
    return {
        "id": row.id,
        "title": row.title,
        "when": row.when_text,
        "starts_at": row.starts_at.isoformat(timespec="seconds"),
        "timezone": row.timezone,
        "source_device_id": row.source_device_id,
    }


def profile_zone(profile: AssistantProfile, requested: str | None) -> str:
    return (requested or "UTC").strip() or "UTC"
