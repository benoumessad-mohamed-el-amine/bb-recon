import pytest

from bbrecon.agent.loop import ReconAgent
from bbrecon.agent.planner import STOP, Action, _extract_json, plan_next
from bbrecon.core.audit import AuditLog
from bbrecon.core.ratelimit import RateLimiter
from bbrecon.core.scope import OutOfScope, Scope
from bbrecon.providers.base import Completion, LLMProvider, Message
from bbrecon.providers.mock import MockProvider
from bbrecon.recon.runner import ReconRunner


class ScriptedProvider(LLMProvider):
    """Returns canned replies in order -- lets us drive the planner precisely."""
    name = "scripted"

    def __init__(self, replies):
        self._replies = list(replies)

    def available(self):
        return True

    def complete(self, messages, *, temperature=0.2):
        text = self._replies.pop(0) if self._replies else '{"action":"stop"}'
        return Completion(text=text, provider=self.name, model="s")


# ---- planner: fail-closed parsing -----------------------------------------

def test_extract_json_from_chatty_reply():
    assert _extract_json('sure! {"action":"stop"} ok')["action"] == "stop"


def test_plan_rejects_unknown_tool():
    p = ScriptedProvider(['{"action":"run_tool","tool":"sqlmap","target":"x.example.com"}'])
    assert plan_next(p, "state").action == "stop"  # off-allowlist -> STOP


def test_plan_rejects_garbage():
    assert plan_next(ScriptedProvider(["not json at all"]), "state") is STOP


def test_plan_accepts_valid_action():
    p = ScriptedProvider(['{"action":"run_tool","tool":"httpx","target":"a.example.com","reason":"r"}'])
    a = plan_next(p, "state")
    assert a.action == "run_tool" and a.tool == "httpx" and a.target == "a.example.com"


# ---- loop: bounded + scope-safe -------------------------------------------

@pytest.fixture
def agent(tmp_path):
    scope = Scope(in_scope=["*.example.com"], block_private=True)
    audit = AuditLog(tmp_path / "a.log")
    runner = ReconRunner(scope, audit, RateLimiter(rate_per_sec=1000))
    return ReconAgent(MockProvider(), runner, scope, audit), audit


def test_seed_out_of_scope_refused(agent):
    ag, _ = agent
    with pytest.raises(OutOfScope):
        ag.run("evil.com")


def test_loop_is_bounded_and_audited(agent):
    ag, audit = agent
    rep = ag.run("app.example.com", max_steps=5, dry_run=True)
    assert rep.steps_taken <= 5
    assert audit.verify()


def test_agent_never_probes_out_of_scope(agent, monkeypatch):
    ag, _ = agent
    # force the planner to keep proposing an out-of-scope target
    monkeypatch.setattr(
        "bbrecon.agent.loop.plan_next",
        lambda *a, **k: Action("run_tool", "httpx", "evil.com", "x"),
    )
    rep = ag.run("app.example.com", max_steps=3, dry_run=True)
    assert all("out of scope" in s for s in rep.trail)  # every attempt refused
