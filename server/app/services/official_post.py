"""Official uploads. Tokens are passed in and never written to the repo."""

from __future__ import annotations


def plan_post(*, platform: str, connected: bool, title: str) -> dict:
    if not connected:
        return {"posted": False, "status": "not posted: account not connected", "platform": platform, "browser": False}
    endpoints = {
        "youtube": "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        "instagram": "https://graph.facebook.com/v21.0/me/media",
        "linkedin": "https://api.linkedin.com/rest/videos?action=initializeUpload",
    }
    url = endpoints.get(platform)
    if not url:
        return {"posted": False, "status": "unsupported", "platform": platform, "browser": False}
    return {"posted": False, "ready": True, "status": "ready", "platform": platform, "url": url, "title": title, "browser": False, "method": "official_api"}


def publish(*, platform: str, token: str, title: str, video: bytes = b"", video_url: str = "", http=None) -> dict:
    if not token:
        return {"posted": False, "status": "not posted: account not connected", "browser": False}
    call = http or _http
    if platform == "youtube":
        return _youtube(token, title, video, call)
    if platform == "instagram":
        return _instagram(token, title, video_url, call)
    if platform == "linkedin":
        return _linkedin(token, title, video, call)
    return {"posted": False, "status": "unsupported", "browser": False}


def _youtube(token: str, title: str, video: bytes, call) -> dict:
    started = call(
        "POST",
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        {"Authorization": "Bearer " + token, "Content-Type": "application/json", "X-Upload-Content-Type": "video/mp4"},
        {"snippet": {"title": title, "description": title}, "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False}},
    )
    location = str((started.get("headers") or {}).get("location") or started.get("location") or "")
    if not location.startswith("https://"):
        return {"posted": False, "status": "youtube upload was not accepted", "browser": False}
    finished = call("PUT", location, {"Authorization": "Bearer " + token, "Content-Type": "video/mp4"}, video)
    video_id = str((finished.get("body") or {}).get("id") or "")
    return {"posted": bool(video_id), "status": "posted" if video_id else "youtube upload failed", "id": video_id, "browser": False}


def _instagram(token: str, title: str, video_url: str, call) -> dict:
    if not video_url.startswith("https://"):
        return {
            "posted": False,
            "status": "Instagram needs a public HTTPS video URL. Put the file on the relay or another HTTPS host first.",
            "browser": False,
        }
    created = call(
        "POST",
        "https://graph.facebook.com/v21.0/me/media",
        {"Authorization": "Bearer " + token},
        {"media_type": "REELS", "video_url": video_url, "caption": title},
    )
    creation = str((created.get("body") or {}).get("id") or "")
    if not creation:
        return {"posted": False, "status": "instagram container was not created", "browser": False}
    published = call(
        "POST",
        "https://graph.facebook.com/v21.0/me/media_publish",
        {"Authorization": "Bearer " + token},
        {"creation_id": creation},
    )
    media_id = str((published.get("body") or {}).get("id") or "")
    return {"posted": bool(media_id), "status": "posted" if media_id else "instagram publish failed", "id": media_id, "browser": False}


def _linkedin(token: str, title: str, video: bytes, call) -> dict:
    started = call(
        "POST",
        "https://api.linkedin.com/rest/videos?action=initializeUpload",
        {"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        {"initializeUploadRequest": {"owner": "urn:li:person:me", "fileSizeBytes": len(video), "uploadCaptions": False, "uploadThumbnail": False}},
    )
    value = (started.get("body") or {}).get("value") or {}
    upload_url = str(value.get("uploadUrl") or "")
    video_urn = str(value.get("video") or "")
    if not upload_url.startswith("https://") or not video_urn:
        return {"posted": False, "status": "linkedin upload was not accepted", "browser": False}
    call("PUT", upload_url, {"Authorization": "Bearer " + token, "Content-Type": "application/octet-stream"}, video)
    call(
        "POST",
        "https://api.linkedin.com/rest/videos?action=finalizeUpload",
        {"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        {"finalizeUploadRequest": {"video": video_urn, "uploadToken": "", "uploadedPartIds": []}},
    )
    posted = call(
        "POST",
        "https://api.linkedin.com/rest/posts",
        {"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        {"author": "urn:li:person:me", "commentary": title, "visibility": "PUBLIC", "distribution": {"feedDistribution": "MAIN_FEED"}, "content": {"media": {"id": video_urn}}, "lifecycleState": "PUBLISHED"},
    )
    post_id = str((posted.get("headers") or {}).get("x-restli-id") or (posted.get("body") or {}).get("id") or "")
    return {"posted": bool(post_id), "status": "posted" if post_id else "linkedin post failed", "id": post_id, "browser": False}


def _http(method: str, url: str, headers: dict, body) -> dict:
    import json
    import urllib.request

    data = body if isinstance(body, (bytes, bytearray)) else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, headers={"User-Agent": "Jerry/0.1", **headers}, method=method)
    with urllib.request.urlopen(request, timeout=30) as response:
        raw = response.read()
        parsed = {}
        if raw:
            try:
                parsed = json.loads(raw.decode())
            except json.JSONDecodeError:
                parsed = {}
        return {"status": response.status, "headers": {key.lower(): value for key, value in response.headers.items()}, "body": parsed}
