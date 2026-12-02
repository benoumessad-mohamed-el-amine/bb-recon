import pytest

from bbrecon.cli import _tool_list
from bbrecon.core.backend import resolve


def test_mock_is_explicit_only():
    # mock must be returned only when asked for by name
    assert resolve("mock").name == "mock"


def test_claude_without_key_exits_with_guidance(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(SystemExit) as e:
        resolve("claude")
    assert e.value.code == 3


def test_tool_list_default_and_none():
    assert _tool_list(None) == ["subfinder", "httpx", "nuclei"]
    assert _tool_list("none") == []
    assert _tool_list("") == []
    assert _tool_list("httpx, nuclei") == ["httpx", "nuclei"]
