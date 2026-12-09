"""P² streaming quantile estimator (Jain & Chlamtac 1985).

Spec: loop/01-research/spec.md. Follows the Classic strategy of the Perfolizer
implementation (ledger src-2): desired marker positions are recomputed from the
count each step, and markers are adjusted 1->3 for p >= 0.5, 3->1 otherwise.
"""
from __future__ import annotations

import math
from numbers import Real
from typing import Iterable


def _check_probability(p: object) -> float:
    if isinstance(p, bool) or not isinstance(p, Real):
        raise TypeError(f"p must be a real number, got {type(p).__name__}")
    p = float(p)
    if not 0.0 < p < 1.0:
        raise ValueError(f"p must satisfy 0 < p < 1, got {p!r}")
    return p


def _check_observation(x: object) -> float:
    if isinstance(x, bool) or not isinstance(x, Real):
        raise TypeError(f"observation must be a real number, got {type(x).__name__}")
    try:
        x = float(x)
    except OverflowError:
        raise ValueError("observation is too large for a float") from None
    if not math.isfinite(x):
        raise ValueError(f"observation must be finite, got {x!r}")
    return x


class P2Quantile:
    """Estimate one quantile of a stream in constant memory."""

    __slots__ = ("_p", "_q", "_n", "_ns", "_count", "_order")

    def __init__(self, p: float):
        self._p = _check_probability(p)
        self._q = [0.0] * 5      # marker heights
        self._n = [0] * 5        # marker positions (0-based)
        self._ns = [0.0] * 5     # desired positions
        self._count = 0
        self._order = (1, 2, 3) if self._p >= 0.5 else (3, 2, 1)

    @property
    def p(self) -> float:
        return self._p

    @property
    def count(self) -> int:
        return self._count

    def add(self, x: float) -> None:
        x = _check_observation(x)
        q, n, ns, p = self._q, self._n, self._ns, self._p
        count = self._count
        if count < 5:
            q[count] = x
            self._count = count + 1
            if count == 4:
                q.sort()
                n[:] = [0, 1, 2, 3, 4]
                ns[:] = [0, 2 * p, 4 * p, 2 + 2 * p, 4]
            return
        if x < q[0]:
            q[0] = x
            k = 0
        elif x < q[1]:
            k = 0
        elif x < q[2]:
            k = 1
        elif x < q[3]:
            k = 2
        elif x < q[4]:
            k = 3
        else:
            q[4] = x
            k = 3
        for i in range(k + 1, 5):
            n[i] += 1
        ns[1] = count * p / 2
        ns[2] = count * p
        ns[3] = count * (1 + p) / 2
        ns[4] = count
        for i in self._order:
            self._adjust(i)
        self._count = count + 1

    def _adjust(self, i: int) -> None:
        q, n = self._q, self._n
        d = self._ns[i] - n[i]
        if (d >= 1 and n[i + 1] - n[i] > 1) or (d <= -1 and n[i - 1] - n[i] < -1):
            s = 1 if d > 0 else -1
            qs = q[i] + s / (n[i + 1] - n[i - 1]) * (
                (n[i] - n[i - 1] + s) * (q[i + 1] - q[i]) / (n[i + 1] - n[i])
                + (n[i + 1] - n[i] - s) * (q[i] - q[i - 1]) / (n[i] - n[i - 1]))
            if q[i - 1] < qs < q[i + 1]:
                q[i] = qs
            else:
                q[i] = q[i] + s * (q[i + s] - q[i]) / (n[i + s] - n[i])
            n[i] += s

    def extend(self, xs: Iterable[float]) -> None:
        """Add each observation in order; observations before an invalid one are kept."""
        for x in xs:
            self.add(x)

    def quantile(self) -> float:
        count = self._count
        if count == 0:
            raise ValueError("no observations")
        if count <= 5:
            return sorted(self._q[:count])[round((count - 1) * self._p)]
        return self._q[2]

    def markers(self) -> tuple[tuple[float, ...], tuple[int, ...]]:
        """Return (heights, positions) of the five markers; valid once count >= 5."""
        return tuple(self._q), tuple(self._n)


class MultiQuantile:
    """Several independent P² estimators fed the same stream (e.g. p95 and p99)."""

    __slots__ = ("_estimators",)

    def __init__(self, ps: Iterable[float]):
        ps = tuple(ps)
        if not ps:
            raise ValueError("at least one probability is required")
        estimators = [P2Quantile(p) for p in ps]
        if len({e.p for e in estimators}) != len(estimators):
            raise ValueError("probabilities must be distinct")
        self._estimators = estimators

    @property
    def count(self) -> int:
        return self._estimators[0].count

    def add(self, x: float) -> None:
        for e in self._estimators:
            e.add(x)

    def extend(self, xs: Iterable[float]) -> None:
        for x in xs:
            self.add(x)

    def quantiles(self) -> dict[float, float]:
        return {e.p: e.quantile() for e in self._estimators}
