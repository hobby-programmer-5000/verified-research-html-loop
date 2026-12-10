"""Probe: transliteration of golang.org/x/time/rate advance/reserveN (src-1), in float seconds.

(1) Clock step backwards: Go sets last = t on success, so the interval between the
    backwards time and the old last is credited twice.
(2) Linux TBF conformance (src-2): for every pair of granted events i <= k,
    sum(n_i..n_k) <= B + R * (t_k - t_i), checked exactly over all pairs on a random trace.
"""
import random

class GoLimiter:
    def __init__(self, r, b):
        self.limit, self.burst, self.tokens, self.last = r, b, float(b), 0.0
    def advance(self, t):
        last = self.last
        if t < last:
            last = t
        tokens = self.tokens + (t - last) * self.limit
        return min(tokens, float(self.burst))
    def allow_n(self, t, n):
        tokens = self.advance(t) - n
        ok = n <= self.burst and tokens >= 0
        if ok:
            self.last, self.tokens = t, tokens
        return ok

# (1) r=1/s, b=10. Drain at t=10, step back to t=5, then t=10 again.
g2 = GoLimiter(1.0, 10); [g2.allow_n(10.0, 1) for _ in range(10)]
g2.tokens, g2.last = 1.0, 10.0           # same state, but succeed once at t=5
ok_at_5 = g2.allow_n(5.0, 1)             # 1 token available -> ok, last := 5
last_after_5 = g2.last
granted_at_10 = sum(g2.allow_n(10.0, 1) for _ in range(10))
print(f"clock_backwards r=1 b=10: tokens 1 at last=10, allow at t=5 -> {ok_at_5}, last={last_after_5}; "
      f"then at t=10 granted={granted_at_10} (no time passed since t=10; a monotonic-last design grants 0)")
# (2) TBF conformance of the Go algorithm on a random trace
rng = random.Random(2697); lim = GoLimiter(50.0, 20); t = 0.0; ev = []
for _ in range(20000):
    t += rng.expovariate(400.0); n = rng.choice((1, 1, 1, 2, 5))
    if lim.allow_n(t, n): ev.append((t, n))
# exact max over ALL pairs i <= k, O(n): excess = (S_k - R t_k) - (S_{i-1} - R t_i) - B
from fractions import Fraction
worst = best_c = None; s = 0
for t_, n in ev:
    c = s - 50 * Fraction(t_); best_c = c if best_c is None or c < best_c else best_c
    s += n; ex = (s - 50 * Fraction(t_)) - best_c - 20
    worst = ex if worst is None or ex > worst else worst
print(f"tbf_conformance r=50 b=20 granted_events={len(ev)} max_excess_over_B_plus_R_dt_all_pairs={float(worst):.3e} (<=0 means conformant)")
