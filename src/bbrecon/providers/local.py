"""Local-GPU provider (Ollama).

STUB until you have stable internet to pull a model. The HTTP shape is already
written against Ollama's /api/chat so that "later" is just: install Ollama,
`ollama pull <model>`, and set provider=local in the config. No code change.

`available()` returns False when Ollama isn't reachable, so the app falls back
to the mock automatically -- you can keep building offline right now.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

from .base import Completion, LLMProvider, Message


class LocalProvider(LLMProvider):
    name = "local"

    def __init__(self, model: str = "llama3.1", host: str = "http://127.0.0.1:11434", timeout: float = 120.0):
        self.model = model
        self.host = host.rstrip("/")
        self.timeout = timeout

    def available(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.host}/api/tags", timeout=2.0) as r:
                return r.status == 200
        except (urllib.error.URLError, OSError):
            return False

    def complete(self, messages: list[Message], *, temperature: float = 0.2) -> Completion:
        payload = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "options": {"temperature": temperature},
        }
        req = urllib.request.Request(
            f"{self.host}/api/chat",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            data = json.loads(r.read())
        text = data.get("message", {}).get("content", "")
        return Completion(
            text=text,
            provider=self.name,
            model=self.model,
            input_tokens=data.get("prompt_eval_count", 0),
            output_tokens=data.get("eval_count", 0),
        )
