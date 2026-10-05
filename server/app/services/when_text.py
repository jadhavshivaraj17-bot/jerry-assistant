"""Natural-language times in the person's timezone. Stored instants are UTC."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

_RELATIVE = re.compile(r"^in\s+(\d+)\s+(minute|minutes|hour|hours)$", re.IGNORECASE)
_CLOCK = re.compile(
    r"^(?:(?P<day>today|tomorrow|next\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))\s+)?at\s+(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?\s*(?P<ampm>am|pm)?$",
    re.IGNORECASE,
)
_WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}
_OFFSET = re.compile(r"^([+-])(\d{2}):(\d{2})$")


class WhenError(ValueError):
    pass


def parse_when(text: str, *, now: datetime, zone: str) -> datetime:
    """Return a naive UTC datetime. `now` is naive UTC."""
    raw = " ".join((text or "").strip().split())
    if not raw:
        raise WhenError("Say when, like tomorrow at 8 or in 2 hours.")
    if len(raw) > 80:
        raise WhenError("That time is too long.")
    tz = _zone(zone)
    local_now = now.replace(tzinfo=timezone.utc).astimezone(tz)
    if "T" in raw or re.match(r"^\d{4}-\d{2}-\d{2}", raw):
        return _iso(raw, tz)
    relative = _RELATIVE.match(raw)
    if relative:
        amount = int(relative.group(1))
        if amount <= 0:
            raise WhenError("Say a time in the future.")
        unit = relative.group(2).lower()
        delta = timedelta(hours=amount) if unit.startswith("hour") else timedelta(minutes=amount)
        return (local_now + delta).astimezone(timezone.utc).replace(tzinfo=None)
    clock = _CLOCK.match(raw)
    if clock is None:
        raise WhenError("Say it like tomorrow at 8, at 7:30am, or in 2 hours.")
    hour = int(clock.group("hour"))
    minute = int(clock.group("minute") or 0)
    ampm = (clock.group("ampm") or "").lower()
    if ampm:
        if hour < 1 or hour > 12:
            raise WhenError("Use an hour from 1 to 12 with am or pm.")
        hour = hour % 12
        if ampm == "pm":
            hour += 12
    elif hour > 23:
        raise WhenError("Use an hour that exists.")
    if minute > 59:
        raise WhenError("Use a minute from 0 to 59.")
    day = (clock.group("day") or "").lower()
    local = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if day == "tomorrow":
        local = local + timedelta(days=1)
    elif day.startswith("next "):
        wanted = _WEEKDAYS[day.split()[-1]]
        ahead = (wanted - local_now.weekday()) % 7
        if ahead == 0:
            ahead = 7
        local = local + timedelta(days=ahead)
    elif day == "today":
        if local <= local_now:
            raise WhenError("That time already passed.")
    elif local <= local_now:
        local = local + timedelta(days=1)
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def local_date(instant: datetime, zone: str) -> datetime:
    """Naive local datetime for a naive UTC instant."""
    return instant.replace(tzinfo=timezone.utc).astimezone(_zone(zone)).replace(tzinfo=None)


def _iso(raw: str, tz) -> datetime:
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise WhenError("That clock time is not one I can use.") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=tz)
    return parsed.astimezone(timezone.utc).replace(tzinfo=None)


def _zone(name: str):
    label = (name or "UTC").strip() or "UTC"
    offset = _OFFSET.match(label)
    if offset:
        sign = 1 if offset.group(1) == "+" else -1
        return timezone(sign * timedelta(hours=int(offset.group(2)), minutes=int(offset.group(3))))
    try:
        return ZoneInfo(label)
    except Exception as exc:
        raise WhenError("Use a timezone like Asia/Kolkata or an offset like +05:30.") from exc
