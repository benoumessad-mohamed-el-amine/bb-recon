"""bb-recon CLI.

Reasoning runs on Claude by default. If Claude isn't configured you get two
choices (ball with Claude, or install a local model) -- see `bbrecon setup`.
The offline `mock` backend is opt-in (`--provider mock`) for tests/demos.

    python -m bbrecon setup
    python -m bbrecon scope-check --scope scope.example.json https://api.example.com
    python -m bbrecon run --scope scope.example.json api.example.com          # Claude
    python -m bbrecon run --scope scope.example.json --provider local api.example.com
    python -m bbrecon report "reflected XSS in q param"
    python -m bbrecon audit-verify --log out/audit.log
"""
from __future__ import annotations

import argparse
import json
import sys

from .agent import ReconAgent
from .core.audit import AuditLog
from .core.backend import DEFAULT_LOCAL_MODEL, TWO_OPTIONS, doctor, resolve, setup_local
from .core.pipeline import run as run_pipeline
from .core.pipeline import write_report
from .core.ratelimit import RateLimiter
from .core.scope import OutOfScope, Scope
from .recon.runner import ReconRunner

DEFAULT_CHAIN = ["subfinder", "httpx", "nuclei"]
PROVIDERS = ["claude", "local", "mock"]


def _load_scope(path: str) -> Scope:
    with open(path, encoding="utf-8") as f:
        return Scope.from_dict(json.load(f))


def _tool_list(arg: str) -> list[str]:
    # default chain when unset; "none" to skip recon (offline triage only)
    if arg is None:
        return DEFAULT_CHAIN
    arg = arg.strip().lower()
    if arg in ("", "none"):
        return []
    return [t.strip() for t in arg.split(",") if t.strip()]


def cmd_setup(args) -> int:
    if args.local:
        return setup_local(args.model)
    state = doctor()
    print("bb-recon backend status:")
    print(f"  Claude (ANTHROPIC_API_KEY set): {state['claude_key']}")
    print(f"  Ollama installed:               {state['ollama_installed']}")
    print(f"  Ollama running:                 {state['ollama_running']}\n")
    print(TWO_OPTIONS)
    return 0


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
    provider = resolve(args.provider)  # exits with guidance if not ready
    tools = _tool_list(args.tools)

    try:
        results = runner.chain(args.target, tools)
    except OutOfScope as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2

    ran = [r.tool for r in results if r.ran]
    skipped = [r.tool for r in results if not r.ran]
    out = run_pipeline(provider, audit, results)

    print(f"# target:   {args.target}")
    print(f"# provider: {out.provider}")
    print(f"# tools:    ran={ran or '-'}  skipped={skipped or '-'}")
    print(f"# findings: {out.corpus_size}  shortlisted: {out.shortlist_size}\n")
    print(out.triage)
    print(f"\n# audit: {args.log}  (verify: python -m bbrecon audit-verify --log {args.log})")
    return 0


def cmd_agent(args) -> int:
    scope = _load_scope(args.scope)
    audit = AuditLog(args.log)
    runner = ReconRunner(scope, audit, RateLimiter(rate_per_sec=args.rate))
    provider = resolve(args.provider)
    agent = ReconAgent(provider, runner, scope, audit)

    try:
        rep = agent.run(args.target, max_steps=args.max_steps, dry_run=args.dry_run)
    except OutOfScope as e:
        print(f"refused: seed {e}", file=sys.stderr)
        return 2

    mode = "DRY-RUN (nothing executed)" if args.dry_run else "LIVE"
    print(f"# agent [{mode}]  seed: {rep.seed}  provider: {provider.name}")
    print(f"# steps: {rep.steps_taken}  stopped: {rep.stopped_reason}")
    print(f"# findings: {len(rep.findings)}\n")
    for i, s in enumerate(rep.trail, 1):
        print(f"{i:>2}. {s}")
    print(f"\n# audit: {args.log}")
    return 0


def cmd_report(args) -> int:
    provider = resolve(args.provider)
    finding = sys.stdin.read() if args.finding == "-" else args.finding
    print(write_report(provider, finding))
    return 0


def cmd_audit_verify(args) -> int:
    ok = AuditLog(args.log).verify()
    print("AUDIT OK: chain intact" if ok else "AUDIT TAMPERED: chain broken")
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="bbrecon", description="Scope-gated, audited bug-bounty recon.")
    sub = p.add_subparsers(dest="cmd", required=True)

    st = sub.add_parser("setup", help="show backend status + the two run options")
    st.add_argument("--local", action="store_true", help="install Ollama model for local runs")
    st.add_argument("--model", default=DEFAULT_LOCAL_MODEL)
    st.set_defaults(func=cmd_setup)

    sc = sub.add_parser("scope-check", help="test one target against the scope")
    sc.add_argument("target")
    sc.add_argument("--scope", required=True)
    sc.set_defaults(func=cmd_scope_check)

    rn = sub.add_parser("run", help="run the recon chain + AI triage on an in-scope target")
    rn.add_argument("target")
    rn.add_argument("--scope", required=True)
    rn.add_argument("--provider", default="claude", choices=PROVIDERS)
    rn.add_argument("--tools", default=None, help="comma list; 'none' to skip recon; default subfinder,httpx,nuclei")
    rn.add_argument("--rate", type=float, default=2.0, help="max requests/sec (politeness)")
    rn.add_argument("--log", default="out/audit.log")
    rn.set_defaults(func=cmd_run)

    ag = sub.add_parser("agent", help="autonomous recon loop: the AI plans each next step (gated)")
    ag.add_argument("target", help="seed host (must be in scope)")
    ag.add_argument("--scope", required=True)
    ag.add_argument("--provider", default="claude", choices=PROVIDERS)
    ag.add_argument("--max-steps", type=int, default=8, dest="max_steps")
    ag.add_argument("--dry-run", action="store_true", dest="dry_run",
                    help="let the AI plan but run no tools (safe preview)")
    ag.add_argument("--rate", type=float, default=2.0)
    ag.add_argument("--log", default="out/audit.log")
    ag.set_defaults(func=cmd_agent)

    rp = sub.add_parser("report", help="draft a writeup from a finding ('-' reads stdin)")
    rp.add_argument("finding")
    rp.add_argument("--provider", default="claude", choices=PROVIDERS)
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
