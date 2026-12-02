"""Offline mock provider.

Runs with no internet and no model installed. It returns deterministic,
structured-looking output so the whole pipeline (scope gate -> triage ->
analysis -> report) can be exercised and tested end to end today.

Swap it for the Ollama/Claude provider later; nothing else changes.
"""
from __future__ import annotations

from .base import Completion, LLMProvider, Message


class MockProvider(LLMProvider):
    name = "mock"

    def available(self) -> bool:
        return True

    def complete(self, messages: list[Message], *, temperature: float = 0.2) -> Completion:
        # Inspect all messages (system prompt carries the task intent now).
        lowered = " ".join(m.content for m in messages).lower()
        if "planner" in lowered and "next step" in lowered:
            # Deterministic plan: probe the seed once with httpx, then stop. Lets
            # the agent loop be exercised offline without looping forever.
            if "already_probed: none" in lowered or "'httpx'" not in lowered:
                text = '{"action":"run_tool","tool":"httpx","target":"app.example.com",' \
                       '"reason":"probe the seed host"}'
            else:
                text = '{"action":"stop","reason":"nothing left to probe (mock)"}'
            return Completion(text=text, provider=self.name, model="mock-0")
        if "triage" in lowered or "rank" in lowered:
            text = (
                "TRIAGE (mock):\n"
                "1. /admin  - unauthenticated admin panel, HIGH\n"
                "2. /api/v1/users?id=  - possible IDOR, MEDIUM\n"
                "3. /static/  - static assets, LOW\n"
            )
        elif "report" in lowered or "writeup" in lowered:
            text = (
                "# Finding (mock)\n\n"
                "## Summary\nReflected XSS in the search parameter.\n\n"
                "## Steps to Reproduce\n1. ...\n2. ...\n\n"
                "## Impact\n...\n\n## Remediation\n..."
            )
        else:
            text = "MOCK RESPONSE: no model installed; this is deterministic placeholder reasoning."
        return Completion(text=text, provider=self.name, model="mock-0", output_tokens=len(text) // 4)
