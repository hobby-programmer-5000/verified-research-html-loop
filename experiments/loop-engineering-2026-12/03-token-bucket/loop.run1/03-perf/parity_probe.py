"""Before/after parity on random traces incl. clock steps backwards, fractional n, eviction."""
import importlib.util, random, sys
def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
base, opt = load("bench/baseline_token_bucket.py", "base"), load("src/token_bucket.py", "opt")
rng = random.Random(4115); checked = mism = 0
for trial in range(30):
    rate, burst = rng.choice((0.5, 5.0, 100.0)), rng.choice((1, 2.5, 10))
    A, B = base.KeyedLimiter(rate, burst, clock=lambda: 0.0), opt.KeyedLimiter(rate, burst, clock=lambda: 0.0)
    a1, b1 = base.TokenBucket(rate, burst, clock=lambda: 0.0), opt.TokenBucket(rate, burst, clock=lambda: 0.0)
    t = 0.0
    for step in range(5000):
        t += rng.expovariate(rate * 4) - (rng.random() * 0.3 if rng.random() < 0.02 else 0.0)
        k, n = rng.randrange(50), rng.choice((1, 2, 0.5, 3))
        checked += 2
        mism += A.try_acquire(k, n, now=t) != B.try_acquire(k, n, now=t)
        mism += (a1.try_acquire(n, now=t), a1.available(now=t)) != (b1.try_acquire(n, now=t), b1.available(now=t))
        if step % 700 == 0:
            mism += A.evict_idle(now=t) != B.evict_idle(now=t)
print(f"decisions checked={checked} mismatches={mism}")
sys.exit(1 if mism else 0)
