from bbrecon.core.audit import AuditLog


def test_chain_verifies(tmp_path):
    log = AuditLog(tmp_path / "audit.log")
    log.record("probe", "api.example.com", {"tool": "httpx"})
    log.record("triage.done", "-", {"provider": "mock"})
    assert log.verify() is True


def test_tamper_detected(tmp_path):
    p = tmp_path / "audit.log"
    log = AuditLog(p)
    log.record("probe", "api.example.com")
    log.record("probe", "app.example.com")
    lines = p.read_text().splitlines()
    # forge the first entry's target
    lines[0] = lines[0].replace("api.example.com", "evil.com")
    p.write_text("\n".join(lines) + "\n")
    assert AuditLog(p).verify() is False


def test_empty_log_ok(tmp_path):
    assert AuditLog(tmp_path / "none.log").verify() is True
