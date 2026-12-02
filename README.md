# bb-recon

[![CI](https://github.com/benoumessad-mohamed-el-amine/bb-recon/actions/workflows/ci.yml/badge.svg)](https://github.com/benoumessad-mohamed-el-amine/bb-recon/actions/workflows/ci.yml)
![Dependencies: 0](https://img.shields.io/badge/runtime%20deps-0-brightgreen)
![Python: >=3.9](https://img.shields.io/badge/python-%3E%3D3.9-informational)
![License: MIT](https://img.shields.io/badge/license-MIT-blue)

**Scope-gated, audited bug-bounty recon with pluggable AI backends.**

bb-recon orchestrates standard recon tools (httpx, nuclei, subfinder, …) behind
three hard gates — a **scope allowlist**, a **rate limiter**, and a
**tamper-evident audit log** — and uses an LLM only for *reasoning* (triaging
findings and writing reports), never to touch targets directly.

The model backend is pluggable: a **local GPU model** (Ollama), **Claude**, or
an **offline mock**. The core has **zero dependencies** and runs fully offline,
so you can build and test the whole pipeline today without installing a model or
having internet — and swap in a real backend later by changing one flag.

> ⚠️ **Authorized use only.** bb-recon is for testing targets inside a bug-bounty
> program's published scope, or systems you own/have written permission to test.
> The scope gate refuses anything not explicitly in scope and all private ranges.

## Why it's built this way

- **The AI never attacks.** It reasons over tool output. The actual probing is
  done by battle-tested tools, each one gated before it runs.
- **Nothing acts out of scope.** Every target passes `Scope.check()` first;
  out-of-scope and private/loopback addresses are refused and logged.
- **Everything is recorded.** Each action is appended to a SHA-256 hash-chained
  log; `audit-verify` proves it wasn't edited after the fact.
- **Two-tier reasoning.** A cheap local model triages high volume; the expensive
  model (Claude) only reasons over the shortlist — cheaper and faster.

## Quick start (offline, no model, no internet)

```bash
pip install -e ".[dev]"     # zero runtime deps; [dev] adds pytest
pytest -q                   # 24 tests, all offline
python examples/demo.py     # full pipeline on captured sample output

# is this target in scope?
python -m bbrecon scope-check --scope scope.example.json https://app.example.com
python -m bbrecon scope-check --scope scope.example.json http://127.0.0.1  # refused

# which backend am I set up with?
python -m bbrecon setup

# run the recon chain (subfinder->httpx->nuclei) + AI triage.
# default backend is Claude; use mock for an offline demo, 'none' to skip recon.
python -m bbrecon run --scope scope.example.json --provider mock --tools none app.example.com

# autonomous recon agent -- the AI plans each next step (dry-run = plan only)
python -m bbrecon agent --scope scope.example.json --provider mock --dry-run app.example.com

# draft a writeup from a finding
python -m bbrecon report --provider mock "reflected XSS in q param"

# prove the audit log wasn't tampered with
python -m bbrecon audit-verify --log out/audit.log
```

## Autonomous recon agent

`bbrecon agent` runs a bounded loop where the model decides the next recon step
from what it has found so far — then folds new in-scope subdomains back into the
frontier and keeps going until it stops or hits the step budget.

The safety model is **the LLM proposes, deterministic code disposes**:

- The model may only pick from a **fixed action allowlist** (run a known recon
  tool on a host, or stop). It cannot emit a shell command, a new tool, or any
  destructive step — those aren't representable.
- Its reply is parsed strictly; anything that doesn't map to a valid action
  **fails closed to STOP**, never a guess.
- Every chosen target is re-checked by the **scope gate**, deduped, rate-limited
  and **audited** before it runs.
- A hard `--max-steps` budget bounds the loop; `--dry-run` lets it plan while
  executing nothing.

```bash
python -m bbrecon agent --scope scope.json --max-steps 8 app.example.com          # live (Claude)
python -m bbrecon agent --scope scope.json --dry-run app.example.com               # plan only
```

## Pick a backend: ball with Claude, or run local

Reasoning runs on **Claude by default**. Run `bbrecon setup` any time to see
status and the two choices:

```
[1] Ball with Claude   (recommended, nothing to install)
      export ANTHROPIC_API_KEY=sk-ant-...     # setx on Windows
      bbrecon run --scope scope.json <target>  # --provider claude is the default

[2] Run a local model  (private, offline, free, on your GPU)
      bbrecon setup --local     # installs Ollama if missing + pulls the model
      bbrecon run --provider local --scope scope.json <target>
```

| Backend | Enable | When |
|---|---|---|
| `claude` | set `ANTHROPIC_API_KEY` | **default** — deep reasoning & reports |
| `local` | `bbrecon setup --local` (Ollama) | private/offline, no API cost |
| `mock` | `--provider mock` | tests, CI, offline demos |

If Claude isn't configured, bb-recon **stops and shows the two options** — it
never silently downgrades. The `mock` backend is opt-in only.

## Architecture

```
recon tools (httpx/nuclei/...)  ->  local-GPU triage  ->  Claude deep analysis
        |                                  ^
        +-- scope gate (refuse out-of-scope / private) --+
        +-- rate limiter (politeness) --+
        +-- audit log (hash-chained) ---+
```

## Backend-tuned system prompts

Prompts live in `core/prompts.py` and are chosen per backend by
`for_provider()`. Claude gets terse instructions; the local Ollama model gets a
strict, prescriptive variant (explicit output format, "don't invent findings",
an empty-case rule) because small local models drift without it. Every variant
shares the same safety spine: in-scope only, no destructive/DoS steps, refuse
and explain otherwise.

## Two-tier triage

Recon is noisy. bb-recon shortlists deterministically **before** spending the
expensive model: findings are ranked by severity (`shortlist()` in
`core/pipeline.py`), and only the top slice is handed to the LLM. That mirrors
the local-GPU-triages / Claude-reasons split and keeps token cost down.

## Layout

```
src/bbrecon/
  providers/   base interface + mock / local(Ollama) / claude backends + factory
  core/        scope gate, audit log, rate limiter, two-tier pipeline
  recon/       tool specs (argv + output parsers) + gated/audited runner
  agent/       autonomous recon loop: planner (allowlist, fail-closed) + bounded loop
  cli.py       setup | scope-check | run | agent | report | audit-verify
tests/         24 offline unit tests
examples/      demo.py (end-to-end on captured sample output)
```

## Roadmap

- [x] Scope gate, hash-chained audit log, rate limiter
- [x] Pluggable backends (mock / local-Ollama / Claude) with offline fallback
- [x] Recon chain (subfinder → httpx → nuclei) with output parsers
- [x] Two-tier severity shortlist before LLM triage
- [x] Claude-drafted reports (`report` command)
- [x] Autonomous recon agent (allowlisted actions, fail-closed, scope+budget bounded)
- [x] CI across Python 3.11/3.12/3.13 on Linux + Windows
- [ ] Before/after demo: injection corpus vs. scope-gate refusals
- [ ] Benchmark local-triage vs Claude-triage precision

## License

MIT
