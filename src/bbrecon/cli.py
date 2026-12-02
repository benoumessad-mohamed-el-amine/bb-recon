"""bb-recon CLI.

Runs fully offline with the mock provider and no tools installed:

    python -m bbrecon scope-check --scope scope.example.json https://api.example.com
    python -m bbrecon run --scope scope.example.json --provider mock api.example.com
    python -m bbrecon report --provider mock "reflected XSS in search param"
    python -m bbrecon audit-verify --log out/audit.log
"""
from __future__ import annotations

import argparse
import json
import sys

from .core.audit import AuditLog
from .core.pipeline import run as run_pipeline
from .core.pipeline import write_report
from .core.ratelimit import RateLimiter
from .core.scope import OutOfScope, Scope
from .providers import get_provider
from .recon.runner import ReconRunner

DEFAULT_CHAIN = ["subfinder", "httpx", "nuclei"]


def _load_scope(path: str) -> Scope:
    with open(path, encoding="utf-8") as f:
        return Scope.from_dict(json.load(f))


def cmd_scope_check(args) -> int:
    scope = _load_scope(args.scope)
    try:
        print(f"IN SCOPE: {scope.check(args.target)}")
        return 0
    except OutOfScope as e:
        print(f"OUT OF SCOPE: {e}", file=sys.stderr)
        return 2


def cmd_run(args) -> int:
    scope = _load_scope(args.scope)
    audit = AuditLog(args.log)
    runner = ReconRunner(scope, audit, RateLimiter(rate_per_sec=args.rate))
    provider = get_provider(args.provider, fallback=True)
    tools = args.tools.split(",") if args.tools else DEFAULT_CHAIN

    try:
        results = runner.chain(args.target, tools)
    except OutOfScope as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2

    ran = [r.tool for r in results if r.ran]
    skipped = [r.tool for r in results if not r.ran]
    out = run_pipeline(provider, audit, results)

    print(f"# target:   {args.target}")
    print(f"# provider: {out.provider}  (auto-fallback to mock when offline)")
    print(f"# tools:    ran={ran or '-'}  skipped={skipped or '-'}")
    print(f"# findings: {out.corpus_size}  shortlisted: {out.shortlist_size}\n")
    print(out.triage)
    print(f"\n# audit: {args.log}  (verify: python -m bbrecon audit-verify --log {args.log})")
    return 0


def cmd_report(args) -> int:
    provider = get_provider(args.provider, fallback=True)
    finding = args.finding
    if finding == "-":
        finding = sys.stdin.read()
    print(write_report(provider, finding))
    return 0


def cmd_audit_verify(args) -> int:
    ok = AuditLog(args.log).verify()
    print("AUDIT OK: chain intact" if ok else "AUDIT TAMPERED: chain broken")
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="bbrecon", description="Scope-gated, audited bug-bounty recon.")
    sub = p.add_subparsers(dest="cmd", required=True)

    sc = sub.add_parser("scope-check", help="test one target against the scope")
    sc.add_argument("target")
    sc.add_argument("--scope", required=True)
    sc.set_defaults(func=cmd_scope_check)

    rn = sub.add_parser("run", help="run the recon chain + AI triage on an in-scope target")
    rn.add_argument("target")
    rn.add_argument("--scope", required=True)
    rn.add_argument("--provider", default="mock", choices=["mock", "local", "claude"])
    rn.add_argument("--tools", default="", help="comma list; default subfinder,httpx,nuclei")
    rn.add_argument("--rate", type=float, default=2.0, help="max requests/sec (politeness)")
    rn.add_argument("--log", default="out/audit.log")
    rn.set_defaults(func=cmd_run)

    rp = sub.add_parser("report", help="draft a writeup from a finding ('-' reads stdin)")
    rp.add_argument("finding")
    rp.add_argument("--provider", default="mock", choices=["mock", "local", "claude"])
    rp.set_defaults(func=cmd_report)

    av = sub.add_parser("audit-verify", help="verify the audit log hash-chain")
    av.add_argument("--log", default="out/audit.log")
    av.set_defaults(func=cmd_audit_verify)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
