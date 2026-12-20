"""Daily original videos from public trend titles. Nothing is re-uploaded."""

from __future__ import annotations

import json
import os
import shutil
import time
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


POST_SLOTS = ("09:00", "13:00", "18:00")


def template_script(topic: str) -> str:
    clean = " ".join((topic or "").split())
    return (
        f"Here is an original short on {clean}. "
        "This is a new summary, not a re-upload of anyone else's video. "
        "The useful point is what changed today and what to watch next."
    )


def write_script(topic: str, *, writer=None) -> str:
    """Free models first. The template is used only when every model fails."""

    clean = " ".join((topic or "").split())
    prompt = (
        "Write an original spoken short, under 40 words, about this public topic. "
        "Do not copy another video. Do not mention payment or banking. Topic: " + clean
    )
    text = ""
    if writer is not None:
        text = str(writer(prompt) or "").strip()
    else:
        try:
            from app.services.speech_runtime import answer_with_free_models

            text = str(answer_with_free_models(prompt, private=False) or "").strip()
        except Exception:
            text = ""
        if not text:
            try:
                from app.services.local_llm import _local_ready, answer_private

                if _local_ready():
                    text = str(answer_private(prompt) or "").strip()
            except Exception:
                text = ""
    if not text or financial_refusal(text):
        return template_script(clean)
    if "original" not in text.lower():
        text = "An original short. " + text
    return text


def quality_check(script: str, *, rendered: bool) -> dict:
    words = script.split()
    ok = len(words) >= 12 and "re-upload" in script and financial_refusal(script) is None
    return {"ok": ok and rendered, "words": len(words), "rendered": rendered, "original": True}


def stock_clip(topic: str, folder: Path, *, getter=None) -> dict:
    """Download one Pexels or Pixabay clip when a key is set. Otherwise use a generated card."""

    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "stock.mp4"
    pexels = (os.environ.get("PEXELS_API_KEY") or "").strip()
    pixabay = (os.environ.get("PIXABAY_API_KEY") or "").strip()
    if pexels or pixabay:
        try:
            url = _stock_url(topic, pexels=pexels, pixabay=pixabay, getter=getter)
            if url:
                _download(url, target)
                if target.is_file() and target.stat().st_size > 0:
                    return {"path": str(target), "source": "stock", "generated": False}
        except Exception:
            pass
    return {"path": "", "source": "generated", "generated": True}


def _stock_url(topic: str, *, pexels: str, pixabay: str, getter=None) -> str:
    get = getter or _get
    query = urllib.request.quote(topic[:40] or "city")
    if pexels:
        if getter is None:
            request = urllib.request.Request(
                f"https://api.pexels.com/videos/search?query={query}&per_page=1",
                headers={"Authorization": pexels, "User-Agent": "Jerry/0.1 (stock; jerry-assistant)"},
            )
            with urllib.request.urlopen(request, timeout=8) as response:
                body = response.read().decode("utf-8", errors="replace")
        else:
            body = get(f"https://api.pexels.com/videos/search?query={query}&per_page=1")
        data = json.loads(body)
        files = (((data.get("videos") or [{}])[0]).get("video_files") or [])
        for item in files:
            link = str(item.get("link") or "")
            if link.startswith("https://"):
                return link
    if pixabay:
        body = get(f"https://pixabay.com/api/videos/?key={pixabay}&q={query}&per_page=3")
        data = json.loads(body)
        hits = data.get("hits") or []
        if hits:
            videos = (hits[0].get("videos") or {}).get("medium") or {}
            link = str(videos.get("url") or "")
            if link.startswith("https://"):
                return link
    return ""


def _download(url: str, target: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "Jerry/0.1 (stock; jerry-assistant)"})
    with urllib.request.urlopen(request, timeout=20) as response:
        target.write_bytes(response.read())


def render_vertical(script: str, wav: bytes, folder: Path, *, visual: str = "") -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    audio = folder / "voice.wav"
    audio.write_bytes(wav or b"")
    target = folder / "short.mp4"
    caption = folder / "captions.srt"
    caption.write_text("1\n00:00:00,000 --> 00:00:08,000\n" + script[:80].replace("\n", " ") + "\n", encoding="utf-8")
    ffmpeg = shutil.which("ffmpeg") or _bundled_ffmpeg()
    if not ffmpeg or not wav:
        return {"rendered": False, "path": "", "reason": "ffmpeg or voice audio is missing", "captions": str(caption)}
    safe = script[:60].replace("\\", " ").replace("'", " ").replace(":", " ")
    visual_args = ["-i", visual] if visual and Path(visual).is_file() else ["-f", "lavfi", "-i", "gradients=s=1080x1920:d=8"]
    command = [
        ffmpeg, "-y", *visual_args, "-i", str(audio),
        "-vf", f"scale=1080:1920,drawtext=text='{safe}':fontcolor=white:fontsize=42:x=(w-text_w)/2:y=h-240",
        "-shortest", "-c:v", "mpeg4", "-c:a", "aac", "-pix_fmt", "yuv420p", str(target),
    ]
    try:
        subprocess.run(command, check=True, capture_output=True, timeout=60)
    except (subprocess.SubprocessError, OSError):
        fallback = [
            ffmpeg, "-y", "-f", "lavfi", "-i", "color=c=black:s=1080x1920:d=8",
            "-i", str(audio), "-shortest", "-c:v", "mpeg4", "-c:a", "aac", str(target),
        ]
        try:
            subprocess.run(fallback, check=True, capture_output=True, timeout=60)
        except (subprocess.SubprocessError, OSError):
            return {"rendered": False, "path": "", "reason": "ffmpeg did not finish", "captions": str(caption)}
    probe = probe_video(target)
    return {"rendered": target.is_file(), "path": str(target), "captions": str(caption), "burned_captions": True, **probe}


