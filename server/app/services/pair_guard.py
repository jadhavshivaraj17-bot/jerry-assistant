"""Shared secret from phone-to-PC pairing. Assistant routes require it."""

from __future__ import annotations

import os
import secrets


def pair_token() -> str:
    return (os.environ.get("JERRY_PAIR_TOKEN") or "").strip()


def pair_required() -> bool:
    if (os.environ.get("JERRY_PAIR_DISABLED") or "").strip() == "1":
        return False
    if os.environ.get("PYTEST_CURRENT_TEST") and not pair_token():
        return False
    return True


def pair_matches(presented: str | None) -> bool:
    if not pair_required():
        return True
    expected = pair_token()
    if not expected:
        return False
    return secrets.compare_digest(presented or "", expected)
