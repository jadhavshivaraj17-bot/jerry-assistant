"""Blocklist check. Matching is exact after Unicode normalization, not a substring."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

from app.errors import IdentityError
from app.services.name_catalog import NameCatalog
from app.services.name_text import NameRules, normalize_display_name


@dataclass(frozen=True)
class NameVerdict:
    ok: bool
    name: str | None
    reason: str | None
    category: str | None
    message: str
    alternatives: tuple[str, ...] = ()

    def as_dict(self) -> dict:
        return {
            "ok": self.ok,
            "normalized": self.name,
            "reason": self.reason,
            "category": self.category,
            "message": self.message,
            "alternatives": list(self.alternatives),
        }


class SafetyFilter:
    def __init__(self, catalog: NameCatalog, rules: NameRules) -> None:
        self.rules = rules
        self._by_compact: dict[str, tuple[str, str]] = {}
        if not catalog.blocklist_enforced:
            return
        for category, names in catalog.blocked.items():
            for raw in names:
                try:
                    canonical = normalize_display_name(raw, rules)
                except IdentityError:
                    canonical = unicodedata.normalize("NFC", str(raw)).strip()
                self._by_compact[_compact(canonical)] = (category, canonical)

    def judge(self, raw: str) -> NameVerdict:
        try:
            normalized = normalize_display_name(raw, self.rules)
        except IdentityError as exc:
            return NameVerdict(
                ok=False,
                name=None,
                reason="invalid_name",
                category=exc.detail,
                message=_shape_message(exc, self.rules),
            )
        hit = self._by_compact.get(_compact(normalized))
        if hit is None:
            return NameVerdict(ok=True, name=normalized, reason=None, category=None, message="")
        category, canonical = hit
        return NameVerdict(
            ok=False,
            name=None,
            reason="blocked_name",
            category=category,
            message=_blocked_lead(category, normalized or canonical),
        )


def _compact(name: str) -> str:
    folded = unicodedata.normalize("NFC", name).casefold()
    return "".join(
        ch
        for ch in folded
        if unicodedata.category(ch).startswith("L") or unicodedata.category(ch).startswith("M")
    )


def _shape_message(exc: IdentityError, rules: NameRules) -> str:
    if exc.detail == "url":
        return "Names can't be links."
    if exc.detail == "length":
        return f"Names need to be {rules.min_length}–{rules.max_length} characters."
    return "Names can use letters, spaces, apostrophes, and hyphens. No emoji or symbols."


def _blocked_lead(category: str, name: str) -> str:
    if category == "trademark_confusing":
        return f"{name} is too close to another product's name."
    if category == "offensive":
        return f"I won't use {name}."
    if category == "culturally_insensitive":
        return f"{name} isn't a respectful name for me."
    if category == "real_person_impersonation":
        return f"I can't pretend to be {name}."
    return f"I can't use {name}."
