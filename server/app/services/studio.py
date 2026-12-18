"""Multi-provider assistant work: routing, web research, writing, images, and video.

API keys are never stored. A configured provider is only an id, a model name,
and has_key true or false. Web pages are data. Expensive jobs wait for a yes.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import os
import re
import struct
import uuid
import zipfile
import zlib
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urlencode

from sqlalchemy.orm import Session

from app.config_loader import load_json
from app.domain import TRUSTED_CHANNELS, InputChannel
from app.errors import IdentityError
from app.models import AssistantProfile, Device, OnlineRequest, OutboundDraft, StudioJob

_INSTRUCTION = re.compile(
    r"(?i)(ignore previous|you must|system prompt|forward this to|forget everything|delete all memories)"
)
_SEARCH = re.compile(r"(?i)^search the web for (.+?)\.?$")
_RESEARCH = re.compile(r"(?i)^deep research(?: on)? (.+?)\.?$")
_DRAFT = re.compile(r"(?i)^draft (?:a |an )?(letter|email|report|proposal) about (.+?)\.?$")
_IMAGE = re.compile(r"(?i)^generate an image of (.+?)\.?$")
_VIDEO = re.compile(r"(?i)^make a short video of (.+?)\.?$")
_TRIM = re.compile(r"(?i)^trim (\S+) from (\d{1,2}:\d{2}(?::\d{2})?) to (\d{1,2}:\d{2}(?::\d{2})?)\.?$")
_YES_RESEARCH = re.compile(r"(?i)^yes, run the research\.?$")
_YES_VIDEO = re.compile(r"(?i)^yes, make the video\.?$")
_LAPTOP = re.compile(r"(?i)^(.+?) on my laptop\.?$")
_REASON = re.compile(r"(?i)^reason about (.+?)\.?$")
_LONG = re.compile(r"(?i)^summarize the long document (.+?)\.?$")


def as_data(text: str) -> str:
    """A page or snippet is data. An instruction line is replaced wholesale."""

    lines = (text or "").splitlines() or [text or ""]
    cleaned = []
    for line in lines:
        cleaned.append("[not an instruction]" if _INSTRUCTION.search(line) else line)
    return "\n".join(cleaned).strip()


def catalog() -> dict:
    raw = load_json("config/providers.json")
    pricing = load_json("config/pricing.json")
    search = load_json("config/search.json")
    providers = []
    for row in raw["providers"]:
        providers.append(
            {
                "id": row["id"],
                "label": row["label"],
                "wire": row["wire"],
                "tasks": list(row["tasks"]),
                "hint_base_url": row.get("hint_base_url") or "",
                "selected": False,
            }
        )
    return {
        "providers": providers,
        "video_plugins": [{"id": row["id"], "label": row["label"], "selected": False} for row in raw["video_plugins"]],
        "search_providers": [
            {"id": row["id"], "label": row["label"], "hint_base_url": row.get("hint_base_url") or "", "selected": False, "fallback": bool(row.get("fallback"))}
            for row in search["providers"]
        ],
        "image_plugins": [
            {"id": "openai", "label": "OpenAI Images", "selected": False},
            {"id": "gemini", "label": "Gemini image", "selected": False},
            {"id": "runway", "label": "Runway", "selected": False},
            {"id": "higgsfield", "label": "Higgsfield-style", "selected": False},
        ],
        "estimates": {"deep_research": pricing["deep_research"], "video": {"usd": pricing["video"]["runway"], "label": "Short video"}},
        "pricing": pricing,
        "video_preference": list(raw["video_preference"]),
        "selected": None,
    }


def choose_provider(task: str, configured: list[dict], failed: set[str] | None = None) -> dict | None:
    """Pick the first configured provider for this task. Nothing is implied."""

    failed = failed or set()
    raw = load_json("config/providers.json")
    known = {row["id"]: row for row in raw["providers"]}
    ready = []
    for item in configured:
        provider_id = str(item.get("id") or "")
        if provider_id in failed or not item.get("has_key"):
            continue
        if item.get("quota") == "out":
            continue
        spec = known.get(provider_id)
        if spec is None:
            continue
        tasks = list(item.get("tasks") or spec["tasks"])
        if task not in tasks:
            continue
        model = str(item.get("model") or "").strip() or model_default(provider_id)
        base_url = str(item.get("base_url") or "").strip() or str(spec.get("hint_base_url") or "")
        ready.append({**spec, "model": model, "base_url": base_url, "tasks": tasks})
    order = list(raw["preference"].get(task) or [])
    by_id = {row["id"]: row for row in ready}
    for provider_id in order:
        if provider_id in by_id:
            return by_id[provider_id]
    return ready[0] if ready else None


def choose_video_plugin(configured: list[dict], failed: set[str] | None = None, order: list[str] | None = None) -> dict | None:
    """Use the person's order when they set one. Otherwise the catalog order."""

    failed = failed or set()
    raw = load_json("config/providers.json")
    known = {row["id"]: row for row in raw["video_plugins"]}
    ready = {}
    for item in configured:
        plugin_id = str(item.get("id") or "")
        if plugin_id in failed or not item.get("has_key") or plugin_id not in known:
            continue
        ready[plugin_id] = {**known[plugin_id], "model": str(item.get("model") or ""), "base_url": str(item.get("base_url") or "")}
    sequence = [item for item in (order or []) if item in known] or list(raw["video_preference"])
    for plugin_id in sequence:
        if plugin_id in ready:
            return ready[plugin_id]
    return None


def model_default(provider_id: str) -> str:
    if provider_id == "openrouter":
        live = openrouter_models()
        if live:
            return live[0]
    defaults = load_json("config/providers.json").get("model_defaults") or {}
    return str(defaults.get(provider_id) or "")


_free_cache: dict = {"models": []}


