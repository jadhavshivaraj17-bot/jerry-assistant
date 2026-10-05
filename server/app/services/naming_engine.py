"""Weighted name suggestions. There is no single default name."""

from __future__ import annotations

import random
from dataclasses import replace

from app.services.name_catalog import NameCatalog, load_catalog
from app.services.name_text import NameRules, load_name_rules
from app.services.safety_filter import NameVerdict, SafetyFilter


class NamingEngine:
    def __init__(
        self,
        catalog: NameCatalog | None = None,
        rules: NameRules | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.catalog = catalog or load_catalog()
        self.rules = rules or load_name_rules()
        self.filter = SafetyFilter(self.catalog, self.rules)
        self.rng = rng or random.Random()

    def parse_personalities(self, value: list[str] | str | None) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            texts = [value]
        else:
            texts = [str(item) for item in value]
        known = sorted(self.catalog.personalities, key=len, reverse=True)
        found: list[str] = []
        for text in texts:
            found.extend(_scan_personalities(text, known))
        if not self.catalog.combinations_allowed:
            return found[:1]
        return found

    def locale_names(self, locale: str | None) -> tuple[str, ...]:
        if not locale:
            return ()
        overlays = self.catalog.locale_overlays
        exact = overlays.get(locale)
        if exact:
            return exact
        language = locale.split("-")[0]
        return overlays.get(language, ())

    def weight_map(
        self,
        personalities: list[str] | str | None,
        locale: str | None,
        excluded: set[str],
    ) -> dict[str, int]:
        weights: dict[str, int] = {name: 1 for name in self.catalog.pool}
        for name in self.locale_names(locale):
            weights[name] = weights.get(name, 0) + self.catalog.locale_bonus
        for personality in self.parse_personalities(personalities):
            for name, weight in self.catalog.affinity.get(personality, {}).items():
                weights[name] = weights.get(name, 1) + int(weight)
        kept: dict[str, int] = {}
        for name, weight in weights.items():
            if name.casefold() in excluded:
                continue
            verdict = self.filter.judge(name)
            if not verdict.ok or verdict.name is None:
                continue
            kept[verdict.name] = max(int(weight), 1)
        return kept

    def suggest_many(
        self,
        *,
        personalities: list[str] | str | None = None,
        locale: str | None = None,
        rejected: list[str] | None = None,
        previous: str | None = None,
        current: str | None = None,
        count: int = 1,
    ) -> list[str]:
        excluded = {_casefold(name) for name in (rejected or []) if name}
        if current:
            excluded.add(_casefold(current))
        if previous:
            excluded.add(_casefold(previous))
        chosen: list[str] = []
        target = max(1, min(int(count), 5))
        for _ in range(target):
            weights = self.weight_map(personalities, locale, excluded)
            if not weights:
                break
            name = _pick(self.rng, weights)
            chosen.append(name)
            excluded.add(name.casefold())
        return chosen

    def suggest(
        self,
        *,
        personalities: list[str] | str | None = None,
        locale: str | None = None,
        rejected: list[str] | None = None,
        previous: str | None = None,
        current: str | None = None,
    ) -> str | None:
        names = self.suggest_many(
            personalities=personalities,
            locale=locale,
            rejected=rejected,
            previous=previous,
            current=current,
            count=1,
        )
        return names[0] if names else None

    def evaluate(
        self,
        raw: str,
        *,
        personalities: list[str] | str | None = None,
        locale: str | None = None,
        rejected: list[str] | None = None,
        current: str | None = None,
    ) -> NameVerdict:
        verdict = self.filter.judge(raw)
        if verdict.ok:
            return verdict
        alternatives = tuple(
            self.suggest_many(
                personalities=personalities,
                locale=locale,
                rejected=[*(rejected or []), raw, verdict.name or ""],
                current=current,
                count=3,
            )
        )
        message = verdict.message
        if alternatives:
            message = f"{message} I can be {_english_list(alternatives)} instead."
        return replace(verdict, message=message, alternatives=alternatives)


def _casefold(name: str) -> str:
    return name.casefold()


def _pick(rng: random.Random, weights: dict[str, int]) -> str:
    names = sorted(weights)
    total = sum(weights[name] for name in names)
    cursor = rng.randrange(total)
    walked = 0
    for name in names:
        walked += weights[name]
        if cursor < walked:
            return name
    return names[-1]


def _english_list(names: tuple[str, ...] | list[str]) -> str:
    items = list(names)
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} or {items[1]}"
    return ", ".join(items[:-1]) + f", or {items[-1]}"


def _scan_personalities(text: str, known_longest_first: list[str]) -> list[str]:
    remaining = text.casefold().strip()
    found: list[str] = []
    while remaining:
        matched = False
        for name in known_longest_first:
            token = name.casefold()
            boundary = len(remaining) == len(token) or (
                remaining.startswith(token) and remaining[len(token)] in " ,/+-"
            )
            if remaining.startswith(token) and boundary:
                found.append(name)
                remaining = remaining[len(token):].lstrip(" ,/+-")
                matched = True
                break
        if matched:
            continue
        parts = remaining.split(None, 1)
        remaining = parts[1] if len(parts) > 1 else ""
    return found
