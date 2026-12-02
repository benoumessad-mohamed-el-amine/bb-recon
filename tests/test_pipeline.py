from bbrecon.core.audit import AuditLog
from bbrecon.core.pipeline import run, shortlist, write_report
from bbrecon.providers.mock import MockProvider
from bbrecon.recon.runner import ReconResult
from bbrecon.recon.tools import Finding


def _results():
    return [
        ReconResult(
            target="example.com",
            tool="nuclei",
            ran=True,
            findings=[
                Finding("example.com", "vuln", "info-leak", "info", "nuclei"),
                Finding("example.com", "vuln", "rce", "critical", "nuclei"),
                Finding("example.com", "vuln", "xss", "medium", "nuclei"),
            ],
        )
    ]


def test_shortlist_orders_by_severity():
    picked = shortlist(_results(), top=2)
    assert "rce" in picked[0]           # critical first
    assert "xss" in picked[1]           # medium next
    assert len(picked) == 2             # info dropped by top=2


def test_run_records_audit(tmp_path):
    audit = AuditLog(tmp_path / "a.log")
    out = run(MockProvider(), audit, _results())
    assert out.provider == "mock"
    assert out.corpus_size == 3
    assert out.shortlist_size == 3
    assert audit.verify()


def test_write_report_nonempty():
    assert write_report(MockProvider(), "reflected XSS").strip()
