import pytest

from bbrecon.core.audit import AuditLog
from bbrecon.core.ratelimit import RateLimiter
from bbrecon.core.scope import OutOfScope, Scope
from bbrecon.recon.runner import ReconRunner


@pytest.fixture
def runner(tmp_path):
    scope = Scope(in_scope=["*.example.com"], block_private=True)
    audit = AuditLog(tmp_path / "a.log")
    return ReconRunner(scope, audit, RateLimiter(rate_per_sec=1000))


def test_out_of_scope_is_refused_and_logged(runner):
    with pytest.raises(OutOfScope):
        runner.run_tool("evil.com", "httpx")
    assert runner.audit.verify()


def test_missing_tool_skips_not_crashes(runner):
    # 'httpx' almost certainly not installed in CI -> skipped, no exception
    res = runner.run_tool("app.example.com", "httpx")
    assert res.ran is False
    assert "not installed" in res.note or res.note == "timeout"


def test_unknown_tool_rejected(runner):
    with pytest.raises(ValueError):
        runner.run_tool("app.example.com", "sqlmap")
