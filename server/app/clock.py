from __future__ import annotations

from datetime import datetime, timezone


def utcnow() -> datetime:
    """Naive UTC. Stored timestamps are UTC without a zone, which SQLite keeps stable."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
