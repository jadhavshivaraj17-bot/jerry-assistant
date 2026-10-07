"""Failed sign-in and pairing attempts. Eight failures in fifteen minutes lock the bucket."""

from __future__ import annotations

from datetime import datetime, timedelta

from app.errors import IdentityError

_WINDOW = timedelta(minutes=15)
_LIMIT = 8
_failures: dict[str, list[datetime]] = {}


def hit(bucket: str, now: datetime) -> None:
    rows = [stamp for stamp in _failures.get(bucket, []) if now - stamp < _WINDOW]
    if len(rows) >= _LIMIT:
        _failures[bucket] = rows
        raise IdentityError("not_authenticated", "Too many attempts. Wait and try again.")
    rows.append(now)
    _failures[bucket] = rows


def clear(bucket: str) -> None:
    _failures.pop(bucket, None)


def reset_all() -> None:
    _failures.clear()
