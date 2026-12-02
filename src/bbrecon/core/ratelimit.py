"""Token-bucket rate limiter -- politeness so we never hammer a target.

Keeps requests under a per-second cap even if the program allows more; being a
good citizen is part of staying in-scope.
"""
from __future__ import annotations

import threading
import time


class RateLimiter:
    def __init__(self, rate_per_sec: float = 2.0, burst: int = 2):
        self.rate = max(rate_per_sec, 0.01)
        self.capacity = max(burst, 1)
        self._tokens = float(self.capacity)
        self._last = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        with self._lock:
            now = time.monotonic()
            self._tokens = min(self.capacity, self._tokens + (now - self._last) * self.rate)
            self._last = now
            if self._tokens < 1.0:
                wait = (1.0 - self._tokens) / self.rate
                time.sleep(wait)
                self._tokens = 0.0
            else:
                self._tokens -= 1.0
