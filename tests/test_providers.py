from bbrecon.providers import get_provider, Message
from bbrecon.providers.mock import MockProvider


def test_mock_always_available():
    assert MockProvider().available() is True


def test_fallback_to_mock_when_offline():
    # local Ollama almost certainly not running in CI -> must fall back
    p = get_provider("local", fallback=True)
    assert p.complete([Message("user", "triage these")]).text


def test_no_fallback_raises_when_unavailable():
    import pytest

    with pytest.raises(RuntimeError):
        get_provider("claude", fallback=False)  # no API key in CI


def test_unknown_provider():
    import pytest

    with pytest.raises(ValueError):
        get_provider("gpt5")
