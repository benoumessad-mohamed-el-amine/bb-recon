"""Recon runner -- wraps external tools (httpx, nuclei, subfinder, ...).

bb-recon does NOT reinvent scanners. It shells out to the standard tools, but
only after the scope gate approves the target, the rate limiter allows it, and
the action is written to the audit log. Every probe therefore passes three
checks before a single packet leaves.

Offline today: if a tool isn't installed, the runner records a "skipped" entry
and returns an empty result instead of crashing, so the pipeline still runs.
"""
from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field

from ..core.audit import AuditLog
from ..core.ratelimit import RateLimiter
from ..core.scope import OutOfScope, Scope
from .tools import TOOLS, Finding, ToolSpec


@dataclass
class ReconResult:
    target: str
    tool: str
    ran: bool
    findings: list[Finding] = field(default_factory=list)
    note: str = ""

    @property
    def lines(self) -> list[str]:
        return [f.line() for f in self.findings]


class ReconRunner:
    def __init__(self, scope: Scope, audit: AuditLog, limiter: RateLimiter | None = None):
        self.scope = scope
        self.audit = audit
        self.limiter = limiter or RateLimiter()

    def run_tool(self, target: str, tool: str) -> ReconResult:
        spec: ToolSpec | None = TOOLS.get(tool)
        if spec is None:
            raise ValueError(f"unknown tool {tool!r}; known: {sorted(TOOLS)}")

        # 1. scope gate -- refuse out-of-scope before anything else
        try:
            host = self.scope.check(target)
        except OutOfScope as e:
            self.audit.record("refused.out_of_scope", target, {"reason": str(e), "tool": tool})
            raise

        binary = shutil.which(tool)
        if binary is None:
            self.audit.record("skipped.tool_missing", host, {"tool": tool})
            return ReconResult(target=host, tool=tool, ran=False, note=f"{tool} not installed")

        # 2. politeness
        self.limiter.acquire()
        args = spec.build_args(target)
        # 3. audit, then run
        self.audit.record("probe", host, {"tool": tool, "args": args})
        try:
            proc = subprocess.run(
                [binary, *args], capture_output=True, text=True, timeout=180, check=False
            )
        except subprocess.TimeoutExpired:
            self.audit.record("probe.timeout", host, {"tool": tool})
            return ReconResult(target=host, tool=tool, ran=False, note="timeout")

        findings = spec.parse(proc.stdout, host)
        self.audit.record("probe.done", host, {"tool": tool, "findings": len(findings)})
        return ReconResult(target=host, tool=tool, ran=True, findings=findings)

    def chain(self, target: str, tools: list[str]) -> list[ReconResult]:
        """Run several tools in order, logging each. Scope is checked per tool."""
        return [self.run_tool(target, t) for t in tools]
