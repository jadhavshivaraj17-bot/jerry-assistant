"""Daily video and post queue. Nothing is posted until an account is connected."""

from __future__ import annotations

_STOPPED = False
_QUEUE: list[dict] = []
CAPS = {"videos": 4, "posts": 3}


def stop_posting() -> dict:
    global _STOPPED
    _STOPPED = True
    return {"stopped": True, "speech": "Posting is stopped."}


def resume_posting() -> None:
    global _STOPPED
    _STOPPED = False


def queue_item(*, kind: str, title: str, platform: str, connected: bool) -> dict:
    if _STOPPED:
        return {"queued": False, "status": "stopped", "speech": "Posting is stopped."}
    videos = sum(1 for item in _QUEUE if item["kind"] == "video" and item["platform"] == platform)
    posts = sum(1 for item in _QUEUE if item["kind"] == "post" and item["platform"] == platform)
    if kind == "video" and videos >= CAPS["videos"]:
        return {"queued": False, "status": "cap", "speech": "The daily video cap is reached."}
    if kind == "post" and posts >= CAPS["posts"]:
        return {"queued": False, "status": "cap", "speech": "The daily post cap is reached."}
    status = "ready" if connected else "not posted: account not connected"
    item = {"kind": kind, "title": title, "platform": platform, "status": status, "posted": False}
    _QUEUE.append(item)
    return {"queued": True, **item, "browser": False}


def finish_item(platform: str, title: str, *, status: str, posted: bool, url: str = "", reason: str = "") -> dict:
    for item in reversed(_QUEUE):
        if item["platform"] == platform and item["title"] == title:
            item["status"] = status
            item["posted"] = posted
            item["url"] = url
            item["reason"] = reason
            return item
    item = {"kind": "video", "title": title, "platform": platform, "status": status, "posted": posted, "url": url, "reason": reason}
    _QUEUE.append(item)
    return item


def posting_stopped() -> bool:
    return _STOPPED


def queue_view() -> list[dict]:
    return list(_QUEUE)


def clear_queue() -> None:
    _QUEUE.clear()
    resume_posting()
