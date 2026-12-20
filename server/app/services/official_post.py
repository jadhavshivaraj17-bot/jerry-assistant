"""Official upload calls. Used only when the matching account is connected."""

from __future__ import annotations


def plan_post(*, platform: str, connected: bool, title: str) -> dict:
    if not connected:
        return {"posted": False, "status": "not posted: account not connected", "platform": platform, "browser": False}
    endpoints = {
        "youtube": "https://www.googleapis.com/upload/youtube/v3/videos",
        "instagram": "https://graph.facebook.com/v21.0/me/media",
        "linkedin": "https://api.linkedin.com/v2/ugcPosts",
    }
    url = endpoints.get(platform)
    if not url:
        return {"posted": False, "status": "unsupported", "platform": platform, "browser": False}
    return {"posted": False, "ready": True, "status": "ready", "platform": platform, "url": url, "title": title, "browser": False, "method": "official_api"}
