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
        last = messages[-1].content if messages else ""
        # Cheap heuristic so output varies with input and tests can assert on it.
        lowered = last.lower()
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
