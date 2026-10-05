"""Versioned name pool, weights, blocklist, and locale overlays."""

from __future__ import annotations

from dataclasses import dataclass

from app.config_loader import load_json
from app.services.name_text import load_name_rules, normalize_display_name


@dataclass(frozen=True)
class NameCatalog:
    pool_version: int
    pool: tuple[str, ...]
    blocklist_version: int
    blocklist_enforced: bool
    blocked: dict[str, tuple[str, ...]]
    personality_version: int
    personalities: tuple[str, ...]
    combinations_allowed: bool
    affinity: dict[str, dict[str, int]]
    validation_version: int
    locales_version: int
    locale_bonus: int
    locale_overlays: dict[str, tuple[str, ...]]

    def versions(self) -> dict[str, int]:
        return {
            "pool": self.pool_version,
            "blocklist": self.blocklist_version,
            "personality_map": self.personality_version,
            "validation": self.validation_version,
            "locales": self.locales_version,
        }


def load_catalog() -> NameCatalog:
    pool_doc = load_json("config/names/pool.json")
    block_doc = load_json("config/names/blocklist.json")
    personality_doc = load_json("config/names/personality_map.json")
    validation_doc = load_json("config/names/validation.json")
    locale_doc = load_json("config/names/locales.json")
    rules = load_name_rules()

    pool = tuple(normalize_display_name(name, rules) for name in pool_doc["names"])
    if len(set(name.casefold() for name in pool)) != len(pool):
        raise ValueError("Name pool has a case-insensitive duplicate.")

    blocked = {
        "trademark_confusing": tuple(block_doc.get("trademark_confusing") or ()),
        "offensive": tuple(block_doc.get("offensive") or ()),
        "culturally_insensitive": tuple(block_doc.get("culturally_insensitive") or ()),
        "real_person_impersonation": tuple(
            (block_doc.get("real_person_impersonation") or {}).get("exact_names") or ()
        ),
    }
    overlays = {
        str(locale): tuple(normalize_display_name(name, rules) for name in names)
        for locale, names in (locale_doc.get("overlays") or {}).items()
    }
    affinity = {
        str(personality): {str(name): int(weight) for name, weight in weights.items()}
        for personality, weights in (personality_doc.get("affinity") or {}).items()
    }
    known = set(name.casefold() for name in pool)
    for names in overlays.values():
        known.update(name.casefold() for name in names)
    for personality, weights in affinity.items():
        for name in weights:
            if name.casefold() not in known:
                raise ValueError(f"Affinity name {name} for {personality} is not in a pool.")

    return NameCatalog(
        pool_version=int(pool_doc["version"]),
        pool=pool,
        blocklist_version=int(block_doc["version"]),
        blocklist_enforced=bool(block_doc.get("enforced", True)),
        blocked=blocked,
        personality_version=int(personality_doc["version"]),
        personalities=tuple(personality_doc.get("personalities") or ()),
        combinations_allowed=bool(personality_doc.get("combinations_allowed", True)),
        affinity=affinity,
        validation_version=int(validation_doc["version"]),
        locales_version=int(locale_doc["version"]),
        locale_bonus=int(locale_doc.get("bonus") or 3),
        locale_overlays=overlays,
    )
