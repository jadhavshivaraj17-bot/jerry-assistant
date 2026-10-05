"""Wake phrase derivation and quality checks.

Hey <Name> is the default. <Name> alone is an option. A custom phrase is stored
only when it passes these checks, or the person accepts a warning.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from app.config_loader import load_json
from app.errors import IdentityError
from app.services.name_text import derive_wake_phrase

_URL = re.compile(r"(https?://|www\.)", re.IGNORECASE)


@dataclass(frozen=True)
class WakeVerdict:
    ok: bool
    phrase: str | None
    style: str | None
    risk: str
    blocked: bool
    warnings: tuple[dict, ...]
    message: str
    alternatives: tuple[str, ...]

    def as_dict(self) -> dict:
        return {
            "ok": self.ok,
            "phrase": self.phrase,
            "style": self.style,
            "risk": self.risk,
            "blocked": self.blocked,
            "warnings": [dict(item) for item in self.warnings],
            "message": self.message,
            "alternatives": list(self.alternatives),
        }


class WakePhraseService:
    def __init__(self) -> None:
        self.config = load_json("config/wake.json")
        self.common = {item.casefold() for item in self.config["common_words"]}
        self.other = list(self.config["other_assistant_wakes"])
        self.other_compact = {_compact(item) for item in self.other}

    def options(self, display_name: str) -> dict:
        hey = self.assess(derive_wake_phrase(display_name, "hey_name"), style="hey_name")
        bare = self.assess(derive_wake_phrase(display_name, "name_only"), style="name_only")
        recommended = "hey_name"
        if hey.risk == "high" and bare.risk != "high":
            recommended = "name_only"
        if bare.blocked and not hey.blocked:
            recommended = "hey_name"
        return {
            "recommended": recommended,
            "options": [hey.as_dict(), bare.as_dict()],
        }

    def assess(self, raw: str, *, style: str | None = None) -> WakeVerdict:
        try:
            phrase = _normalize_phrase(raw, self.config)
        except IdentityError as exc:
            return WakeVerdict(
                ok=False,
                phrase=None,
                style=style,
                risk="high",
                blocked=True,
                warnings=({"code": exc.detail or "invalid", "message": str(exc)},),
                message=str(exc),
                alternatives=(),
            )
        token = _distinctive(phrase)
        warnings: list[dict] = []
        blocked = False
        risk = "low"

        other_hit = _match_other(phrase, token, self.other, self.other_compact, float(self.config["block_similarity"]))
        if other_hit:
            blocked = True
            risk = "high"
            warnings.append(
                {
                    "code": "other_assistant",
                    "message": f"{phrase} belongs to another assistant. I won't use it.",
                }
            )
        elif token.casefold() in self.common or phrase.casefold() in self.common:
            blocked = True
            risk = "high"
            warnings.append(
                {
                    "code": "common_word",
                    "message": f"{phrase} sounds like an everyday word, so I'd wake up too often.",
                }
            )
        else:
            similar_common = _closest(token, self.common, float(self.config["similarity"]))
            letters = _letters(token)
            if letters < int(self.config["short_letters"]):
                risk = "high"
                warnings.append(
                    {
                        "code": "short_name",
                        "message": (
                            f"{token or phrase} is very short, so it may wake me by accident. "
                            "A longer Hey phrase is safer, and you can still keep this one."
                        ),
                    }
                )
            if similar_common and similar_common.casefold() != token.casefold():
                risk = "high"
                warnings.append(
                    {
                        "code": "similar_common",
                        "message": f"{token} sounds a lot like {similar_common}.",
                    }
                )
            near = _near_other_name(token, self.other)
            if near and not blocked:
                if risk == "low":
                    risk = "medium"
                warnings.append(
                    {
                        "code": "similar_wake",
                        "message": f"{token} sounds close to {near}.",
                    }
                )
            content_words = phrase.split()
            if content_words and content_words[0].casefold() == "hey":
                content_words = content_words[1:]
            if any(word.casefold() in self.common for word in content_words) and not blocked:
                if risk == "low":
                    risk = "medium"
                warnings.append(
                    {
                        "code": "false_trigger",
                        "message": "Part of that phrase is an everyday word, so it may wake me by accident.",
                    }
                )

        ok = not blocked and risk != "high"
        message = warnings[0]["message"] if warnings else ""
        alternatives = _alternatives(phrase, token)
        return WakeVerdict(
            ok=ok,
            phrase=phrase,
            style=style,
            risk=risk,
            blocked=blocked,
            warnings=tuple(warnings),
            message=message,
            alternatives=tuple(alternatives),
        )

    def accept(self, raw: str, *, style: str, accept_risk: bool) -> WakeVerdict:
        verdict = self.assess(raw, style=style)
        if verdict.ok:
            return verdict
        if verdict.blocked or not accept_risk:
            return verdict
        return WakeVerdict(
            ok=True,
            phrase=verdict.phrase,
            style=style,
            risk=verdict.risk,
            blocked=False,
            warnings=verdict.warnings,
            message=verdict.message,
            alternatives=verdict.alternatives,
        )


def _normalize_phrase(raw: str, config: dict) -> str:
    if raw is None:
        raise IdentityError("invalid_name", "A wake phrase is required.", detail="length")
    phrase = unicodedata.normalize("NFC", str(raw)).strip()
    phrase = unicodedata.normalize("NFC", re.sub(r"\s+", " ", phrase))
    if _URL.search(phrase):
        raise IdentityError("invalid_name", "A wake phrase can't be a link.", detail="url")
    if not (int(config["min_length"]) <= len(phrase) <= int(config["max_length"])):
        raise IdentityError(
            "invalid_name",
            f"Wake phrases must be {config['min_length']}–{config['max_length']} characters.",
            detail="length",
        )
    for ch in phrase:
        if ch in " -'’":
            continue
        if unicodedata.category(ch).startswith("L") or unicodedata.category(ch).startswith("M"):
            continue
        raise IdentityError(
            "invalid_name",
            "Wake phrases can use letters, spaces, apostrophes, and hyphens.",
            detail="characters",
        )
    return phrase


def _distinctive(phrase: str) -> str:
    if phrase.casefold().startswith("hey "):
        return phrase[4:].strip()
    return phrase


def _compact(value: str) -> str:
    folded = unicodedata.normalize("NFC", value).casefold()
    return "".join(ch for ch in folded if unicodedata.category(ch).startswith("L") or unicodedata.category(ch).startswith("M"))


def _letters(value: str) -> int:
    return len(_compact(value))


def _ratio(left: str, right: str) -> float:
    if left == right:
        return 1.0
    if not left or not right:
        return 0.0
    rows = len(left) + 1
    cols = len(right) + 1
    dist = list(range(cols))
    for i in range(1, rows):
        previous, dist[0] = dist[0], i
        for j in range(1, cols):
            add = previous + (left[i - 1] != right[j - 1])
            delete = dist[j] + 1
            insert = dist[j - 1] + 1
            previous, dist[j] = dist[j], min(add, delete, insert)
    return 1 - (dist[-1] / max(len(left), len(right)))


def _closest(token: str, candidates: set[str], threshold: float) -> str | None:
    compact = _compact(token)
    best = None
    best_score = threshold
    for candidate in candidates:
        score = _ratio(compact, _compact(candidate))
        if score >= best_score:
            best = candidate
            best_score = score
    return best


def _match_other(phrase: str, token: str, others: list[str], compact_set: set[str], block_at: float) -> bool:
    if _compact(phrase) in compact_set or _compact(token) in compact_set:
        return True
    for other in others:
        if _ratio(_compact(phrase), _compact(other)) >= block_at:
            return True
        if _ratio(_compact(token), _compact(other)) >= block_at:
            return True
    return False


def _near_other_name(token: str, others: list[str]) -> str | None:
    """A 3-letter token that is one letter short of another assistant's name."""
    compact = _compact(token)
    if len(compact) != 3:
        return None
    for other in others:
        if " " in other:
            continue
        folded = _compact(other)
        if folded.startswith(compact) and len(folded) == len(compact) + 1:
            return other
    return None


def _alternatives(phrase: str, token: str) -> list[str]:
    found = []
    if token and phrase.casefold() != f"hey {token}".casefold():
        found.append(f"Hey {token}")
    if token and phrase != token:
        found.append(token)
    return found
