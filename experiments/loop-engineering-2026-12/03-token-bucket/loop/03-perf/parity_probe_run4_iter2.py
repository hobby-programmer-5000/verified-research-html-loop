"""Before/after parity for run 4 iteration 2 (P-2 with the run-4 spec changes): bench/baseline_run2_token_bucket.py vs
src/token_bucket.py on the same random traces as parity_probe.py (seed 4115: backwards clock steps, repeated
timestamps, fractional n, eviction, int/float/bool/str/nan/inf/huge arguments, the clock path).

Run 4 changed two things on purpose, and this probe allows exactly those and nothing else:
- D-2: a number beyond float range raises ValueError; the baseline raises OverflowError there.
- D-3/D-5: KeyedLimiter decides at the limiter-wide time F = the effective time of the latest granted request,
  and evict_idle(now) judges fullness at min(now, F). The probe tracks F itself (moved only by grants) and feeds the
  baseline the effective time max(now, F) (and min(now, F) for evict_idle), so the baseline's per-key arithmetic
  must then agree exactly.
- AC-3 (iteration 2): a refused request stores no bucket; the baseline stores one for a new key, so the probe
  removes that bucket from the baseline after a refusal (len and eviction counts are compared afterwards).
Iteration 1 of this probe (parity_probe_run4.py) let every successful call move F; it stays as run-4 evidence.
TokenBucket semantics did not change. Results compare by repr, exceptions by type and message (type only when the
baseline's OverflowError maps to ValueError)."""
import importlib.util, math, random, sys
from fractions import Fraction


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


base, opt = load("bench/baseline_run2_token_bucket.py", "base"), load("src/token_bucket.py", "opt")


def call(f, *a, **kw):
    try: return ("ok", repr(f(*a, **kw)))
    except Exception as e: return ("raise", type(e).__name__, str(e))


stats = {"checked": 0, "mismatches": 0, "overflow_mapped": 0, "keyed_time_raised_to_F": 0, "evict_at_F": 0, "evicted": 0,
         "refused_new_key_bucket_dropped": 0}


def same(x, y, where):
    """x: baseline result, y: optimized result."""
    stats["checked"] += 1
    if x[0] == "raise" and x[1] == "OverflowError":
        stats["overflow_mapped"] += 1
        ok = y[0] == "raise" and y[1] == "ValueError"
    else:
        ok = x == y
    if not ok:
        stats["mismatches"] += 1
        if stats["mismatches"] <= 10:
            print(f"MISMATCH {where}: baseline={x} optimized={y}")


ODD = [True, False, "1", None, math.nan, math.inf, -math.inf, 0, -1, 0.0, -0.0, 10**400, Fraction(1, 3), 2**53 + 1]
rng = random.Random(4115)
for trial in range(40):
    rate, burst = rng.choice((0.5, 5.0, 100.0, 3)), rng.choice((1, 2.5, 10, 7))
    clock_box = [0.0]; clk = lambda: clock_box[0]
    A, B = base.KeyedLimiter(rate, burst, clock=clk), opt.KeyedLimiter(rate, burst, clock=clk)
    a1, b1 = base.TokenBucket(rate, burst, clock=clk), opt.TokenBucket(rate, burst, clock=clk)
    F = -math.inf  # the probe's own copy of the limiter time (D-3, run 4)
    t = 0.0
    for step in range(5000):
        r = rng.random()
        if r < 0.02: t -= rng.random() * 0.3
        elif r < 0.25: pass
        else: t += rng.expovariate(rate * 4)
        clock_box[0] = t
        k = rng.randrange(50)
        n = rng.choice(ODD) if rng.random() < 0.03 else rng.choice((1, 2, 0.5, 3, burst))
        now = rng.choice(ODD + [int(t)]) if rng.random() < 0.03 else (None if rng.random() < 0.2 else t)
        where = f"trial {trial} step {step}"
        # KeyedLimiter: optimized first; on success the time was valid, so the baseline gets the effective time.
        y = call(B.try_acquire, k, n, now)
        if y[0] == "ok":
            tv = float(clk() if now is None else now)
            eff = F if tv < F else tv
            stats["keyed_time_raised_to_F"] += eff != tv
            existed = k in A._buckets
            x = call(A.try_acquire, k, n, eff)
            if y[1] == "True":
                F = eff  # D-3: F moves only on a grant
            elif not existed:
                A._buckets.pop(k, None)  # AC-3: the optimized limiter stores no bucket for a refused new key
                stats["refused_new_key_bucket_dropped"] += 1
        else:
            x = call(A.try_acquire, k, n, now)
        same(x, y, where + " KeyedLimiter.try_acquire")
        same(call(a1.try_acquire, n, now), call(b1.try_acquire, n, now), where + " TokenBucket.try_acquire")
        same(call(a1.available, now), call(b1.available, now), where + " TokenBucket.available")
        if step % 700 == 0:
            y = call(B.evict_idle, now)
            if y[0] == "ok" and F == -math.inf:
                x = ("ok", "0")  # no request yet: no bucket in either limiter
            elif y[0] == "ok":
                tv = float(clk() if now is None else now)
                at = min(tv, F)
                stats["evict_at_F"] += at != tv
                x = call(A.evict_idle, at)
            else:
                x = call(A.evict_idle, now)
            same(x, y, where + " KeyedLimiter.evict_idle")
            if y[0] == "ok":
                stats["evicted"] += int(y[1])
            same(call(len, A), call(len, B), where + " len")
    for bad in ODD[:7] + [10**400, -10**400, Fraction(10**400)]:
        same(call(base.KeyedLimiter, bad, 1), call(opt.KeyedLimiter, bad, 1), f"KeyedLimiter({bad!r}, 1)")
        same(call(base.TokenBucket, 1, bad), call(opt.TokenBucket, 1, bad), f"TokenBucket(1, {bad!r})")

# B-6 reproduction (rate 1, burst 10): eviction at a time no request has reached must not change the t=5 decision.
a, b = opt.KeyedLimiter(1.0, 10, clock=lambda: 0.0), opt.KeyedLimiter(1.0, 10, clock=lambda: 0.0)
a.try_acquire("k", 10, now=0.0); b.try_acquire("k", 10, now=0.0)
a.evict_idle(now=10.0)
same(("ok", repr(b.try_acquire("k", 10, now=5.0))), ("ok", repr(a.try_acquire("k", 10, now=5.0))), "B-6 D-5 scenario")
# Clean-room run 4 V1: a call that raises (unhashable key) must not move F.
a, b = opt.KeyedLimiter(1.0, 10, clock=lambda: 0.0), opt.KeyedLimiter(1.0, 10, clock=lambda: 0.0)
a.try_acquire("a", 10, now=0.0); b.try_acquire("a", 10, now=0.0)
same(("raise", "TypeError"), call(a.try_acquire, [], 1, 100.0)[:2], "V1 unhashable key raises")
same(("ok", repr(b.try_acquire("a", 10, now=5.0))), ("ok", repr(a.try_acquire("a", 10, now=5.0))), "V1 scenario")

print("results " + " ".join(f"{k}={v}" for k, v in stats.items()))
sys.exit(1 if stats["mismatches"] or not stats["keyed_time_raised_to_F"] or not stats["overflow_mapped"] else 0)
