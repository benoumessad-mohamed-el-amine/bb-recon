"""LLM provider interface.

Everything in bb-recon talks to a model through this one interface. The local
model, Claude, and the offline mock are all just implementations of it, so you
can build and test today with the mock and swap in a real backend later by
changing one line of config -- no other code changes.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class Message:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass
class Completion:
    text: str
    provider: str
    model: str
    # token counts are best-effort; the mock reports 0
    input_tokens: int = 0
    output_tokens: int = 0


class LLMProvider(ABC):
    """A reasoning backend. Implementations must be side-effect free: they
    reason over text, they never touch the network targets themselves."""

    name: str = "base"

    @abstractmethod
    def complete(self, messages: list[Message], *, temperature: float = 0.2) -> Completion:
        ...

    @abstractmethod
    def available(self) -> bool:
        """True if this provider can actually be reached right now.

        Lets the app degrade gracefully when there's no internet and no local
        model installed -- it falls back to the mock instead of crashing.
        """
        ...