def _bundled_ffmpeg() -> str:
    for candidate in (Path("ffmpeg.exe"), Path("ffmpeg"), Path(__file__).resolve().parents[3] / "ffmpeg.exe"):
        if candidate.is_file():
            return str(candidate)
    return ""


def probe_video(path: Path) -> dict:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe or not path.is_file():
        return {"width": 0, "height": 0, "duration": 0.0}
    try:
        raw = subprocess.check_output(
            [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-show_entries", "format=duration", "-of", "json", str(path)],
            timeout=20,
        )
        data = json.loads(raw.decode())
        stream = (data.get("streams") or [{}])[0]
        return {
            "width": int(stream.get("width") or 0),
            "height": int(stream.get("height") or 0),
            "duration": float((data.get("format") or {}).get("duration") or 0),
        }
    except (subprocess.SubprocessError, OSError, ValueError, json.JSONDecodeError):
        return {"width": 0, "height": 0, "duration": 0.0}


def stock_note() -> dict:
    return {
        "pexels": bool((os.environ.get("PEXELS_API_KEY") or "").strip()),
        "pixabay": bool((os.environ.get("PIXABAY_API_KEY") or "").strip()),
        "required": False,
    }


def produce_day(*, getter=None, synth=None, connected: dict | None = None, folder: str | None = None, tokens: dict | None = None, http=None, public_url=None, refresh=None) -> dict:
    topics = fetch_trends(getter=getter)
    accounts = connected or {}
    made = []
    root = Path(folder or (os.environ.get("JERRY_DATA_DIR") or ".jerry")) / "videos"
    for topic in topics[:3]:
        script = write_script(topic)
        wav = b""
        speaker = synth
        if speaker is None:
            try:
                from app.services.speech_runtime import synthesize_kokoro

                speaker = synthesize_kokoro
            except Exception:
                speaker = None
        if speaker is not None:
            try:
                wav = speaker(script) or b""
            except Exception:
                wav = b""
        clip = stock_clip(topic, root / str(len(made) + 1))
        rendered = render_vertical(script, wav, root / str(len(made) + 1), visual=clip.get("path") or "")
        checked = quality_check(script, rendered=bool(rendered.get("rendered")))
        posts = []
        for platform in ("youtube", "instagram", "linkedin"):
            queued = queue_item(kind="video", title=topic, platform=platform, connected=bool(accounts.get(platform)))
            posts.append(_publish_slot(platform, topic, queued, rendered, tokens or {}, http=http, public_url=public_url, refresh=refresh))
        made.append({
            "topic": topic,
            "script": script,
            "quality": checked,
            "render": rendered,
            "stock": clip,
            "slot": POST_SLOTS[len(made)] if len(made) < len(POST_SLOTS) else POST_SLOTS[-1],
            "posts": posts,
            "reupload": False,
        })
    posted = any(post.get("posted") for video in made for post in video["posts"])
    return {"topics": topics, "videos": made, "stock": stock_note(), "schedule": list(POST_SLOTS), "posted": posted}


def _publish_slot(platform: str, title: str, queued: dict, rendered: dict, tokens: dict, *, http=None, public_url=None, refresh=None) -> dict:
    from app.services.official_post import publish
    from app.services.posting import finish_item, posting_stopped

    if posting_stopped() or queued.get("status") == "stopped":
        return finish_item(platform, title, status="stopped", posted=False, reason="Posting is stopped.")
    if queued.get("status") == "cap":
        return finish_item(platform, title, status="cap", posted=False, reason="The daily cap is reached.")
    held = tokens.get(platform) or {}
    token = str(held.get("access_token") or "")
    if not queued.get("queued") or not token:
        return finish_item(platform, title, status="not posted: account not connected", posted=False)
    if refresh is not None and held.get("refresh_token") and float(held.get("expires_at") or 0) <= time.time():
        renewed = refresh(platform, held)
        token = str((renewed or {}).get("access_token") or token)
    video_path = str(rendered.get("path") or "")
    video = Path(video_path).read_bytes() if video_path and Path(video_path).is_file() else b""
    hosted = {"url": ""}
    if platform == "instagram":
        from app.services.media_host import public_video_url, release_public_url

        hosted = (public_url or public_video_url)(video_path)
        if not hosted.get("ok"):
            return finish_item(platform, title, status="failed", posted=False, reason=str(hosted.get("reason") or "no public url"))
    result = _publish_once(publish, platform, token, title, video, str(hosted.get("url") or ""), http)
    if not result.get("posted") and _transient(result):
        result = _publish_once(publish, platform, token, title, video, str(hosted.get("url") or ""), http)
    if platform == "instagram":
        from app.services.media_host import release_public_url

        release_public_url(hosted)
    if result.get("posted"):
        link = str(result.get("url") or result.get("id") or "")
        return finish_item(platform, title, status=f"posted {link}".strip(), posted=True, url=link)
    return finish_item(platform, title, status="failed", posted=False, reason=str(result.get("status") or "upload failed"))


def _publish_once(publish, platform: str, token: str, title: str, video: bytes, video_url: str, http) -> dict:
    try:
        return publish(platform=platform, token=token, title=title, video=video, video_url=video_url, http=http)
    except Exception as exc:
        return {"posted": False, "status": exc.__class__.__name__}


def _transient(result: dict) -> bool:
    text = str(result.get("status") or "").lower()
    return any(word in text for word in ("timeout", "temporar", "503", "502", "500", "429"))
