"""OpenAI-compatible chat. The key is a request header, never a stored field."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from app.config_loader import load_json
from app.errors import IdentityError


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass(frozen=True)
class LlmTurn:
    content: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)


class OpenAiCompatibleClient:
    """One HTTP call to {base_url}/v1/chat/completions. No provider is hard-coded."""

    def complete(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        messages: list[dict],
        tools: list[dict] | None,
    ) -> LlmTurn:
        from app.services.ssrf import RefuseRedirect, assert_public_url

        safe = assert_public_url(base_url.strip(), https_only=True)
        path = str(load_json("config/llm.json").get("chat_path") or "/v1/chat/completions")
        if not path.startswith("/"):
            path = "/" + path
        url = safe.rstrip("/") + path
        body: dict = {"model": model, "messages": messages}
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        else:
            body["tool_choice"] = "none"
        raw = json.dumps(body).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=raw,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        opener = urllib.request.build_opener(RefuseRedirect)
        try:
            with opener.open(request, timeout=30) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise IdentityError(
                "invalid_action",
                "The language model didn't answer. Check the base URL, model, and API key.",
            ) from exc
        return parse_turn(payload)


def parse_turn(payload: dict) -> LlmTurn:
    choices = payload.get("choices") if isinstance(payload, dict) else None
    if not choices:
        raise IdentityError("invalid_action", "The language model didn't answer. Check the base URL, model, and API key.")
    message = (choices[0] or {}).get("message") or {}
    calls: list[ToolCall] = []
    for item in message.get("tool_calls") or []:
        function = item.get("function") or {}
        name = str(function.get("name") or "")
        raw_args = function.get("arguments") if function.get("arguments") is not None else item.get("arguments")
        if isinstance(raw_args, str):
            try:
                parsed = json.loads(raw_args) if raw_args else {}
            except json.JSONDecodeError:
                parsed = {}
        elif isinstance(raw_args, dict):
            parsed = raw_args
        else:
            parsed = {}
        if name:
            calls.append(ToolCall(id=str(item.get("id") or name), name=name, arguments=parsed))
    content = message.get("content")
    return LlmTurn(content=content if isinstance(content, str) else None, tool_calls=calls)


class ScriptedLlm:
    """A fake model for tests. It never opens a network connection."""

    def __init__(self, turns: list[LlmTurn]) -> None:
        self.turns = list(turns)
        self.calls: list[dict] = []

    def complete(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        messages: list[dict],
        tools: list[dict] | None,
    ) -> LlmTurn:
        self.calls.append(
            {
                "base_url": base_url,
                "api_key": api_key,
                "model": model,
                "messages": messages,
                "tools": tools,
            }
        )
        if not self.turns:
            raise IdentityError("invalid_action", "The language model didn't answer. Check the base URL, model, and API key.")
        return self.turns.pop(0)
