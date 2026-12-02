"""End-to-end demo -- runs fully offline, no tools and no model required.

Feeds captured sample tool output through the real parsing + shortlist + triage
+ audit pipeline, exactly as a live run would, but without touching any network.

    python examples/demo.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bbrecon.core.audit import AuditLog  # noqa: E402
from bbrecon.core.pipeline import run, write_report  # noqa: E402
from bbrecon.providers import get_provider  # noqa: E402
from bbrecon.recon.runner import ReconResult  # noqa: E402
from bbrecon.recon.tools import TOOLS  # noqa: E402

# Captured sample stdout, as the real tools would emit it.
HTTPX = '\n'.join([
    '{"url":"https://app.example.com","status_code":200,"title":"Login"}',
    '{"url":"https://api.example.com/v1","status_code":401,"title":"Unauthorized"}',
])
NUCLEI = '\n'.join([
    '{"template-id":"exposed-git","info":{"name":".git exposed","severity":"high"},"matched-at":"https://app.example.com/.git/"}',
    '{"template-id":"tech-detect","info":{"name":"nginx","severity":"info"},"matched-at":"https://app.example.com"}',
    '{"template-id":"cve-2023-xyz","info":{"name":"Auth bypass","severity":"critical"},"matched-at":"https://api.example.com/v1"}',
])


def main() -> int:
    target = "example.com"
    results = [
        ReconResult(target, "httpx", True, TOOLS["httpx"].parse(HTTPX, target)),
        ReconResult(target, "nuclei", True, TOOLS["nuclei"].parse(NUCLEI, target)),
    ]

    audit = AuditLog("out/demo-audit.log")
    provider = get_provider("mock")  # swap for "local" / "claude" when online

    print(f"# {sum(len(r.findings) for r in results)} findings from captured output\n")
    out = run(provider, audit, results)
    print(out.triage)
    print("\n--- sample report ---\n")
    print(write_report(provider, "critical: Auth bypass (cve-2023-xyz) at https://api.example.com/v1"))
    print(f"\n# audit chain intact: {audit.verify()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
