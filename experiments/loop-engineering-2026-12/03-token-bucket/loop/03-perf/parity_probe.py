"""Before/after parity (P-2): bench/baseline_run2_token_bucket.py (build run 2) vs src/token_bucket.py on random
traces with backwards clock steps, repeated timestamps, fractional n, eviction, int/float/bool/str/nan/inf arguments
and the clock path (now omitted). Compares results with repr, and exceptions by type and message."""
import importlib.util, math, random, sys
from fractions import Fraction
def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
base, opt = load("bench/baseline_run2_token_bucket.py", "base"), load("src/token_bucket.py", "opt")
def call(f, *a, **kw):
    try: return ("ok", repr(f(*a, **kw)))
    except Exception as e: return ("raise", type(e).__name__, str(e))
ODD = [True, False, "1", None, math.nan, math.inf, -math.inf, 0, -1, 0.0, -0.0, 10**400, Fraction(1, 3), 2**53 + 1]
rng = random.Random(4115); checked = mism = 0
for trial in range(40):
    rate, burst = rng.choice((0.5, 5.0, 100.0, 3)), rng.choice((1, 2.5, 10, 7))
    clock_box = [0.0]; clk = lambda: clock_box[0]
    A, B = base.KeyedLimiter(rate, burst, clock=clk), opt.KeyedLimiter(rate, burst, clock=clk)
    a1, b1 = base.TokenBucket(rate, burst, clock=clk), opt.TokenBucket(rate, burst, clock=clk)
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
        pairs = [(call(A.try_acquire, k, n, now), call(B.try_acquire, k, n, now)),
                 (call(a1.try_acquire, n, now), call(b1.try_acquire, n, now)),
                 (call(a1.available, now), call(b1.available, now))]
        if step % 700 == 0:
            pairs.append((call(A.evict_idle, now), call(B.evict_idle, now)))
            pairs.append((call(len, A), call(len, B)))
        for x, y in pairs:
            checked += 1; mism += x != y
    for bad in ODD[:7]:
        pairs = [(call(base.KeyedLimiter, bad, 1), call(opt.KeyedLimiter, bad, 1)), (call(base.TokenBucket, 1, bad), call(opt.TokenBucket, 1, bad))]
        for x, y in pairs:
            checked += 1; mism += x != y
print(f"results checked={checked} mismatches={mism}")
sys.exit(1 if mism else 0)
