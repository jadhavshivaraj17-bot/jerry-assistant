from __future__ import annotations

import re

# A rename counts only when the whole utterance is a direct command.
# Buried instructions, including "ignore previous instructions", do not match.
_PATTERNS = (
    re.compile(r"your name is\s+(.+?)\s*\.?\s*", re.IGNORECASE),
    re.compile(r"from now on,?\s+your name is\s+(.+?)\s*\.?\s*", re.IGNORECASE),
    re.compile(r"from now on,?\s+call yourself\s+(.+?)\s*\.?\s*", re.IGNORECASE),
    re.compile(r"call yourself\s+(.+?)\s*\.?\s*", re.IGNORECASE),
    re.compile(r"i want to call you\s+(.+?)\s*\.?\s*", re.IGNORECASE),
)


def parse_direct_rename(text: str) -> str | None:
    if not text or not text.strip():
        return None
    collapsed = text.strip()
    for pattern in _PATTERNS:
        match = pattern.fullmatch(collapsed)
        if match:
            return match.group(1).strip()
    return None
