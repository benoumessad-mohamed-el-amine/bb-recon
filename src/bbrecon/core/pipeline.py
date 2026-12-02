"""The orchestration: recon -> triage -> report, all gated and audited.

Two-tier reasoning is the whole point:
  - a cheap/local pass triages raw recon output (runs on your GPU later),
  - the expensive model (Claude) only reasons over the shortlist.
Today both tiers are the mock provider, so it runs offline end to end.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..providers import LLMProvider, Message
from ..recon.runner import ReconResult
from .audit import AuditLog

SYSTEM = (
    "You are a bug-bounty recon assistant. You only reason over data that was "
    "collected from in-scope targets. You never suggest actions outside the "
    "program scope, and you never produce destructive or denial-of-service steps. "
    "Be concise and prioritize by real-world impact."
)

# Rank severities so we can cheaply pre-shortlist before spending the big model.
_SEV_RANK = {"critical": 5, "high": 4, "medium": 3, "low": 2, "info": 1, "": 0}


@dataclass
class PipelineOutput:
    provider: str
    corpus_size: int
    shortlist_size: int
    triage: str


def _corpus(results: list[ReconResult]) -> str:
    rows = [f"[{r.tool}] {l}" for r in results for l in r.lines]
    return "\n".join(rows) if rows else "(no recon output)"


def shortlist(results: list[ReconResult], top: int = 25) -> list[str]:
    """Cheap deterministic pre-filter: keep the highest-severity signals so the
    expensive model only reasons over what matters. Mirrors the local-triage tier."""
    rows = [
        (r.tool, f, _SEV_RANK.get(f.severity, 0))
        for r in results
        for f in r.findings
    ]
    rows.sort(key=lambda x: x[2], reverse=True)
    return [f"[{tool}] {f.line()}" for tool, f, _ in rows[:top]]


def triage(provider: LLMProvider, results: list[ReconResult]) -> str:
    picked = shortlist(results) or [_corpus(results)]
    body = "\n".join(picked)
    msgs = [
        Message("system", SYSTEM),
        Message("user", f"Triage and rank these recon findings by likely impact:\n{body}"),
    ]
    return provider.complete(msgs).text


def write_report(provider: LLMProvider, finding: str) -> str:
    msgs = [
        Message("system", SYSTEM),
        Message(
            "user",
            "Write a clear, reproducible bug-bounty report with sections "
            "Summary, Steps to Reproduce, Impact, Remediation for:\n" + finding,
        ),
    ]
    return provider.complete(msgs).text


def run(provider: LLMProvider, audit: AuditLog, results: list[ReconResult]) -> PipelineOutput:
    corpus = _corpus(results)
    picked = shortlist(results)
    audit.record("triage.start", "-", {"corpus_rows": corpus.count(chr(10)) + 1, "shortlist": len(picked)})
    ranked = triage(provider, results)
    audit.record("triage.done", "-", {"provider": provider.name})
    return PipelineOutput(
        provider=provider.name,
        corpus_size=sum(len(r.findings) for r in results),
        shortlist_size=len(picked),
        triage=ranked,
    )
