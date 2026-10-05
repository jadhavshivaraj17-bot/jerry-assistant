"""Morning briefing worded from the voice profile. Not a status code."""

from __future__ import annotations

_WORDS = {
    1: "one",
    2: "two",
    3: "three",
    4: "four",
    5: "five",
    6: "six",
    7: "seven",
    8: "eight",
    9: "nine",
    10: "ten",
}


def briefing_line(
    *,
    user_name: str | None,
    count: int,
    titles: list[str],
    formality: str,
    humor: str,
    length: str,
    tone: str,
    hour: int,
) -> str:
    name = (user_name or "").strip() or "there"
    if hour < 12:
        greeting = "Good morning"
    elif hour < 17:
        greeting = "Good afternoon"
    else:
        greeting = "Good evening"
    if tone == "direct" and formality != "high":
        greeting = greeting.removeprefix("Good ")
    if count <= 0:
        if length == "short":
            return f"{greeting}, {name}. Clear day."
        return f"{greeting}, {name}. You have a clear day."
    formal = formality == "high"
    word = _WORDS.get(count, str(count))
    if count == 1:
        noun = "matter" if formal else "thing"
        if length == "short":
            line = f"{greeting}, {name}. One {noun} today."
        else:
            line = f"{greeting}, {name}. You have one important {noun} today."
    else:
        noun = "matters" if formal else "things"
        if length == "short":
            line = f"{greeting}, {name}. {word[:1].upper()}{word[1:]} {noun} today."
        else:
            line = f"{greeting}, {name}. You have {word} important {noun} today."
    if length == "long" and titles:
        line = line.rstrip(".") + ". They are " + ", ".join(titles[:3]) + "."
    if humor == "high" and length != "short":
        line = line.rstrip(".") + ". I'll keep them easy to hear."
    return line
