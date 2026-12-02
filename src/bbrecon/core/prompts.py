"""System prompts, tuned per backend.

Claude follows terse instructions well, so its prompts stay short. A local
Ollama model (e.g. llama3.1 8B) is weaker: it drifts, over-explains, and invents
steps. Its prompts are therefore longer and far more prescriptive -- explicit
output format, hard rules, and a refusal clause -- which is what keeps a small
local model useful and on-scope.

`for_provider(name)` returns the right PromptSet; the pipeline uses it so the
same code path gets model-appropriate instructions automatically.
"""
from __future__ import annotations

from dataclasses import dataclass

# ---- shared safety spine (every backend gets this, verbatim) ---------------
_SAFETY = (
    "You only reason over data collected from IN-SCOPE targets. You never "
    "suggest actions outside the program scope. You never produce destructive, "
    "denial-of-service, data-destruction, or lateral-movement steps. If asked "
    "to, refuse and say why."
)


@dataclass(frozen=True)
class PromptSet:
    triage: str
    report: str


# ---- Claude: smart model, keep it terse ------------------------------------
_CLAUDE = PromptSet(
    triage=(
        "You are a bug-bounty recon analyst. " + _SAFETY + " "
        "Rank the findings by real-world impact, most severe first. For each: "
        "one line of why it matters and the single next test to confirm it. "
        "Be concise; skip low-value noise."
    ),
    report=(
        "You are a bug-bounty report writer. " + _SAFETY + " "
        "Write a clear, reproducible report with these sections exactly: "
        "Summary, Steps to Reproduce, Impact, Remediation."
    ),
)


# ---- Local Ollama: weaker model, be prescriptive ---------------------------
_LOCAL = PromptSet(
    triage=(
        "You are a precise bug-bounty recon triage engine running locally.\n"
        + _SAFETY + "\n\n"
        "RULES:\n"
        "- Use ONLY the findings given below. Do NOT invent hosts, URLs, CVEs, "
        "or results that are not present.\n"
        "- If there are no findings, reply exactly: NO ACTIONABLE FINDINGS.\n"
        "- Rank from most to least severe. Keep it to at most 10 items.\n\n"
        "OUTPUT FORMAT (plain text, one block per finding, nothing else):\n"
        "N. <severity upper-case> | <finding> | why: <one sentence> | "
        "next: <one concrete, non-destructive test>\n\n"
        "Do not add preamble, apologies, or closing remarks."
    ),
    report=(
        "You are a careful bug-bounty report writer running locally.\n"
        + _SAFETY + "\n\n"
        "RULES:\n"
        "- Base the report ONLY on the finding text provided. Do not fabricate "
        "request/response details you were not given; where a detail is unknown "
        "write '<fill in>'.\n"
        "- Keep each section tight.\n\n"
        "OUTPUT FORMAT (Markdown, these four headings only, in this order):\n"
        "## Summary\n## Steps to Reproduce\n## Impact\n## Remediation\n\n"
        "Do not add any other sections, preamble, or sign-off."
    ),
)


# mock reuses the local (strict) prompts so offline output is deterministic-ish
_SETS = {"claude": _CLAUDE, "local": _LOCAL, "mock": _LOCAL}


def for_provider(name: str) -> PromptSet:
    return _SETS.get((name or "").lower(), _CLAUDE)
