"""Declarative specs for the external recon tools bb-recon drives.

Each ToolSpec says how to build the argv for a target and how to parse the
tool's stdout into normalized Finding objects. bb-recon never invents its own
scanner -- it orchestrates these standard tools, and every invocation still
passes the scope gate, rate limiter and audit log in runner.py.

Parsers are pure functions of a text blob, so they're unit-tested offline with
captured sample output -- no tool install needed to test the parsing layer.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class Finding:
    target: str
    kind: str            # "subdomain" | "http" | "vuln"
    value: str           # host / url / template-id
    severity: str = "info"  # info | low | medium | high | critical
    source: str = ""     # which tool produced it
    extra: dict = field(default_factory=dict)

    def line(self) -> str:
        sev = f"[{self.severity}] " if self.severity != "info" else ""
        return f"{sev}{self.kind}: {self.value}".strip()


def _parse_subfinder(out: str, target: str) -> list[Finding]:
    return [
        Finding(target=target, kind="subdomain", value=h.strip(), source="subfinder")
        for h in out.splitlines()
        if h.strip()
    ]


def _parse_httpx(out: str, target: str) -> list[Finding]:
    findings: list[Finding] = []
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        # httpx -json emits one JSON object per line; fall back to plain text
        try:
            obj = json.loads(line)
            url = obj.get("url") or obj.get("input") or ""
            findings.append(
                Finding(
                    target=target,
                    kind="http",
                    value=url,
                    source="httpx",
                    extra={
                        "status": obj.get("status_code"),
                        "title": obj.get("title"),
                        "tech": obj.get("tech") or obj.get("technologies"),
                    },
                )
            )
        except json.JSONDecodeError:
            findings.append(Finding(target=target, kind="http", value=line, source="httpx"))
    return findings


def _parse_nuclei(out: str, target: str) -> list[Finding]:
    findings: list[Finding] = []
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            info = obj.get("info", {})
            findings.append(
                Finding(
                    target=target,
                    kind="vuln",
                    value=obj.get("template-id") or info.get("name", "finding"),
                    severity=(info.get("severity") or "info").lower(),
                    source="nuclei",
                    extra={"matched": obj.get("matched-at"), "name": info.get("name")},
                )
            )
        except json.JSONDecodeError:
            findings.append(Finding(target=target, kind="vuln", value=line, source="nuclei"))
    return findings


@dataclass
class ToolSpec:
    name: str
    build_args: Callable[[str], list[str]]
    parse: Callable[[str, str], list[Finding]]


TOOLS: dict[str, ToolSpec] = {
    "subfinder": ToolSpec(
        name="subfinder",
        build_args=lambda t: ["-d", t, "-silent"],
        parse=_parse_subfinder,
    ),
    "httpx": ToolSpec(
        name="httpx",
        build_args=lambda t: ["-u", t, "-json", "-silent", "-title", "-status-code", "-tech-detect"],
        parse=_parse_httpx,
    ),
    "nuclei": ToolSpec(
        name="nuclei",
        build_args=lambda t: ["-u", t, "-jsonl", "-silent"],
        parse=_parse_nuclei,
    ),
}
