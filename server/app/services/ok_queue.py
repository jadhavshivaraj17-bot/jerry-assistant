"""Actions waiting for the owner's OK. Nothing here sends, pays, or posts."""

from __future__ import annotations

_ITEMS: list[dict] = []


def enqueue(kind: str, summary: str) -> dict:
    item = {"id": len(_ITEMS) + 1, "kind": kind, "summary": summary, "status": "needs your OK"}
    _ITEMS.append(item)
    return item


def decide(item_id: int, *, approved: bool) -> dict:
    for item in _ITEMS:
        if item["id"] == item_id:
            item["status"] = "approved" if approved else "declined"
            item["sent"] = False
            item["paid"] = False
            return item
    return {"id": item_id, "status": "missing", "sent": False, "paid": False}


def pending() -> list[dict]:
    return [item for item in _ITEMS if item["status"] == "needs your OK"]


def clear() -> None:
    _ITEMS.clear()
