"""The planner: turns the LLM's suggestion into ONE validated, safe action.

Safety model -- the LLM proposes, deterministic code disposes:
  * The model may ONLY choose from a fixed action allowlist (run a known recon
    tool on a target, or stop). It can never emit a shell command, a new tool,
    or a destructive step -- those simply aren't representable here.
  * The model's reply is parsed strictly. Anything that doesn't map to a valid
    action -> STOP (fail-closed), never a guess.
  * The chosen target is validated by the scope gate in the loop before it runs.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from ..providers import LLMProvider, Message
from ..recon.tools import TOOLS

ALLOWED_TOOLS = tuple(TOOLS.keys())  # subfinder, httpx, nuclei -- all non-destructive

SYSTEM = (
    "You are the planner for an autonomous bug-bounty RECON agent. You decide the "
    "single next recon step from the state given.\n"
    "HARD RULES:\n"
    "- You only do passive/active RECON with the allowed tools. You never attempt "
    "exploitation, destruction, denial-of-service, or anything out of scope.\n"
    f"- Allowed tools: {', '.join(ALLOWED_TOOLS)}.\n"
    "- Pick a target that is in scope and not already probed with that tool.\n"
    "- When nothing useful remains, choose action \"stop\".\n\n"
    "Reply with ONE JSON object and NOTHING else:\n"
    '{\"action\":\"run_tool\"|\"stop\",\"tool\":\"<allowed tool>\",'
    '\"target\":\"<host>\",\"reason\":\"<short why>\"}'
)


@dataclass
class Action:
    action: str          # "run_tool" | "stop"
    tool: str = ""
    target: str = ""
    reason: str = ""

    @property
    def is_stop(self) -> bool:
        return self.action != "run_tool"


STOP = Action(action="stop", reason="planner stopped or produced no valid action")


def _extract_json(text: str) -> dict | None:
    """Pull the first {...} block out of the reply; tolerant of chatty models."""
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start : i + 1])
                except json.JSONDecodeError:
                    return None
    return None


def plan_next(provider: LLMProvider, state_summary: str) -> Action:
    """Ask the model for the next step and return a validated Action (fail-closed)."""
    msgs = [Message("system", SYSTEM), Message("user", f"STATE:\n{state_summary}\n\nNext step?")]
    raw = provider.complete(msgs, temperature=0.1).text
    obj = _extract_json(raw)
    if not isinstance(obj, dict):
        return STOP
    if obj.get("action") != "run_tool":
        return Action(action="stop", reason=str(obj.get("reason", "stop")))
    tool = str(obj.get("tool", "")).strip().lower()
    target = str(obj.get("target", "")).strip().lower()
    # validate against the allowlist; anything off-list fails closed to STOP
    if tool not in ALLOWED_TOOLS or not target:
        return STOP
    return Action(action="run_tool", tool=tool, target=target, reason=str(obj.get("reason", "")))
