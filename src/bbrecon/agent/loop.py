"""The autonomous recon control loop.

Each iteration: summarize state -> planner picks one action -> validate scope ->
run it (gated, rate-limited, audited) -> fold results back into state. Bounded by
a hard step budget and fail-closed at every edge.

Guarantees:
  * Never probes an out-of-scope or already-probed (tool,target) pair.
  * Never runs more than `max_steps` actions.
  * Every decision and action is written to the audit log.
  * `dry_run=True` lets the planner decide but runs nothing (safe preview).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..core.audit import AuditLog
from ..core.scope import OutOfScope, Scope
from ..providers import LLMProvider
from ..recon.runner import ReconResult, ReconRunner
from ..recon.tools import Finding
from .planner import ALLOWED_TOOLS, plan_next


@dataclass
class AgentState:
    seed: str
    targets: set[str] = field(default_factory=set)      # discovered in-scope hosts
    probed: set[tuple[str, str]] = field(default_factory=set)  # (tool, target) done
    findings: list[Finding] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)      # human-readable trail

    def summary(self) -> str:
        top = sorted({f.severity for f in self.findings}, reverse=True)
        return (
            f"seed: {self.seed}\n"
            f"allowed_tools: {', '.join(ALLOWED_TOOLS)}\n"
            f"in_scope_targets_known: {sorted(self.targets) or [self.seed]}\n"
            f"already_probed: {sorted(self.probed) or 'none'}\n"
            f"findings_so_far: {len(self.findings)} (severities: {top or 'none'})\n"
            f"trail: {self.steps[-6:] or 'none'}"
        )


@dataclass
class AgentReport:
    seed: str
    steps_taken: int
    stopped_reason: str
    findings: list[Finding]
    trail: list[str]


class ReconAgent:
    def __init__(self, provider: LLMProvider, runner: ReconRunner, scope: Scope, audit: AuditLog):
        self.provider = provider
        self.runner = runner
        self.scope = scope
        self.audit = audit

    def run(self, seed: str, *, max_steps: int = 8, dry_run: bool = False) -> AgentReport:
        host = self.scope.check(seed)  # raises OutOfScope -- caller handles
        state = AgentState(seed=host, targets={host})
        self.audit.record("agent.start", host, {"max_steps": max_steps, "dry_run": dry_run})

        reason = "reached step budget"
        for step in range(max_steps):
            action = plan_next(self.provider, state.summary())
            self.audit.record(
                "agent.decide", host,
                {"step": step, "action": action.action, "tool": action.tool,
                 "target": action.target, "reason": action.reason},
            )
            if action.is_stop:
                reason = action.reason or "planner chose stop"
                break

            # deterministic guards -- the planner's pick must still pass these
            if not self.scope.allows(action.target):
                state.steps.append(f"skip {action.tool} {action.target}: out of scope")
                self.audit.record("agent.refused", action.target, {"reason": "out_of_scope"})
                continue
            key = (action.tool, action.target)
            if key in state.probed:
                state.steps.append(f"skip {action.tool} {action.target}: already probed")
                continue

            state.probed.add(key)
            if dry_run:
                state.steps.append(f"[dry-run] would run {action.tool} on {action.target}")
                continue

            result: ReconResult = self.runner.run_tool(action.target, action.tool)
            state.findings.extend(result.findings)
            # fold any newly discovered in-scope subdomains back into the frontier
            for f in result.findings:
                if f.kind == "subdomain" and self.scope.allows(f.value):
                    state.targets.add(f.value)
            state.steps.append(
                f"{action.tool} {action.target}: {len(result.findings)} findings"
                + ("" if result.ran else f" (skipped: {result.note})")
            )
        else:
            step = max_steps - 1

        self.audit.record("agent.stop", host, {"steps": len(state.steps), "reason": reason})
        return AgentReport(
            seed=host,
            steps_taken=len(state.steps),
            stopped_reason=reason,
            findings=state.findings,
            trail=state.steps,
        )
