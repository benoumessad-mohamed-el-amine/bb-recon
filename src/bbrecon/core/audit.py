"""Tamper-evident audit log.

Every action against every target is appended as a JSON line whose hash chains
to the previous entry (SHA-256 over prev_hash + payload). If any line is edited
or removed later, verify() detects it. This gives you a defensible record of
exactly what the tool did, when, and against which in-scope target.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

GENESIS = "0" * 64


def _hash(prev: str, payload: str) -> str:
    return hashlib.sha256((prev + payload).encode()).hexdigest()


class AuditLog:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _last_hash(self) -> str:
        if not self.path.exists():
            return GENESIS
        last = GENESIS
        with self.path.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    last = json.loads(line)["hash"]
        return last

    def record(self, action: str, target: str, detail: dict | None = None) -> str:
        prev = self._last_hash()
        entry = {
            "ts": time.time(),
            "action": action,
            "target": target,
            "detail": detail or {},
            "prev": prev,
        }
        payload = json.dumps(entry, sort_keys=True)
        entry["hash"] = _hash(prev, payload)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
        return entry["hash"]

    def verify(self) -> bool:
        """True if the chain is intact (no entry edited or dropped)."""
        if not self.path.exists():
            return True
        prev = GENESIS
        with self.path.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                entry = json.loads(line)
                stored = entry.pop("hash")
                if entry["prev"] != prev:
                    return False
                if _hash(prev, json.dumps(entry, sort_keys=True)) != stored:
                    return False
                prev = stored
        return True
