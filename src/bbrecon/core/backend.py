"""Backend resolution + the two-path setup UX.

bb-recon reasons with Claude by default. If Claude isn't configured, it does NOT
silently downgrade -- it stops and shows the two supported choices:

  1. Ball with Claude   -> set ANTHROPIC_API_KEY
  2. Run a local model  -> install Ollama and pull a model (`bbrecon setup --local`)

The offline `mock` backend still exists for tests/CI, but you have to ask for it
explicitly (`--provider mock`); it's never chosen behind your back.
"""
from __future__ import annotations

import shutil
import subprocess
import sys

from ..providers import LLMProvider, get_provider
from ..providers.claude import ClaudeProvider
from ..providers.local import LocalProvider

DEFAULT_LOCAL_MODEL = "llama3.1"

TWO_OPTIONS = """\
bb-recon needs a reasoning backend. Pick one:

  [1] Ball with Claude  (recommended, nothing to install)
        setx ANTHROPIC_API_KEY "sk-ant-..."      # Windows, new shell after
        export ANTHROPIC_API_KEY=sk-ant-...      # macOS/Linux
      then re-run with --provider claude (the default).

  [2] Run a local model on your GPU  (private, offline, free)
        bbrecon setup --local
      which installs Ollama (if missing) and pulls the model, then:
        --provider local
"""


def resolve(name: str, *, allow_mock: bool = True, **kwargs) -> LLMProvider:
    """Return a ready backend, or exit with the two-option guidance.

    `mock` is only ever returned when the user explicitly asks for it.
    """
    name = (name or "claude").lower()
    if name == "mock":
        return get_provider("mock")
    # claude / local: must be genuinely reachable -- no silent fallback
    try:
        return get_provider(name, fallback=False, **kwargs)
    except RuntimeError:
        sys.stderr.write(f"\n[{name}] backend not ready.\n\n{TWO_OPTIONS}\n")
        raise SystemExit(3)


def doctor() -> dict:
    """Report what's available so `setup` can show the right next step."""
    return {
        "claude_key": ClaudeProvider().available(),
        "ollama_installed": shutil.which("ollama") is not None,
        "ollama_running": LocalProvider().available(),
    }


def setup_local(model: str = DEFAULT_LOCAL_MODEL) -> int:
    """Install Ollama (if missing) and pull a model. Needs internet."""
    if shutil.which("ollama") is None:
        print("Ollama is not installed.")
        print("Install it from https://ollama.com/download, then re-run:")
        print(f"  bbrecon setup --local --model {model}")
        return 1
    print(f"Pulling local model {model!r} via Ollama (needs internet)...")
    proc = subprocess.run(["ollama", "pull", model], check=False)
    if proc.returncode == 0:
        print(f"Done. Run with:  bbrecon run --provider local --scope scope.json <target>")
    return proc.returncode
