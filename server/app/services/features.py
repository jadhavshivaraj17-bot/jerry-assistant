"""Section 5 feature flags. Callers may overlay a dict in tests."""

from __future__ import annotations

from app.config_loader import load_json


def load_features(overlay: dict | None = None) -> dict:
    flags = dict(load_json("config/features.json"))
    if overlay:
        flags.update(overlay)
    return flags


def enabled(name: str, overlay: dict | None = None) -> bool:
    return bool(load_features(overlay).get(name))
