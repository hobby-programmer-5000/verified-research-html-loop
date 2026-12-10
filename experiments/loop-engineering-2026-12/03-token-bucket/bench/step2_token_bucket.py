"""Token bucket rate limiter.

Spec: loop/01-research/spec.md. A bucket starts full (AC-1), refills linearly up
to `burst` (AC-2), and grants a request only when enough tokens are present
(AC-3); refusals change no state, as in golang.org/x/time/rate (ledger src-1).
Unlike src-1, the last-update time never moves backwards (D-3).
"""
from __future__ import annotations

import math
import threading
import time
from numbers import Real
from typing import Callable, Hashable


def _positive(name: str, value: object) -> float:
    if type(value) is float or type(value) is int:  # fast path: skips the ABC isinstance machinery
        value = float(value)
        if value > 0 and value != math.inf:  # false for nan, 0, negatives and +inf
            return value
        raise ValueError(f"{name} must be finite and > 0, got {value!r}")
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}")
    value = float(value)
    if not (math.isfinite(value) and value > 0):
        raise ValueError(f"{name} must be finite and > 0, got {value!r}")
    return value


def _time(value: object) -> float:
    """A time value (D-2): a finite real number of seconds."""
    if type(value) is float or type(value) is int:  # fast path, same checks as below
        value = float(value)
        if value - value == 0.0:  # false only for nan and +-inf
            return value
        raise ValueError(f"time must be finite, got {value!r}")
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"time must be a real number, got {type(value).__name__}")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"time must be finite, got {value!r}")
    return value


class TokenBucket:
    """A single token bucket; safe to share between threads."""

    __slots__ = ("rate", "burst", "_tokens", "_last", "_clock", "_lock")

    def __init__(self, rate: float, burst: float, *, clock: Callable[[], float] = time.monotonic):
        self.rate = _positive("rate", rate)
        self.burst = _positive("burst", burst)
        self._clock = clock
        self._tokens = self.burst
        self._last = _time(clock())
        self._lock = threading.Lock()

    def _tokens_at(self, now: float) -> float:
        if now <= self._last:
            return self._tokens
        return min(self.burst, self._tokens + (now - self._last) * self.rate)

    def available(self, now: float | None = None) -> float:
        with self._lock:
            return self._tokens_at(_time(self._clock() if now is None else now))

    @classmethod
    def _trusted(cls, rate: float, burst: float, now: float, clock: Callable[[], float]) -> "TokenBucket":
        """Construct from already-validated parameters (used by KeyedLimiter)."""
        b = cls.__new__(cls)
        b.rate, b.burst, b._clock = rate, burst, clock
        b._tokens, b._last, b._lock = burst, now, threading.Lock()
        return b

    def try_acquire(self, n: float = 1, now: float | None = None) -> bool:
        n = _positive("n", n)
        with self._lock:
            now = _time(self._clock() if now is None else now)
            tokens = self._tokens_at(now)
            if n <= self.burst and tokens >= n:
                self._tokens = tokens - n
                if now > self._last:
                    self._last = now
                return True
            return False


class KeyedLimiter:
    """One token bucket per key (e.g. per client), created on first use."""

    __slots__ = ("rate", "burst", "_clock", "_buckets", "_lock")

    def __init__(self, rate: float, burst: float, *, clock: Callable[[], float] = time.monotonic):
        self.rate = _positive("rate", rate)
        self.burst = _positive("burst", burst)
        self._clock = clock
        self._buckets: dict[Hashable, TokenBucket] = {}
        self._lock = threading.Lock()

    def __len__(self) -> int:
        return len(self._buckets)

    def try_acquire(self, key: Hashable, n: float = 1, now: float | None = None) -> bool:
        n = _positive("n", n)
        now = _time(self._clock() if now is None else now)
        burst = self.burst
        # Decide while still holding the limiter lock: otherwise evict_idle could drop this
        # (full) bucket between lookup and use, and a later call would get a fresh full one.
        # These buckets are private to the limiter and only touched under self._lock, so the
        # decision is inlined here (TokenBucket's arithmetic: AC-2, AC-3, D-3) without the bucket lock.
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = TokenBucket._trusted(self.rate, burst, now, self._clock)
                self._buckets[key] = bucket
            last = bucket._last
            if now <= last:
                tokens = bucket._tokens
            else:
                tokens = min(burst, bucket._tokens + (now - last) * self.rate)
            if n <= burst and tokens >= n:
                bucket._tokens = tokens - n
                if now > last:
                    bucket._last = now
                return True
            return False

    def evict_idle(self, now: float | None = None) -> int:
        """Drop buckets that are full at `now`; such a bucket is identical to a fresh one (D-5)."""
        now = _time(self._clock() if now is None else now)
        with self._lock:
            idle = [k for k, b in self._buckets.items() if b.available(now) >= self.burst]
            for k in idle:
                del self._buckets[k]
        return len(idle)
