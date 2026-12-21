"""Short-lived public HTTPS URLs for a rendered MP4. The file is removed after publish."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

_ONE_TIME: dict[str, dict] = {}


def public_video_url(path: str, *, uploader=None, tunnel=None) -> dict:
    file = Path(path)
    if not file.is_file():
        return {"ok": False, "url": "", "reason": "rendered video is missing"}
    if _s3_ready():
        try:
            hosted = (uploader or _s3_put_and_sign)(file)
            if str(hosted.get("url") or "").startswith("https://"):
                return {"ok": True, **hosted, "provider": "s3"}
        except Exception as exc:
            s3_error = exc.__class__.__name__
        else:
            s3_error = "signed url was not https"
    else:
        s3_error = ""
    try:
        hosted = (tunnel or _quick_tunnel)(file)
    except Exception as exc:
        return {"ok": False, "url": "", "reason": s3_error or exc.__class__.__name__}
    if str(hosted.get("url") or "").startswith("https://"):
        return {"ok": True, **hosted, "provider": "tunnel", "fallback_reason": s3_error}
    return {"ok": False, "url": "", "reason": s3_error or "no public https url"}


def release_public_url(hosted: dict, *, deleter=None) -> None:
    if hosted.get("provider") == "s3" and hosted.get("key"):
        (deleter or _s3_delete)(str(hosted["key"]))
    token = str(hosted.get("token") or "")
    if token and token in _ONE_TIME:
        path = Path(str(_ONE_TIME[token].get("path") or ""))
        _ONE_TIME.pop(token, None)
        if path.is_file() and path.name.startswith("once-"):
            path.unlink()


def take_media(token: str) -> Path | None:
    item = _ONE_TIME.get(token)
    if not item:
        return None
    if time.time() > float(item["expires"]):
        _ONE_TIME.pop(token, None)
        return None
    path = Path(str(item["path"]))
    return path if path.is_file() else None


def _s3_ready() -> bool:
    return all((os.environ.get(name) or "").strip() for name in ("S3_ENDPOINT", "S3_BUCKET", "S3_ACCESS_KEY", "S3_SECRET_KEY"))


def _s3_put_and_sign(file: Path) -> dict:
    import urllib.request

    key = f"jerry/{secrets.token_hex(8)}.mp4"
    endpoint = os.environ["S3_ENDPOINT"].rstrip("/")
    bucket = os.environ["S3_BUCKET"]
    url = f"{endpoint}/{bucket}/{key}"
    body = file.read_bytes()
    headers = _sigv4("PUT", url, body)
    request = urllib.request.Request(url, data=body, headers=headers, method="PUT")
    with urllib.request.urlopen(request, timeout=30) as response:
        if response.status >= 300:
            raise RuntimeError("storage upload failed")
    signed = _presign_get(url, expires=900)
    return {"url": signed, "key": key}


def _s3_delete(key: str) -> None:
    import urllib.request

    endpoint = os.environ["S3_ENDPOINT"].rstrip("/")
    bucket = os.environ["S3_BUCKET"]
    url = f"{endpoint}/{bucket}/{key}"
    headers = _sigv4("DELETE", url, b"")
    request = urllib.request.Request(url, headers=headers, method="DELETE")
    try:
        urllib.request.urlopen(request, timeout=15).read()
    except Exception:
        return


def _presign_get(url: str, *, expires: int) -> str:
    from urllib.parse import urlparse

    parsed = urlparse(url)
    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    day = now.strftime("%Y%m%d")
    region = (os.environ.get("S3_REGION") or "auto").strip()
    scope = f"{day}/{region}/s3/aws4_request"
    query = (
        f"X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential={quote(os.environ['S3_ACCESS_KEY'] + '/' + scope)}"
        f"&X-Amz-Date={stamp}&X-Amz-Expires={expires}&X-Amz-SignedHeaders=host"
    )
    canonical = f"GET\n{parsed.path}\n{query}\nhost:{parsed.netloc}\n\nhost\nUNSIGNED-PAYLOAD"
    signature = _sign(stamp, day, region, canonical)
    return f"{url}?{query}&X-Amz-Signature={signature}"


def _sigv4(method: str, url: str, body: bytes) -> dict:
    from urllib.parse import urlparse

    parsed = urlparse(url)
    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    day = now.strftime("%Y%m%d")
    region = (os.environ.get("S3_REGION") or "auto").strip()
    payload_hash = hashlib.sha256(body).hexdigest()
    canonical = f"{method}\n{parsed.path}\n\nhost:{parsed.netloc}\nx-amz-content-sha256:{payload_hash}\nx-amz-date:{stamp}\n\nhost;x-amz-content-sha256;x-amz-date\n{payload_hash}"
    signature = _sign(stamp, day, region, canonical)
    scope = f"{day}/{region}/s3/aws4_request"
    return {
        "host": parsed.netloc,
        "x-amz-date": stamp,
        "x-amz-content-sha256": payload_hash,
        "Authorization": (
            f"AWS4-HMAC-SHA256 Credential={os.environ['S3_ACCESS_KEY']}/{scope}, "
            f"SignedHeaders=host;x-amz-content-sha256;x-amz-date, Signature={signature}"
        ),
    }


def _sign(stamp: str, day: str, region: str, canonical: str) -> str:
    secret = os.environ["S3_SECRET_KEY"].encode()
    def _hmac(key: bytes, message: str) -> bytes:
        return hmac.new(key, message.encode(), hashlib.sha256).digest()
    key = _hmac(_hmac(_hmac(_hmac(b"AWS4" + secret, day), region), "s3"), "aws4_request")
    string = f"AWS4-HMAC-SHA256\n{stamp}\n{day}/{region}/s3/aws4_request\n{hashlib.sha256(canonical.encode()).hexdigest()}"
    return hmac.new(key, string.encode(), hashlib.sha256).hexdigest()


def _quick_tunnel(file: Path) -> dict:
    import shutil
    import subprocess

    binary = shutil.which("cloudflared")
    if not binary:
        raise RuntimeError("cloudflared is not installed")
    token = secrets.token_urlsafe(18)
    staged = file.with_name(f"once-{token}.mp4")
    staged.write_bytes(file.read_bytes())
    _ONE_TIME[token] = {"path": str(staged), "expires": time.time() + 900}
    port = (os.environ.get("JERRY_RELAY_PORT") or "8787").strip()
    proc = subprocess.Popen(
        [binary, "tunnel", "--url", f"http://127.0.0.1:{port}"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    public = ""
    deadline = time.time() + 20
    while time.time() < deadline and proc.stdout is not None:
        line = proc.stdout.readline()
        if "https://" in line and "trycloudflare.com" in line:
            public = "https://" + line.split("https://", 1)[1].split()[0].strip()
            break
    if not public:
        proc.kill()
        raise RuntimeError("quick tunnel did not publish a url")
    return {"url": f"{public}/media/{token}", "token": token, "process": proc.pid}
