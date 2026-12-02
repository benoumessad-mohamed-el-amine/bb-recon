"""Provider registry / factory.

get_provider() picks a backend by name and, when `fallback` is set, silently
degrades to the mock if the requested backend isn't reachable (no internet, no
model). That's what lets you develop fully offline today.
"""
from __future__ import annotations

from .base import Completion, LLMProvider, Message
from .claude import ClaudeProvider
from .local import LocalProvider
from .mock import MockProvider

__all__ = ["Completion", "LLMProvider", "Message", "get_provider"]

_BUILDERS = {
    "mock": lambda **kw: MockProvider(),
    "local": lambda **kw: LocalProvider(**kw),
    "claude": lambda **kw: ClaudeProvider(**kw),
}


def get_provider(name: str = "mock", *, fallback: bool = True, **kwargs) -> LLMProvider:
    name = (name or "mock").lower()
    if name not in _BUILDERS:
        raise ValueError(f"unknown provider {name!r}; choose from {sorted(_BUILDERS)}")
    provider = _BUILDERS[name](**kwargs)
    if provider.available():
        return provider
    if fallback:
        return MockProvider()
    raise RuntimeError(f"provider {name!r} is not available and fallback is disabled")
