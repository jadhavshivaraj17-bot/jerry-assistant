from __future__ import annotations

import json
from pathlib import Path


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def load_json(relative: str) -> dict:
    path = repo_root() / relative
    return json.loads(path.read_text(encoding="utf-8"))
