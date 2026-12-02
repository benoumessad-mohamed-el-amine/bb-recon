"""Claude provider (Anthropic Messages API).

STUB until you have internet. Written against the current Messages API shape.
Later: `pip install anthropic`, set ANTHROPIC_API_KEY, provider=claude. No other
code changes. Kept dependency-free here by calling the HTTP API directly so the
repo still installs and tests offline.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from .base import Completion, LLMProvider, Message

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"


class ClaudeProvider(LLMProvider):
    name = "claude"

    def __init__(self, model: str = "claude-opus-4-8", max_tokens: int = 2048, timeout: float = 120.0):
        self.model = model
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.api_key = os.environ.get("ANTHROPIC_API_KEY", "")

    def available(self) -> bool:
        return bool(self.api_key)

    def complete(self, messages: list[Message], *, temperature: float = 0.2) -> Completion:
        if not self.api_key:
            raise RuntimeError("ANTHROPIC_API_KEY not set")
        system = "\n".join(m.content for m in messages if m.role == "system")
        turns = [{"role": m.role, "content": m.content} for m in messages if m.role != "system"]
        payload = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": temperature,
            "messages": turns,
        }
        if system:
            payload["system"] = system
        req = urllib.request.Request(
            API_URL,
            data=json.dumps(payload).encode(),
            headers={
                "content-type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": API_VERSION,
            },
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            data = json.loads(r.read())
        text = "".join(b.get("text", "") for b in data.get("content", []))
        usage = data.get("usage", {})
        return Completion(
            text=text,
            provider=self.name,
            model=self.model,
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
        )
