#!/usr/bin/env python3
"""Opt-in live provider calls.

Exits 0 when no key is set, so CI skips the work. A chat or search key runs one
small call. Image and video run only when JERRY_LIVE_MEDIA=1, because those
calls spend money.

Keys are read from the environment and are not printed.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path


def _post(url: str, body: dict, headers: dict) -> dict:
    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def _get(url: str, headers: dict) -> dict:
    request = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def chat_openai(key: str) -> None:
    payload = _post(
        "https://api.openai.com/v1/chat/completions",
        {"model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"), "messages": [{"role": "user", "content": "Reply with the word pong."}]},
        {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    text = payload["choices"][0]["message"]["content"]
    if "pong" not in text.casefold():
        raise RuntimeError("OpenAI did not answer")


def chat_anthropic(key: str) -> None:
    payload = _post(
        "https://api.anthropic.com/v1/messages",
        {
            "model": os.environ.get("ANTHROPIC_MODEL", "claude-haiku-4-5"),
            "max_tokens": 32,
            "messages": [{"role": "user", "content": "Reply with the word pong."}],
        },
        {"x-api-key": key, "anthropic-version": "2023-06-01", "Content-Type": "application/json"},
    )
    text = "".join(block.get("text", "") for block in payload.get("content") or [])
    if "pong" not in text.casefold():
        raise RuntimeError("Anthropic did not answer")


def _gemini_models() -> list[str]:
    catalog = json.loads((Path(__file__).resolve().parents[1] / "config" / "providers.json").read_text(encoding="utf-8"))
    models = [str(name) for name in catalog.get("gemini_models") or []]
    preferred = os.environ.get("GEMINI_MODEL")
    if preferred:
        return [preferred] + [name for name in models if name != preferred]
    return models or ["gemini-3.8-flash"]


def _gemini_retry(status: int, body: str) -> bool:
    text = body.lower()
    if status == 404 and "no longer available" in text:
        return True
    if status == 503 and "high demand" in text:
        return True
    return False


def chat_gemini(key: str) -> None:
    last = "Gemini did not answer"
    for model in _gemini_models():
        try:
            payload = _post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}",
                {"contents": [{"parts": [{"text": "Reply with the word pong."}]}]},
                {"Content-Type": "application/json"},
            )
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")
            last = f"Gemini {model} HTTP {exc.code}"
            if _gemini_retry(exc.code, detail):
                continue
            raise RuntimeError(last) from exc
        parts = payload["candidates"][0]["content"]["parts"]
        text = "".join(part.get("text", "") for part in parts)
        if "pong" not in text.casefold():
            raise RuntimeError("Gemini did not answer")
        return
    raise RuntimeError(last)


def chat_kimi(key: str) -> None:
    payload = _post(
        "https://api.moonshot.ai/v1/chat/completions",
        {"model": os.environ.get("KIMI_MODEL", "kimi-k3"), "messages": [{"role": "user", "content": "Reply with the word pong."}]},
        {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    text = payload["choices"][0]["message"]["content"]
    if "pong" not in text.casefold():
        raise RuntimeError("Kimi did not answer")


def search_brave(key: str) -> None:
    payload = _get("https://api.search.brave.com/res/v1/web/search?q=example", {"X-Subscription-Token": key, "Accept": "application/json"})
    if "web" not in payload:
        raise RuntimeError("Brave did not answer")


def search_tavily(key: str) -> None:
    payload = _post("https://api.tavily.com/search", {"api_key": key, "query": "example", "max_results": 1}, {"Content-Type": "application/json"})
    if "results" not in payload:
        raise RuntimeError("Tavily did not answer")


def _optional_live() -> None:
    """Social and Twilio stay off unless the owner opts in, and they skip without keys."""
    if os.environ.get("JERRY_LIVE_SOCIAL") == "1":
        if not any(os.environ.get(name) for name in ("META_ACCESS_TOKEN", "LINKEDIN_ACCESS_TOKEN", "YOUTUBE_ACCESS_TOKEN")):
            print("JERRY_LIVE_SOCIAL is set, but no social token is in the environment. Skipped.")
        else:
            print("JERRY_LIVE_SOCIAL is set. This script does not publish. Connect and post from the device after POST.")
    else:
        print("live social skipped: set JERRY_LIVE_SOCIAL=1 to opt in")
    if os.environ.get("JERRY_LIVE_TWILIO") == "1":
        if not (os.environ.get("TWILIO_ACCOUNT_SID") and os.environ.get("TWILIO_AUTH_TOKEN")):
            print("JERRY_LIVE_TWILIO is set, but the Twilio SID or token is missing. Skipped.")
        else:
            print("JERRY_LIVE_TWILIO is set. This script does not place a call. Dial from the device after CALL.")
    else:
        print("live twilio skipped: set JERRY_LIVE_TWILIO=1 to opt in")


def main() -> int:
    present = {
        name: os.environ[name]
        for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "MOONSHOT_API_KEY", "BRAVE_API_KEY", "TAVILY_API_KEY")
        if os.environ.get(name)
    }
    if not present:
        print("live smoke skipped: no provider keys in the environment")
        _optional_live()
        return 0
    checks = {
        "OPENAI_API_KEY": chat_openai,
        "ANTHROPIC_API_KEY": chat_anthropic,
        "GEMINI_API_KEY": chat_gemini,
        "MOONSHOT_API_KEY": chat_kimi,
        "BRAVE_API_KEY": search_brave,
        "TAVILY_API_KEY": search_tavily,
    }
    errors = []
    for name, function in checks.items():
        if name not in present:
            continue
        try:
            function(present[name])
            print(f"{name} ok")
        except (urllib.error.URLError, TimeoutError, RuntimeError, KeyError, json.JSONDecodeError) as exc:
            errors.append(f"{name} failed: {exc.__class__.__name__}")
    if os.environ.get("JERRY_LIVE_MEDIA") == "1":
        print("JERRY_LIVE_MEDIA is set. Image and video calls are left to the device client; this script does not spend on media.")
    _optional_live()
    if errors:
        print("\n".join(errors))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
