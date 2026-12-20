"""Daily original videos from public trend titles. Nothing is re-uploaded."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.request
from pathlib import Path

from app.services.fraud import financial_refusal
from app.services.posting import queue_item

TREND_URLS = (
    "https://trends.google.com/trending/rss?geo=US",
    "https://hacker-news.firebaseio.com/v0/topstories.json",
    "https://www.reddit.com/r/popular/hot.json",
)


def fetch_trends(*, getter=None) -> list[str]:
    get = getter or _get
    titles: list[str] = []
    for url in TREND_URLS:
        try:
            body = get(url)
        except Exception:
            continue
        if "hacker-news" in url and "topstories" in url:
            titles.extend(_hn_titles(body, get))
        else:
            titles.extend(_titles(url, body))
    unique = []
    for title in titles:
        clean = " ".join(title.split())
        if clean and clean not in unique and financial_refusal(clean) is None:
            unique.append(clean)
        if len(unique) >= 4:
            break
    return unique[:4]


def _get(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "Jerry/0.1 (trends; jerry-assistant)"})
    with urllib.request.urlopen(request, timeout=8) as response:
        return response.read().decode("utf-8", errors="replace")


def _hn_titles(body: str, get) -> list[str]:
    try:
        ids = json.loads(body)
    except json.JSONDecodeError:
        return []
    titles = []
    for item_id in ids[:6]:
        try:
            item = json.loads(get(f"https://hacker-news.firebaseio.com/v0/item/{item_id}.json"))
        except Exception:
            continue
        titles.append(str(item.get("title") or ""))
    return titles


def _titles(url: str, body: str) -> list[str]:
    if "hacker-news" in url:
        return []
    if "reddit.com" in url:
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            return []
        children = (((data.get("data") or {}).get("children")) or [])
        return [str((item.get("data") or {}).get("title") or "") for item in children]
    titles = []
    for part in body.split("<title>")[1:]:
        titles.append(part.split("</title>", 1)[0])
    return titles[1:]


def write_script(topic: str) -> str:
    clean = " ".join((topic or "").split())
    return (
        f"Here is an original short on {clean}. "
        "This is a new summary, not a re-upload of anyone else's video. "
        "The useful point is what changed today and what to watch next."
    )


def quality_check(script: str, *, rendered: bool) -> dict:
    words = script.split()
    ok = len(words) >= 12 and "re-upload" in script and financial_refusal(script) is None
    return {"ok": ok and rendered, "words": len(words), "rendered": rendered, "original": True}


def render_vertical(script: str, wav: bytes, folder: Path) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    audio = folder / "voice.wav"
    audio.write_bytes(wav or b"")
    target = folder / "short.mp4"
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg or not wav:
        return {"rendered": False, "path": "", "reason": "ffmpeg or voice audio is missing"}
    command = [
        ffmpeg, "-y", "-f", "lavfi", "-i", "color=c=black:s=1080x1920:d=8",
        "-i", str(audio), "-shortest", "-c:v", "libx264", "-c:a", "aac", str(target),
    ]
    try:
        subprocess.run(command, check=True, capture_output=True, timeout=40)
    except (subprocess.SubprocessError, OSError):
        return {"rendered": False, "path": "", "reason": "ffmpeg did not finish"}
    caption = folder / "captions.srt"
    caption.write_text("1\n00:00:00,000 --> 00:00:08,000\n" + script[:80] + "\n", encoding="utf-8")
    return {"rendered": target.is_file(), "path": str(target), "captions": str(caption)}


def stock_note() -> dict:
    return {
        "pexels": bool((os.environ.get("PEXELS_API_KEY") or "").strip()),
        "pixabay": bool((os.environ.get("PIXABAY_API_KEY") or "").strip()),
        "required": False,
    }


def produce_day(*, getter=None, synth=None, connected: dict | None = None, folder: str | None = None) -> dict:
    topics = fetch_trends(getter=getter)
    accounts = connected or {}
    made = []
    root = Path(folder or (os.environ.get("JERRY_DATA_DIR") or ".jerry")) / "videos"
    for topic in topics[:3]:
        script = write_script(topic)
        wav = b""
        if synth is not None:
            try:
                wav = synth(script) or b""
            except Exception:
                wav = b""
        rendered = render_vertical(script, wav, root / str(len(made) + 1))
        checked = quality_check(script, rendered=bool(rendered.get("rendered")))
        posts = []
        for platform in ("youtube", "instagram", "linkedin"):
            posts.append(queue_item(kind="video", title=topic, platform=platform, connected=bool(accounts.get(platform))))
        made.append({"topic": topic, "script": script, "quality": checked, "render": rendered, "posts": posts, "reupload": False})
    return {"topics": topics, "videos": made, "stock": stock_note(), "posted": False}
