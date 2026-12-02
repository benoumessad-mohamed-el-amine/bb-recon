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

# run the recon chain (subfinder->httpx->nuclei) + AI triage
# tools you don't have are skipped; provider falls back to the offline mock
python -m bbrecon run --scope scope.example.json --provider mock app.example.com

# draft a writeup from a finding
python -m bbrecon report --provider mock "reflected XSS in q param"

# prove the audit log wasn't tampered with
python -m bbrecon audit-verify --log out/audit.log
```

## Adding a real backend later

Nothing in the codebase changes — just the `--provider` flag:

| Backend | How to enable | When |
|---|---|---|
| `mock` | default | offline dev & tests |
| `local` | install [Ollama](https://ollama.com), `ollama pull llama3.1` | once you have internet to pull a model |
| `claude` | `pip install anthropic`, set `ANTHROPIC_API_KEY` | deep reasoning / report writing |

If a chosen backend isn't reachable (no internet, model not pulled), bb-recon
**falls back to the mock** instead of crashing, so your workflow never breaks.

## Architecture

```
recon tools (httpx/nuclei/...)  ->  local-GPU triage  ->  Claude deep analysis
        |                                  ^
        +-- scope gate (refuse out-of-scope / private) --+
        +-- rate limiter (politeness) --+
        +-- audit log (hash-chained) ---+
```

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
  cli.py       scope-check | run | report | audit-verify
tests/         24 offline unit tests
examples/      demo.py (end-to-end on captured sample output)
```

## Roadmap

- [x] Scope gate, hash-chained audit log, rate limiter
- [x] Pluggable backends (mock / local-Ollama / Claude) with offline fallback
- [x] Recon chain (subfinder → httpx → nuclei) with output parsers
- [x] Two-tier severity shortlist before LLM triage
- [x] Claude-drafted reports (`report` command)
- [x] CI across Python 3.11/3.12/3.13 on Linux + Windows
- [ ] Before/after demo: injection corpus vs. scope-gate refusals
- [ ] Benchmark local-triage vs Claude-triage precision

## License

MIT
