from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from app.config_loader import load_json
from app.errors import IdentityError

_URL = re.compile(r"(https?://|www\.)", re.IGNORECASE)


@dataclass(frozen=True)
class NameRules:
    min_length: int
    max_length: int
    reject_urls: bool
    extra_chars: str


def load_name_rules() -> NameRules:
    data = load_json("config/names/validation.json")
    return NameRules(
        min_length=int(data["min_length"]),
        max_length=int(data["max_length"]),
        reject_urls=bool(data["reject_urls"]),
        extra_chars=str(data["allowed_extra_chars"]),
    )


def derive_wake_phrase(display_name: str) -> str:
    return f"Hey {display_name}"


def normalize_display_name(raw: str, rules: NameRules | None = None) -> str:
    """NFC, trim, and the structural rules from config/names/validation.json.

    The safety blocklist is applied by the naming engine after this returns.
    """
    rules = rules or load_name_rules()
    if raw is None:
        raise IdentityError("invalid_name", "A name is required.", detail="length")
    name = unicodedata.normalize("NFC", str(raw)).strip()
    if len(name) >= 2 and name[0] in "\"'“”‘" and name[-1] in "\"'“”’":
        name = name[1:-1].strip()
    name = unicodedata.normalize("NFC", re.sub(r"\s+", " ", name))
    if rules.reject_urls and _URL.search(name):
        raise IdentityError("invalid_name", "Names cannot be URLs.", detail="url")
    if not (rules.min_length <= len(name) <= rules.max_length):
        raise IdentityError(
            "invalid_name",
            f"Names must be {rules.min_length}–{rules.max_length} characters.",
            detail="length",
        )
    for ch in name:
        if ch in rules.extra_chars or ch == " ":
            continue
        category = unicodedata.category(ch)
        if category.startswith("L") or category.startswith("M"):
            continue
        raise IdentityError(
            "invalid_name",
            "Names can use letters, spaces, apostrophes, and hyphens.",
            detail="characters",
        )
    return name
