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
    if type(x) is float:  # fast path: skips the ABC isinstance machinery
        if x - x == 0.0:  # false for nan and +-inf
            return x
        raise ValueError(f"observation must be finite, got {x!r}")
    if isinstance(x, bool) or not isinstance(x, Real):
        raise TypeError(f"observation must be a real number, got {type(x).__name__}")
    try:
        x = float(x)
    except OverflowError:
        raise ValueError("observation is too large for a float") from None
    if not math.isfinite(x):
        raise ValueError(f"observation must be finite, got {x!r}")
    return x


def _all_finite_floats(xs: object) -> bool:
    """True only for a list or tuple whose items are all finite floats (fast path guard)."""
    if type(xs) is not list and type(xs) is not tuple:
        return False
    for x in xs:
        if type(x) is not float or x - x != 0.0:
            return False
    return True


class P2Quantile:
    """Estimate one quantile of a stream in constant memory."""

    __slots__ = ("_p", "_q", "_n", "_count", "_order")

    def __init__(self, p: float):
        self._p = _check_probability(p)
        self._q = [0.0] * 5      # marker heights
        self._n = [0] * 5        # marker positions (0-based)
        self._count = 0
        self._order = (1, 2, 3) if self._p >= 0.5 else (3, 2, 1)

    @property
    def p(self) -> float:
        return self._p

    @property
    def count(self) -> int:
        return self._count

    def add(self, x: float) -> None:
        self._add_valid(_check_observation(x))

    def _add_valid(self, x: float) -> None:
        q, n, p = self._q, self._n, self._p
        count = self._count
        if count < 5:
            q[count] = x
            self._count = count + 1
            if count == 4:
                q.sort()
                n[:] = [0, 1, 2, 3, 4]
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
        if k < 1:
            n[1] += 1
        if k < 2:
            n[2] += 1
        if k < 3:
            n[3] += 1
        n[4] += 1
        # Desired positions (AC-4), recomputed from the count; index 0 and 4 are never read.
        ns = (0, count * p / 2, count * p, count * (1 + p) / 2)
        # Marker adjustment (AC-3), inlined; operation order matches src-2 exactly.
        for i in self._order:
            ni = n[i]
            d = ns[i] - ni
            if d >= 1:
                nn = n[i + 1]
                if nn - ni <= 1:
                    continue
                s = 1
            elif d <= -1:
                if n[i - 1] - ni >= -1:
                    continue
                s = -1
            else:
                continue
            nm, nn = n[i - 1], n[i + 1]
            qm, qi, qn = q[i - 1], q[i], q[i + 1]
            qs = qi + s / (nn - nm) * (
                (ni - nm + s) * (qn - qi) / (nn - ni)
                + (nn - ni - s) * (qi - qm) / (ni - nm))
            if qm < qs < qn:
                q[i] = qs
            elif s == 1:
                q[i] = qi + s * (qn - qi) / (nn - ni)
            else:
                q[i] = qi + s * (qm - qi) / (nm - ni)
            n[i] = ni + s
        self._count = count + 1

    def extend(self, xs: Iterable[float]) -> None:
        """Add each observation in order; observations before an invalid one are kept."""
        if _all_finite_floats(xs):
            self._extend_floats(xs)
            return
        for x in xs:
            self.add(x)

    def _extend_floats(self, xs: list[float] | tuple[float, ...]) -> None:
        """Same arithmetic as _add_valid, with the loop inside: xs holds finite floats only."""
        start = 0
        while self._count < 5 and start < len(xs):
            self._add_valid(xs[start])
            start += 1
        if start == len(xs):
            return
        q, n, p = self._q, self._n, self._p
        p1 = 1 + p
        order = self._order
        count = self._count
        for idx in range(start, len(xs)):
            x = xs[idx]
            if x < q[0]:
                q[0] = x
                n[1] += 1
                n[2] += 1
                n[3] += 1
            elif x < q[1]:
                n[1] += 1
                n[2] += 1
                n[3] += 1
            elif x < q[2]:
                n[2] += 1
                n[3] += 1
            elif x < q[3]:
                n[3] += 1
            elif not x < q[4]:
                q[4] = x
            n[4] += 1
            # d_i depends only on marker i's own position, so all three can be computed first.
            cp = count * p
            d1 = cp / 2 - n[1]
            d2 = cp - n[2]
            d3 = count * p1 / 2 - n[3]
            count += 1
            if -1 < d1 < 1 and -1 < d2 < 1 and -1 < d3 < 1:
                continue
            ds = (0, d1, d2, d3)
            for i in order:
                ni = n[i]
                d = ds[i]
                if d >= 1:
                    nn = n[i + 1]
                    if nn - ni <= 1:
                        continue
                    s = 1
                elif d <= -1:
                    if n[i - 1] - ni >= -1:
                        continue
                    s = -1
                else:
                    continue
                nm, nn = n[i - 1], n[i + 1]
                qm, qi, qn = q[i - 1], q[i], q[i + 1]
                qs = qi + s / (nn - nm) * (
                    (ni - nm + s) * (qn - qi) / (nn - ni)
                    + (nn - ni - s) * (qi - qm) / (ni - nm))
                if qm < qs < qn:
                    q[i] = qs
                elif s == 1:
                    q[i] = qi + s * (qn - qi) / (nn - ni)
                else:
                    q[i] = qi + s * (qm - qi) / (nm - ni)
                n[i] = ni + s
        self._count = count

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
        x = _check_observation(x)
        for e in self._estimators:
            e._add_valid(x)

    def extend(self, xs: Iterable[float]) -> None:
        """Add each observation in order; observations before an invalid one are kept."""
        if _all_finite_floats(xs):
            # Estimators are independent, so feeding each the whole list in turn ends in the
            # same state as interleaving; no element can fail, so no partial state is visible.
            for e in self._estimators:
                e._extend_floats(xs)
            return
        adds = [e._add_valid for e in self._estimators]
        if len(adds) == 2:  # the common p95 + p99 case, without the inner loop
            a, b = adds
            for x in xs:
                if type(x) is not float or x - x != 0.0:
                    x = _check_observation(x)
                a(x)
                b(x)
            return
        for x in xs:
            if type(x) is not float or x - x != 0.0:
                x = _check_observation(x)
            for f in adds:
                f(x)

    def quantiles(self) -> dict[float, float]:
        return {e.p: e.quantile() for e in self._estimators}