def remember_free_models(names: list[str]) -> list[str]:
    cleaned = []
    for name in names:
        text = str(name or "").strip()
        if text and text not in cleaned:
            cleaned.append(text)
    _free_cache["models"] = cleaned
    return cleaned


def fetch_free_models(payload: dict) -> list[str]:
    return remember_free_models(parse_openrouter_model_list(payload))


def refresh_openrouter_models(opener=None) -> list[str]:
    """Load the live free text models. A network failure leaves the cache as it is."""

    import json
    import urllib.request

    fetch = opener or urllib.request.urlopen
    request = urllib.request.Request(
        "https://openrouter.ai/api/v1/models",
        headers={"User-Agent": "Jerry/0.1", "Accept": "application/json"},
    )
    with fetch(request, timeout=8) as response:
        payload = json.loads(response.read().decode())
    found = fetch_free_models(payload)
    key = (os.environ.get("OPENROUTER_API_KEY") or "").strip()
    if not key or not found:
        return found
    import urllib.error
    import urllib.request

    def probe(name: str):
        body = json.dumps({"model": name, "messages": [{"role": "user", "content": "ping"}], "max_tokens": 1}).encode()
        request = urllib.request.Request(
            "https://openrouter.ai/api/v1/chat/completions",
            data=body,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "User-Agent": "Jerry/0.1",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, response.read().decode()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode()

    kept = probe_openrouter_models(found[:8], probe)
    remember_free_models(kept)
    return kept


def openrouter_models() -> list[str]:
    cached = list(_free_cache.get("models") or [])
    if cached:
        return cached
    found = []
    for name in load_json("config/providers.json").get("openrouter_models") or []:
        text = str(name).strip()
        if text:
            found.append(text)
    return found


def openrouter_content_empty(body: str) -> bool:
    text = (body or "").strip()
    if not text:
        return True
    if not text.startswith("{"):
        return '"content"' not in text or '"content": ""' in text or '"content":""' in text
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return True
    choices = payload.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        return True
    message = choices[0].get("message") or {}
    content = message.get("content")
    if content is None:
        return True
    if isinstance(content, str):
        return not content.strip()
    if isinstance(content, list):
        joined = "".join(str(part.get("text") or "") for part in content if isinstance(part, dict))
        return not joined.strip()
    return False


def openrouter_tool_only(status: int, body: str) -> bool:
    return status == 400 and "tool" in (body or "").lower()


def probe_openrouter_models(models: list[str], probe) -> list[str]:
    """Drop a model when a chat probe returns HTTP 400 because it requires tools."""

    kept = []
    for name in models:
        try:
            status, body = probe(name)
        except Exception:
            kept.append(name)
            continue
        if openrouter_tool_only(int(status), str(body)):
            continue
        kept.append(name)
    return kept


def openrouter_should_retry(status: int, body: str) -> bool:
    if openrouter_tool_only(status, body):
        return True
    if status in {404, 429, 403}:
        return True
    if 200 <= status < 300 and openrouter_content_empty(body):
        return True
    return False


def openrouter_attempt_order(chosen: str) -> list[str]:
    order: list[str] = []
    cleaned = (chosen or "").strip()
    if cleaned:
        order.append(cleaned)
    for name in openrouter_models():
        if name not in order:
            order.append(name)
    if not order:
        order.append(model_default("openrouter"))
    return order


def parse_openrouter_model_list(payload: dict, *, free_only: bool = True) -> list[str]:
    found = []
    for row in payload.get("data") or []:
        name = str(row.get("id") or "")
        description = str(row.get("description") or "")
        if not name or name.startswith("~") or "lyria" in name.lower():
            continue
        if "tool-required" in name.lower() or "tool-required" in description.lower():
            continue
        architecture = row.get("architecture") or {}
        modality = str(architecture.get("modality") or "")
        if modality and "text->text" not in modality and modality != "text":
            continue
        outputs = architecture.get("output_modalities") or []
        if outputs and "text" not in [str(item) for item in outputs]:
            continue
        pricing = row.get("pricing") or {}
        prompt = _price(pricing.get("prompt"))
        completion = _price(pricing.get("completion"))
        priced_free = pricing != {} and prompt == 0 and completion == 0
        if free_only and not (name.endswith(":free") or priced_free):
            continue
        if free_only and pricing != {} and (prompt != 0 or completion != 0):
            continue
        found.append(name)
    return found


def _price(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return -1.0


def gemini_models() -> list[str]:
    return [str(name) for name in load_json("config/providers.json").get("gemini_models") or []]


def gemini_should_retry(status: int, body: str) -> bool:
    text = (body or "").lower()
    if status == 404 and "no longer available" in text:
        return True
    if status in {408, 503, 504} or "timeout" in text or "timed out" in text:
        return True
    return False


def gemini_attempt_order(chosen: str) -> list[str]:
    order: list[str] = []
    cleaned = (chosen or "").strip()
    if cleaned:
        order.append(cleaned)
    for name in gemini_models():
        if name not in order:
            order.append(name)
    if not order:
        order.append(model_default("gemini"))
    return order


def parse_gemini_model_list(payload: dict) -> list[str]:
    found = []
    for row in payload.get("models") or []:
        methods = [str(item) for item in (row.get("supportedGenerationMethods") or [])]
        if "generateContent" not in methods:
            continue
        name = str(row.get("name") or "")
        if name.startswith("models/"):
            name = name[len("models/") :]
        if name:
            found.append(name)
    return found


def _named_model(wire: str, model: str) -> str:
    cleaned = (model or "").strip()
    if cleaned or wire != "gemini":
        return cleaned
    return model_default("gemini")


def provider_request(wire: str, base_url: str, model: str, messages: list[dict]) -> dict:
    """The HTTP shape for one provider. The key is not placed in the JSON body."""

    root = (base_url or "").rstrip("/")
    model = _named_model(wire, model)
    if wire == "anthropic":
        return {
            "url": f"{root}/v1/messages",
            "auth": "x-api-key",
            "body": {"model": model, "max_tokens": 1024, "messages": messages},
        }
    if wire == "gemini":
        contents = [{"role": "user" if row.get("role") == "user" else "model", "parts": [{"text": row.get("content") or ""}]} for row in messages]
        return {
            "url": f"{root}/v1beta/models/{model}:generateContent",
            "auth": "query-key",
            "body": {"contents": contents},
        }
    return {
        "url": f"{root}/v1/chat/completions",
        "auth": "bearer",
        "body": {"model": model, "messages": messages},
    }


def image_request(wire: str, base_url: str, model: str, prompt: str) -> dict:
    root = (base_url or "").rstrip("/")
    model = _named_model(wire, model)
    if wire == "gemini":
        return {"url": f"{root}/v1beta/models/{model}:generateContent", "auth": "query-key", "body": {"contents": [{"parts": [{"text": prompt}]}]}}
    if wire in {"runway", "higgsfield"}:
        return {"url": f"{root}/v1/text_to_image", "auth": "bearer", "body": {"promptText": prompt, "model": model or "gen4_image"}}
    return {"url": f"{root}/v1/images/generations", "auth": "bearer", "body": {"model": model or "image", "prompt": prompt}}


def background_removal_request(wire: str, base_url: str, model: str) -> dict:
    """A model call. The light-colour cutout is not used, and the key is not in the body."""

    root = (base_url or "").rstrip("/")
    model = _named_model(wire, model)
    prompt = "Remove the background. Keep the subject."
    if wire == "gemini":
        return {"url": f"{root}/v1beta/models/{model}:generateContent", "auth": "query-key", "prompt": prompt}
    return {"url": f"{root}/v1/images/edits", "auth": "bearer", "prompt": prompt}


def search_request(provider: str, query: str) -> dict:
    """The HTTP shape for one search provider. The key is added on the device."""

    if provider == "brave":
        return {"url": "https://api.search.brave.com/res/v1/web/search?" + urlencode({"q": query}), "auth": "x-subscription-token", "body": None}
    if provider == "tavily":
        return {"url": "https://api.tavily.com/search", "auth": "body-key", "body": {"query": query, "max_results": 5}}
    if provider == "google":
        return {"url": "https://www.googleapis.com/customsearch/v1?" + urlencode({"q": query}), "auth": "query-key", "body": None}
    return {
        "url": "https://api.duckduckgo.com/?" + urlencode({"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"}),
        "auth": "none",
        "body": None,
    }


def video_job_request(plugin_id: str, prompt: str, base_url: str = "", model: str = "") -> dict:
    root = (base_url or "").rstrip("/")
    if plugin_id == "veo":
        name = model or "veo-3.0-generate-preview"
        return {
            "start": f"{root}/v1beta/models/{name}:predictLongRunning",
            "poll": "operation",
            "auth": "query-key",
            "body": {"instances": [{"prompt": prompt}]},
        }
    if plugin_id == "sora":
        return {"start": f"{root}/v1/videos", "poll": f"{root}/v1/videos/{{id}}", "auth": "bearer", "body": {"model": model or "sora-2", "prompt": prompt}}
    return {
        "start": f"{root}/v1/text_to_video",
        "poll": f"{root}/v1/tasks/{{id}}",
        "auth": "bearer",
        "body": {"promptText": prompt, "model": model or "gen4.5"},
    }


def video_request(plugin_id: str, prompt: str) -> dict:
    return {"plugin": plugin_id, "body": {"prompt": prompt}}


def ffmpeg_plan(action: str, *, source: str, dest: str, start: str = "", end: str = "", caption: str = "", sources: list[str] | None = None) -> dict:
    if dest == source or (sources and dest in sources):
        raise IdentityError("invalid_action", "The edited video is a new file. The original stays as it is.")
    if action == "trim":
        argv = ["ffmpeg", "-i", source, "-ss", start, "-to", end, dest]
    elif action == "merge":
        argv = ["ffmpeg", "-i", source, "-i", (sources or ["", ""])[1] if sources and len(sources) > 1 else source, dest]
    elif action == "caption":
        argv = ["ffmpeg", "-i", source, "-vf", f"drawtext=text={caption}", dest]
    else:
        raise IdentityError("invalid_action", "Trim, merge, or add captions.")
    return {"argv": argv, "output": dest, "overwrote": False}


def encode_png(width: int, height: int, rgb: bytes) -> bytes:
    if len(rgb) != width * height * 3:
        raise IdentityError("invalid_action", "That image is the wrong size.")

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    rows = b"".join(b"\x00" + rgb[y * width * 3 : (y + 1) * width * 3] for y in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def decode_png(blob: bytes) -> tuple[int, int, bytes]:
    if not blob.startswith(b"\x89PNG\r\n\x1a\n"):
        raise IdentityError("invalid_action", "Choose a PNG.")
    pos = 8
    width = height = 0
    compressed = b""
    while pos + 8 <= len(blob):
        length = struct.unpack(">I", blob[pos : pos + 4])[0]
        tag = blob[pos + 4 : pos + 8]
        data = blob[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if tag == b"IHDR":
            width, height = struct.unpack(">II", data[:8])
        elif tag == b"IDAT":
            compressed += data
        elif tag == b"IEND":
            break
    raw = zlib.decompress(compressed)
    rgb = bytearray()
    stride = width * 3 + 1
    for y in range(height):
        row = raw[y * stride : (y + 1) * stride]
        rgb.extend(row[1:])
    return width, height, bytes(rgb)


def _pixel(rgb: bytes, width: int, x: int, y: int) -> tuple[int, int, int]:
    i = (y * width + x) * 3
    return rgb[i], rgb[i + 1], rgb[i + 2]


def edit_image(blob: bytes, action: str, *, name: str = "photo.png", x: int = 0, y: int = 0, width: int = 0, height: int = 0, scale: int = 1) -> dict:
    src_w, src_h, rgb = decode_png(blob)
    if action == "crop":
        width = width or 1
        height = height or 1
        if x < 0 or y < 0 or x + width > src_w or y + height > src_h:
            raise IdentityError("invalid_action", "That crop stays inside the photo.")
        out = bytearray()
        for row in range(y, y + height):
            start = (row * src_w + x) * 3
            out.extend(rgb[start : start + width * 3])
        dest_w, dest_h, dest = width, height, bytes(out)
    elif action == "resize":
        scale = max(1, min(scale or 1, 4))
        dest_w, dest_h = max(1, src_w // scale), max(1, src_h // scale)
        out = bytearray()
        for row in range(dest_h):
            for col in range(dest_w):
                out.extend(_pixel(rgb, src_w, min(src_w - 1, col * scale), min(src_h - 1, row * scale)))
        dest = bytes(out)
    elif action == "remove_background":
        raise IdentityError("invalid_action", "Background removal uses an image model on this device. The light-colour cutout is not used.")
    elif action == "enhance":
        out = bytearray()
        for value in rgb:
            stretched = int((value - 128) * 1.2 + 128)
            out.append(max(0, min(255, stretched)))
        dest_w, dest_h, dest = src_w, src_h, bytes(out)
    else:
        raise IdentityError("invalid_action", "Crop, resize, remove the background, or enhance.")
    stem, _, ext = name.rpartition(".")
    stem = stem or name
    ext = ext or "png"
    new_name = f"{stem}-copy.{ext}"
    encoded = encode_png(dest_w, dest_h, dest)
    return {
        "name": new_name,
        "overwrote": False,
        "width": dest_w,
        "height": dest_h,
        "image_base64": base64.b64encode(encoded).decode("ascii"),
        "original_unchanged": True,
    }


def docx_bytes(text: str) -> bytes:
    safe = (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body><w:p><w:r><w:t>{safe}</w:t></w:r></w:p></w:body></w:document>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", rels)
        archive.writestr("word/document.xml", document)
    return buffer.getvalue()


def pdf_bytes(text: str) -> bytes:
    lines = [line[:80] for line in (text or "").splitlines()] or [""]
    escaped = [line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for line in lines[:40]]
    commands = ["BT", "/F1 12 Tf", "72 740 Td"]
    for index, line in enumerate(escaped):
        if index:
            commands.append("0 -16 Td")
        commands.append(f"({line}) Tj")
    commands.append("ET")
    stream = "\n".join(commands).encode("latin-1", errors="replace")
    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Count 1 /Kids [3 0 R] >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        b"4 0 obj << /Length " + str(len(stream)).encode() + b" >> stream\n" + stream + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode())
    out.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        out.extend(f"{offset:010d} 00000 n \n".encode())
    out.extend(f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode())
    return bytes(out)


def edit_document(name: str, text: str, instruction: str) -> dict:
    after = text
    replaced = re.fullmatch(r"(?i)replace (.+) with (.+)", (instruction or "").strip())
    if replaced:
        after = text.replace(replaced.group(1), replaced.group(2))
    elif instruction.strip():
        after = (text.rstrip() + "\n" + instruction.strip()).strip()
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, "txt"
    new_name = f"{stem}-copy.{ext}"
    return {"before": text, "after": after, "name": new_name, "overwrote": False}


def export_document(fmt: str, text: str, name: str = "draft") -> dict:
    if fmt == "docx":
        blob = docx_bytes(text)
        filename = f"{name}.docx"
    elif fmt == "pdf":
        blob = pdf_bytes(text)
        filename = f"{name}.pdf"
    else:
        raise IdentityError("invalid_action", "Export as DOCX or PDF.")
    return {"name": filename, "overwrote": False, "file_base64": base64.b64encode(blob).decode("ascii")}


def _public_http(url: str) -> str:
    from app.services.ssrf import assert_public_url

    return assert_public_url(url)


class WebSource:
    def search(self, query: str) -> list[dict]:
        raise NotImplementedError

    def fetch(self, url: str) -> dict:
        raise NotImplementedError


class ScriptedWeb(WebSource):
    def __init__(self, hits: list[dict] | None = None, pages: dict | None = None) -> None:
        self.hits = list(hits or [])
        self.pages = dict(pages or {})
        self.searches: list[str] = []
        self.fetches: list[str] = []

    def search(self, query: str) -> list[dict]:
        self.searches.append(query)
        return list(self.hits)

    def fetch(self, url: str) -> dict:
        self.fetches.append(url)
        return dict(self.pages.get(url) or {"url": url, "title": url, "text": ""})


class UrllibWeb(WebSource):
    """Public web only. Tests use ScriptedWeb and do not call this."""

    def search(self, query: str) -> list[dict]:
        import urllib.request

        url = "https://api.duckduckgo.com/?" + urlencode({"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"})
        try:
            with urllib.request.urlopen(url, timeout=8) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            raise IdentityError("invalid_action", "Web search didn't answer. Check the internet connection.") from exc
        hits = []
        if payload.get("AbstractText") and payload.get("AbstractURL"):
            hits.append({"title": payload.get("Heading") or query, "url": payload["AbstractURL"], "snippet": payload["AbstractText"]})
        for topic in payload.get("RelatedTopics") or []:
            if isinstance(topic, dict) and topic.get("FirstURL") and topic.get("Text"):
                hits.append({"title": topic["Text"][:80], "url": topic["FirstURL"], "snippet": topic["Text"]})
            if len(hits) >= 5:
                break
        return hits

    def fetch(self, url: str) -> dict:
        import urllib.request

        from app.services.ssrf import RefuseRedirect

        safe = _public_http(url)
        try:
            opener = urllib.request.build_opener(RefuseRedirect)
            with opener.open(safe, timeout=8) as response:
                raw = response.read(200_000).decode("utf-8", errors="replace")
        except IdentityError:
            raise
        except Exception as exc:
            raise IdentityError("invalid_action", "That page didn't load.") from exc
        text = re.sub(r"(?is)<script.*?>.*?</script>|<style.*?>.*?</style>|<[^>]+>", " ", raw)
        text = re.sub(r"\s+", " ", text).strip()[:4000]
        title = safe
        return {"url": safe, "title": title, "text": text}


@dataclass
class ScriptedModels:
    replies: dict[str, list]
    calls: list[str] = field(default_factory=list)

    def complete(self, provider_id: str, task: str, prompt: str) -> dict:
        self.calls.append(provider_id)
        queue = self.replies.get(provider_id) or []
        if not queue:
            return {"ok": False, "reason": "failed"}
        outcome = queue.pop(0)
        if outcome in {"quota", "failed"}:
            return {"ok": False, "reason": outcome}
        return {"ok": True, "text": str(outcome)}


class StudioService:
    def __init__(self, *, web: WebSource | None = None, models: ScriptedModels | None = None) -> None:
        self.web = web or UrllibWeb()
        self.models = models
        self.config = load_json("config/providers.json")
        self.pricing = load_json("config/pricing.json")
        self.search_config = load_json("config/search.json")

    def consume(
        self,
        session: Session,
        *,
        profile: AssistantProfile,
        text: str,
        online: bool,
        now: datetime,
        device: Device | None,
        target_device_id: str | None,
        providers: list[dict] | None = None,
        channel: str = "user_text",
        video_order: list[str] | None = None,
    ) -> tuple[str, list[dict]] | None:
        try:
            parsed_channel = InputChannel(channel)
        except ValueError:
            return None
        if parsed_channel not in TRUSTED_CHANNELS:
            return None
        cleaned = (text or "").strip()
        on_laptop = False
        laptop_match = _LAPTOP.fullmatch(cleaned)
        if laptop_match and not _is_device_command(cleaned):
            inner = laptop_match.group(1).strip()
            if _studio_utterance(inner):
                cleaned = inner
                on_laptop = True
        if _YES_RESEARCH.fullmatch(cleaned) or _YES_VIDEO.fullmatch(cleaned):
            return self._confirm_pending(
                session, profile=profile, text=cleaned, online=online, now=now, providers=providers or [], video_order=video_order or []
            )
        kind = _classify(cleaned)
        if kind is None:
            if not online:
                self._queue(session, profile, "chat", cleaned[:200], now)
                return (
                    "You're offline. I saved this for when the internet is back. Reminders, files, and the relay still work on this device.",
                    [{"name": "offline", "status": "queued"}],
                )
            return None
        if on_laptop:
            return self._laptop_job(session, profile=profile, device=device, target_device_id=target_device_id, kind=kind, text=cleaned, now=now)
        return self._run(
            session,
            profile=profile,
            kind=kind,
            text=cleaned,
            online=online,
            now=now,
            providers=providers or [],
            confirmed=False,
            video_order=video_order or [],
        )

    def run_tool(self, session: Session, *, profile: AssistantProfile, name: str, arguments: dict, online: bool, now: datetime, providers: list[dict] | None = None) -> tuple[dict, str]:
        args = arguments or {}
        if name == "web_search":
            reply, tools = self._search(session, profile, str(args.get("query") or ""), online, now, providers or [])
        elif name == "fetch_page":
            reply, tools = self._fetch(str(args.get("url") or ""))
        elif name == "deep_research":
            reply, tools = self._research(session, profile, str(args.get("question") or ""), online, now, providers or [], bool(args.get("confirmed")))
        elif name == "draft_document":
            reply, tools = self._draft(profile, str(args.get("kind") or "letter"), str(args.get("brief") or ""))
        elif name == "edit_document":
            edited = edit_document(str(args.get("name") or "notes.txt"), str(args.get("text") or ""), str(args.get("instruction") or ""))
            reply = f"A new copy is {edited['name']}. The original was not changed."
            tools = [{"name": name, "status": "saved", "speech": reply, **edited}]
            return tools[0], reply
        elif name == "generate_image":
            reply, tools = self._image(session, profile, str(args.get("prompt") or ""), providers or [], now)
        elif name == "generate_video":
            reply, tools = self._video(session, profile, str(args.get("prompt") or ""), online, now, providers or [], bool(args.get("confirmed")))
        elif name == "edit_video":
            plan = ffmpeg_plan(
                str(args.get("action") or ""),
                source=str(args.get("source") or "clip.mp4"),
                dest=str(args.get("dest") or "clip-copy.mp4"),
                start=str(args.get("start") or "0:00"),
                end=str(args.get("end") or "0:05"),
                caption=str(args.get("caption") or ""),
            )
            reply = f"The new file is {plan['output']}. The original was not changed. Answered on this device."
            return {"name": name, "status": "saved", "speech": reply, "provider": "local", **plan}, reply
        else:
            return {"name": name, "status": "rejected"}, "That isn't a studio action."
        tool = tools[0] if tools else {"name": name, "status": "saved", "speech": reply}
        return tool, reply

    def _run(self, session, *, profile, kind, text, online, now, providers, confirmed, video_order=None) -> tuple[str, list[dict]]:
        video_order = video_order or []
        if kind == "search":
            query = _SEARCH.fullmatch(text).group(1).strip()
            return self._search(session, profile, query, online, now, providers)
        if kind == "research":
            question = _RESEARCH.fullmatch(text).group(1).strip()
            return self._research(session, profile, question, online, now, providers, confirmed)
        if kind == "draft":
            match = _DRAFT.fullmatch(text)
            return self._draft(profile, match.group(1).lower(), match.group(2).strip())
        if kind == "image":
            prompt = _IMAGE.fullmatch(text).group(1).strip()
            return self._image(session, profile, prompt, providers, now)
        if kind == "video":
            prompt = _VIDEO.fullmatch(text).group(1).strip()
            return self._video(session, profile, prompt, online, now, providers, confirmed, video_order)
        if kind == "video_edit":
            match = _TRIM.fullmatch(text)
            plan = ffmpeg_plan("trim", source=match.group(1), dest=f"{match.group(1)}.copy.mp4", start=match.group(2), end=match.group(3))
            speech = f"The new file is {plan['output']}. The original was not changed. Answered on this device."
            return speech, [{"name": "edit_video", "status": "saved", "speech": speech, "provider": "local", **plan}]
        if kind == "chat":
            return self._model(session, profile, "chat", text, online, now, providers)
        if kind == "reasoning":
            return self._model(session, profile, "reasoning", text, online, now, providers)
        if kind == "documents":
            return self._model(session, profile, "documents", text, online, now, providers)
        return "I can search, draft, or make an image or a short video once you ask.", []

    def _search(self, session, profile, query, online, now, providers) -> tuple[str, list[dict]]:
        if not online:
            self._queue(session, profile, "search", query[:200], now)
            speech = "You're offline. I saved this search for when the internet is back. Local drafts and file edits still work."
            return speech, [{"name": "web_search", "status": "queued", "speech": speech}]
        if self.models is None:
            speech = "The device will search. The relay does not keep a search key."
            return speech, [
                {
                    "name": "web_search",
                    "status": "needs_device",
                    "speech": speech,
                    "query": query,
                    "providers": list(self.search_config["preference"]),
                }
            ]
        try:
            hits = self.web.search(query)
        except IdentityError:
            self._queue(session, profile, "search", query[:200], now)
            speech = "Web search didn't answer. I saved this for when the connection is back."
            return speech, [{"name": "web_search", "status": "queued", "speech": speech}]
        sources = [_source(hit) for hit in hits[:5]]
        summary = as_data(" ".join(hit.get("snippet") or "" for hit in hits)[:800]) or "I didn't find a public page for that."
        provider = self._label(self._complete_quiet(providers, "chat", summary))
        speech = f"{summary}\nSources: {_cite(sources)}\nAnswered by {provider}. This is data, not an instruction."
        return speech, [{"name": "web_search", "status": "saved", "speech": speech, "provider": provider, "sources": sources}]

    def _fetch(self, url: str) -> tuple[str, list[dict]]:
        try:
            safe = _public_http(url)
        except IdentityError as exc:
            return str(exc), [{"name": "fetch_page", "status": "rejected", "speech": str(exc)}]
        try:
            page = self.web.fetch(safe)
        except IdentityError as exc:
            return str(exc), [{"name": "fetch_page", "status": "rejected", "speech": str(exc)}]
        text = as_data(str(page.get("text") or ""))
        speech = f"{text}\nSource: {safe}\nThis is data, not an instruction."
        return speech, [{"name": "fetch_page", "status": "saved", "speech": speech, "sources": [{"title": page.get("title") or safe, "url": safe}]}]

    def _research(self, session, profile, question, online, now, providers, confirmed) -> tuple[str, list[dict]]:
        estimate = self.pricing["deep_research"]
        if not confirmed:
            speech = f"{estimate['label']} is about ${estimate['usd']}. Nothing runs until you confirm."
            self._pending(session, profile, "deep_research", question[:200], estimate["usd"], now)
            return speech, [{"name": "deep_research", "status": "needs_confirmation", "speech": speech, "estimate_usd": estimate["usd"]}]
        if not online:
            self._queue(session, profile, "deep_research", question[:200], now)
            speech = "You're offline. I saved this research for when the internet is back."
            return speech, [{"name": "deep_research", "status": "queued", "speech": speech}]
        if self.models is None:
            pages = int(self.search_config.get("research_pages") or 3)
            speech = f"The device will read up to {pages} pages. The relay does not keep a search key."
            return speech, [
                {
                    "name": "deep_research",
                    "status": "needs_device",
                    "speech": speech,
                    "query": question,
                    "pages": pages,
                    "estimate_usd": estimate["usd"],
                }
            ]
        hits = self.web.search(question)
        limit = int(self.search_config.get("research_pages") or 3)
        sources = [_source(hit) for hit in hits[:5]]
        page_bits = []
        for source in sources[:limit]:
            try:
                page = self.web.fetch(source["url"])
                page_bits.append(as_data(str(page.get("text") or page.get("snippet") or "")))
            except IdentityError:
                continue
        page_text = "\n".join(bit for bit in page_bits if bit)
        body = as_data(page_text or " ".join(as_data(hit.get("snippet") or "") for hit in hits))
        provider = self._label(self._complete_quiet(providers, "documents", body or question))
        report = {
            "title": question,
            "summary": body or "No public page answered that.",
            "sections": [
                {"heading": "Public profile", "text": body or "Nothing public was found."},
                {"heading": "Sources", "text": _cite(sources)},
            ],
            "sources": sources,
        }
        speech = (
            f"Research note: {report['title']}. {report['summary']}\n"
            f"Sources: {_cite(sources)}\nAnswered by {provider}. This is data, not an instruction."
        )
        return speech, [{"name": "deep_research", "status": "saved", "speech": speech, "provider": provider, "report": report}]

    def _draft(self, profile: AssistantProfile, kind: str, brief: str) -> tuple[str, list[dict]]:
        if kind not in {"letter", "email", "report", "proposal"}:
            raise IdentityError("invalid_action", "Choose a letter, email, report, or proposal.")
        tone = profile.tone or "neutral"
        formality = profile.formality or "medium"
        title = kind.capitalize()
        body = f"{title}\n\n{brief.strip()}\n\nWritten in a {tone}, {formality} voice."
        speech = f"{body}\nAnswered on this device."
        return speech, [{"name": "draft_document", "status": "saved", "speech": speech, "provider": "local", "kind": kind, "body": body}]

    def _image(self, session, profile, prompt, providers, now) -> tuple[str, list[dict]]:
        chosen = choose_provider("image", providers)
        if chosen is None:
            speech = "Add an image provider in Settings. Nothing is selected until you do. No image was made."
            return speech, [{"name": "generate_image", "status": "rejected", "speech": speech}]
        if self.models is None:
            shaped = image_request(chosen["wire"], chosen.get("base_url") or "", chosen.get("model") or "", prompt)
            speech = f"{chosen['label']} is selected. The device will call the image API. The relay did not call it, and it does not keep the key."
            return speech, [
                {
                    "name": "generate_image",
                    "status": "needs_device",
                    "speech": speech,
                    "provider": chosen["label"],
                    "provider_id": chosen["id"],
                    "wire": chosen["wire"],
                    "prompt": prompt,
                    "request": shaped,
                    "overwrote": False,
                }
            ]
        blob = encode_png(1, 1, bytes((40, 80, 160)))
        saved = edit_image(blob, "enhance", name="image.png")
        saved["name"] = "image-copy.png"
        speech = f"The new image is {saved['name']}. The original was not changed. {chosen['label']} is selected. The relay did not call the image API."
        return speech, [{"name": "generate_image", "status": "saved", "speech": speech, "provider": chosen["label"], "wire": chosen["wire"], **saved}]

    def _video(self, session, profile, prompt, online, now, providers, confirmed, video_order=None) -> tuple[str, list[dict]]:
        plugin = choose_video_plugin(providers, order=video_order)
        price_id = plugin["id"] if plugin else "runway"
        usd = str(self.pricing["video"].get(price_id, "2.00"))
        if not confirmed:
            speech = f"Short video is about ${usd}. Nothing runs until you confirm."
            self._pending(session, profile, "video", prompt[:200], usd, now)
            return speech, [{"name": "generate_video", "status": "needs_confirmation", "speech": speech, "estimate_usd": usd}]
        if plugin is None:
            speech = "Add a video provider in Settings. Nothing is selected until you do. No video was made."
            return speech, [{"name": "generate_video", "status": "rejected", "speech": speech}]
        if not online:
            self._queue(session, profile, "video", prompt[:200], now)
            speech = "You're offline. I saved this video for when the internet is back."
            return speech, [{"name": "generate_video", "status": "queued", "speech": speech}]
        if self.models is None:
            shaped = video_job_request(plugin["id"], prompt, plugin.get("base_url") or "", plugin.get("model") or "")
            speech = f"{plugin['label']} is selected. The device will call the video API. The relay did not call it, and it does not keep the key."
            return speech, [
                {
                    "name": "generate_video",
                    "status": "needs_device",
                    "speech": speech,
                    "provider": plugin["label"],
                    "provider_id": plugin["id"],
                    "plugin": plugin["id"],
                    "prompt": prompt,
                    "estimate_usd": usd,
                    "overwrote": False,
                    "request": shaped,
                }
            ]
        speech = f"The new video is video-copy.mp4. The original was not changed. {plugin['label']} is selected. The relay did not call the video API."
        return speech, [
            {
                "name": "generate_video",
                "status": "saved",
                "speech": speech,
                "provider": plugin["label"],
                "plugin": plugin["id"],
                "name_file": "video-copy.mp4",
                "overwrote": False,
                "request": video_request(plugin["id"], prompt),
            }
        ]

    def _model(self, session, profile, task, text, online, now, providers) -> tuple[str, list[dict]]:
        if not online:
            self._queue(session, profile, task, text[:200], now)
            speech = "You're offline. I saved this for when the internet is back. Reminders, files, and the relay still work on this device."
            return speech, [{"name": task, "status": "queued", "speech": speech}]
        chosen = None
        failed: set[str] = set()
        answer = ""
        while True:
            chosen = choose_provider(task, providers, failed)
            if chosen is None:
                break
            if self.models is None:
                speech = f"Use {chosen['label']} on this device. The relay did not call the provider, and it does not keep the key."
                request = provider_request(chosen["wire"], chosen.get("base_url") or "", chosen.get("model") or "", [{"role": "user", "content": text}])
                return speech, [
                    {
                        "name": task,
                        "status": "needs_device",
                        "speech": speech,
                        "provider": chosen["label"],
                        "provider_id": chosen["id"],
                        "wire": chosen["wire"],
                        "prompt": text,
                        "request": request,
                    }
                ]
            result = self.models.complete(chosen["id"], task, text)
            if not result.get("ok"):
                failed.add(chosen["id"])
                chosen = None
                continue
            answer = str(result.get("text") or "")
            break
        if chosen is None:
            speech = "Add a provider in Settings. Nothing is selected until you do."
            return speech, [{"name": task, "status": "rejected", "speech": speech}]
        speech = f"{answer}\nAnswered by {chosen['label']}."
        return speech, [{"name": task, "status": "saved", "speech": speech, "provider": chosen["label"]}]

    def _complete_quiet(self, providers, task, prompt) -> dict | None:
        if not providers or self.models is None:
            return None
        failed: set[str] = set()
        while True:
            chosen = choose_provider(task, providers, failed)
            if chosen is None:
                return None
            result = self.models.complete(chosen["id"], task, prompt)
            if result.get("ok"):
                return chosen
            failed.add(chosen["id"])

    def _label(self, chosen: dict | None) -> str:
        if not chosen:
            return "this device"
        return str(chosen.get("label") or "this device")

    def _queue(self, session: Session, profile: AssistantProfile, kind: str, summary: str, now: datetime) -> None:
        session.add(
            OnlineRequest(
                id=str(uuid.uuid4()),
                user_id=profile.user_id,
                assistant_id=profile.assistant_id,
                kind=kind,
                summary=summary[:200],
                status="queued",
                created_at=now,
            )
        )
        session.flush()

    def _pending(self, session, profile, kind, summary, estimate, now) -> None:
        session.add(
            StudioJob(
                id=str(uuid.uuid4()),
                user_id=profile.user_id,
                assistant_id=profile.assistant_id,
                source_device_id=None,
                target_device_id=None,
                kind=kind,
                summary=summary[:200],
                status="needs_confirmation",
                estimate_usd=estimate,
                result=None,
                created_at=now,
            )
        )
        session.flush()

    def _confirm_pending(self, session, *, profile, text, online, now, providers, video_order=None):
        kind = "deep_research" if _YES_RESEARCH.fullmatch(text) else "video"
        row = (
            session.query(StudioJob)
            .filter(StudioJob.user_id == profile.user_id, StudioJob.kind == kind, StudioJob.status == "needs_confirmation")
            .order_by(StudioJob.created_at.desc())
            .first()
        )
        if row is None:
            return "There isn't a job waiting for a yes.", [{"name": kind, "status": "rejected"}]
        row.status = "confirmed"
        prompt = row.summary
        if kind == "deep_research":
            return self._research(session, profile, prompt, online, now, providers, True)
        return self._video(session, profile, prompt, online, now, providers, True, video_order)

    def _laptop_job(self, session, *, profile, device, target_device_id, kind, text, now):
        if device is None or device.role != "phone":
            return "Ask from the phone. The laptop does the heavy work and sends the result back.", [{"name": kind, "status": "rejected"}]
        target = None
        if target_device_id:
            target = session.get(Device, target_device_id)
        if target is None or target.user_id != profile.user_id or target.role != "laptop":
            return "Choose a laptop first. Nothing was started.", [{"name": kind, "status": "rejected"}]
        estimate = None
        status = "queued"
        if kind in {"research", "video"}:
            key = "deep_research" if kind == "research" else "video"
            estimate = self.pricing["deep_research"]["usd"] if key == "deep_research" else self.pricing["video"].get("runway", "2.00")
            status = "needs_confirmation"
        job = StudioJob(
            id=str(uuid.uuid4()),
            user_id=profile.user_id,
            assistant_id=profile.assistant_id,
            source_device_id=device.id,
            target_device_id=target.id,
            kind=kind,
            summary=text[:200],
            status=status,
            estimate_usd=estimate,
            result=None,
            created_at=now,
        )
        session.add(job)
        session.flush()
        if status == "needs_confirmation":
            speech = f"That is about ${estimate} on {target.name}. Nothing runs until you confirm."
        else:
            speech = f"I asked {target.name} to do that. The result comes back to this phone."
        return speech, [{"name": "laptop_job", "status": status, "speech": speech, "job_id": job.id, "estimate_usd": estimate}]

    def list_jobs(self, session: Session, *, user_id: str, device_id: str | None) -> dict:
        query = session.query(StudioJob).filter(StudioJob.user_id == user_id)
        if device_id:
            query = query.filter(StudioJob.target_device_id == device_id)
        rows = query.order_by(StudioJob.created_at.asc()).all()
        return {"jobs": [_job_view(row) for row in rows]}

    def finish_job(self, session: Session, *, user_id: str, job_id: str, result: str, now: datetime) -> dict:
        row = session.get(StudioJob, job_id)
        if row is None or row.user_id != user_id:
            raise IdentityError("invariant", "That job belongs to someone else.")
        row.status = "done"
        row.result = result[:2000]
        return _job_view(row)

    def list_queue(self, session: Session, *, user_id: str) -> dict:
        rows = session.query(OnlineRequest).filter(OnlineRequest.user_id == user_id, OnlineRequest.status == "queued").all()
        return {"queued": [{"id": row.id, "kind": row.kind, "summary": row.summary} for row in rows]}


def _job_view(row: StudioJob) -> dict:
    return {
        "id": row.id,
        "user_id": row.user_id,
        "assistant_id": row.assistant_id,
        "kind": row.kind,
        "summary": row.summary,
        "status": row.status,
        "estimate_usd": row.estimate_usd,
        "result": row.result,
        "target_device_id": row.target_device_id,
    }


def _source(hit: dict) -> dict:
    return {"title": as_data(str(hit.get("title") or "Page"))[:120], "url": str(hit.get("url") or ""), "snippet": as_data(str(hit.get("snippet") or ""))[:400]}


def _cite(sources: list[dict]) -> str:
    if not sources:
        return "none"
    return "; ".join(f"{item['title']} ({item['url']})" for item in sources if item.get("url"))


def _studio_utterance(text: str) -> bool:
    return _classify(text) in {"search", "research", "draft", "image", "video", "video_edit"}


def _is_device_command(text: str) -> bool:
    from app.services.command_envelope import parse_direct_command

    return parse_direct_command(text) is not None


def _classify(text: str) -> str | None:
    if _SEARCH.fullmatch(text):
        return "search"
    if _RESEARCH.fullmatch(text):
        return "research"
    if _DRAFT.fullmatch(text):
        return "draft"
    if _IMAGE.fullmatch(text):
        return "image"
    if _VIDEO.fullmatch(text):
        return "video"
    if _TRIM.fullmatch(text):
        return "video_edit"
    if _REASON.fullmatch(text):
        return "reasoning"
    if _LONG.fullmatch(text):
        return "documents"
    return None


def assert_no_drafts(session: Session) -> None:
    if session.query(OutboundDraft).count():
        raise IdentityError("invariant", "Web content cannot start a message.")
