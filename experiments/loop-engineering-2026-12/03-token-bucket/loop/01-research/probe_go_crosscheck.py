"""Cross-check against the real golang.org/x/time/rate v0.16.0 (go_probe/).

1. Clock step backwards on the real library (go_probe 'backwards').
2. Decision traces: the same (t_ns, n) trace into real Go and into the float-seconds
   transliteration of probe_tb.py; count decisions that differ. Go measures elapsed time
   as an int64 Duration in nanoseconds, then Duration.Seconds() * limit; the model uses
   float seconds t_ns / 1e9.
3. Linux TBF conformance (src-2) of the real Go grants, in exact rational arithmetic,
   over all pairs of granted events i <= k: sum(n_i..n_k) <= B + R * (t_k - t_i).
"""
import random, subprocess, os
from fractions import Fraction

GO = ["/usr/local/go/bin/go", "run", "."]
ENV = dict(os.environ, GOFLAGS="-mod=mod")

class GoLimiterFloat:  # same as probe_tb.py
    def __init__(self, r, b):
        self.limit, self.burst, self.tokens, self.last = r, b, float(b), 0.0
    def allow_n(self, t, n):
        last = self.last
        if t < last: last = t
        tokens = min(self.tokens + (t - last) * self.limit, float(self.burst)) - n
        ok = n <= self.burst and tokens >= 0
        if ok: self.last, self.tokens = t, tokens
        return ok

def go_trace(r, b, trace):
    inp = "\n".join(f"{t} {n}" for t, n in trace)
    out = subprocess.run(GO + ["trace", repr(r), str(b)], input=inp, capture_output=True, text=True, check=True, cwd="go_probe", env=ENV).stdout
    return [c == "1" for c in out.split()]

def conformance(r, b, trace, dec):
    """Exact max over ALL pairs i <= k of sum(n_i..n_k) - (B + R*(t_k - t_i)), in O(n):
    with S_j = n_1 + ... + n_j, the excess is (S_k - R t_k) - (S_{i-1} - R t_i) - B."""
    ev = [(t, n) for (t, n), d in zip(trace, dec) if d]
    R, worst, best_c, s = Fraction(r), None, None, 0
    for t, n in ev:
        tt = Fraction(t, 10**9)
        c = s - R * tt              # S_{i-1} - R t_i for i = this event
        best_c = c if best_c is None or c < best_c else best_c
        s += n
        ex = (s - R * tt) - best_c - b
        worst = ex if worst is None or ex > worst else worst
    return len(ev), worst

print(subprocess.run(GO + ["backwards"], capture_output=True, text=True, check=True, cwd="go_probe", env=ENV).stdout.strip())
rng = random.Random(2698)
total = diff = 0
for r, b, lam, ns in ((50.0, 20, 400.0, (1, 1, 1, 2, 5)), (3.7, 5, 30.0, (1, 2)), (1000.0, 1, 3000.0, (1,)), (0.25, 3, 2.0, (1, 3, 4))):
    t, trace = 0, []
    for _ in range(20000):
        t += max(1, int(rng.expovariate(lam) * 1e9)); trace.append((t, rng.choice(ns)))
    g = go_trace(r, b, trace)
    m = GoLimiterFloat(r, b); f = [m.allow_n(tn / 1e9, n) for tn, n in trace]
    d = sum(1 for x, y in zip(g, f) if x != y)
    total += len(trace); diff += d
    ng, worst = conformance(r, b, trace, g)
    print(f"trace r={r} b={b}: events {len(trace)}, go granted {ng}, go-vs-float-model decision differences {d}, max excess over B+R*dt {float(worst):.3e} over all pairs ({'conformant' if worst <= 0 else 'NOT conformant'})")
print(f"TOTAL decisions compared {total}, differences {diff}")
