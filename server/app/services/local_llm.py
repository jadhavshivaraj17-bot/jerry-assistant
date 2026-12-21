"""Private-mode answers stay on this machine.

Ollama is used when it is installed. Otherwise llama.cpp can run a small
Apache-2.0 GGUF (Qwen2.5-1.5B-Instruct) after the owner consents to the download.
"""

from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path

QWEN_GGUF = "qwen2.5-1.5b-instruct-q4_k_m.gguf"
QWEN_URL = "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/" + QWEN_GGUF
NEED_MODEL = "Private mode needs a local model on this laptop. Say yes to download Qwen, or turn private mode off."
NEED_LAPTOP = "Private mode needs the laptop."

_llama = None


def answer_private(prompt: str, *, platform: str = "", opener=None, downloader=None) -> str:
    """One short spoken answer. No cloud model and no echo of the question."""

    if (platform or "").lower() == "android" and not _local_ready():
        return NEED_LAPTOP
    text = _ollama(prompt, opener=opener)
    if text:
        return text
    text = _llama_cpp(prompt)
    if text:
        return text
    if _consent():
        path = _model_path()
        if not path.is_file():
            try:
                (downloader or _download)(path)
            except Exception:
                return NEED_MODEL
        text = _llama_cpp(prompt)
        if text:
            return text
    return NEED_MODEL


def _local_ready() -> bool:
    if (os.environ.get("JERRY_OLLAMA_URL") or "").strip():
        return True
    if _gguf().is_file():
        return True
    return False


def _consent() -> bool:
    if (os.environ.get("JERRY_LOCAL_MODEL_CONSENT") or "").strip() == "1":
        return True
    root = Path(os.environ.get("JERRY_DATA_DIR") or ".")
    return (root / "allow-local-model.consent").is_file()


def _gguf() -> Path:
    chosen = (os.environ.get("JERRY_LOCAL_GGUF") or "").strip()
    if chosen:
        return Path(chosen)
    return _model_path()


def _model_path() -> Path:
    root = Path(os.environ.get("JERRY_DATA_DIR") or ".")
    return root / "models" / QWEN_GGUF


def _download(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(QWEN_URL, path)


def _ollama(prompt: str, *, opener=None) -> str:
    url = (os.environ.get("JERRY_OLLAMA_URL") or "http://127.0.0.1:11434").rstrip("/") + "/api/chat"
    model = (os.environ.get("JERRY_OLLAMA_MODEL") or "qwen2.5:1.5b").strip()
    payload = {
        "model": model,
        "stream": False,
        "messages": [
            {"role": "system", "content": "Reply in one or two short spoken sentences. No markdown."},
            {"role": "user", "content": prompt},
        ],
    }
    request = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}, method="POST")
    fetch = opener or (lambda req, timeout=4: urllib.request.urlopen(req, timeout=timeout))
    try:
        with fetch(request, timeout=4) as response:
            body = json.loads(response.read().decode())
    except Exception:
        return ""
    message = body.get("message") if isinstance(body, dict) else None
    if isinstance(message, dict):
        return str(message.get("content") or "").strip()
    return str(body.get("response") or "").strip() if isinstance(body, dict) else ""


def _llama_cpp(prompt: str) -> str:
    global _llama
    path = _gguf()
    if not path.is_file():
        return ""
    try:
        from llama_cpp import Llama
    except Exception:
        return ""
    if _llama is None:
        _llama = Llama(model_path=str(path), n_ctx=2048, verbose=False)
    try:
        result = _llama.create_chat_completion(
            messages=[
                {"role": "system", "content": "Reply in one or two short spoken sentences. No markdown."},
                {"role": "user", "content": prompt},
            ]
        )
    except Exception:
        return ""
    choices = result.get("choices") if isinstance(result, dict) else None
    if not choices:
        return ""
    return str(((choices[0].get("message") or {}).get("content")) or "").strip()
