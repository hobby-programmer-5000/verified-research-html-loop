"""Before/after parity, compared by repr (so -0.0 and 0.0 count as different).

1. add(): baseline vs optimized after every observation (quantile and markers).
2. extend() fast path (list/tuple of finite floats, split into random chunks, including
   chunks that start before the 5th observation) vs baseline add() one by one.
3. extend() inputs that must take the generic path (ints, a generator, an invalid value
   mid-list): same final state as baseline, and the same exception type.
"""
import importlib.util, random, sys
def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
base, opt = load("bench/baseline_p2.py", "base"), load("src/p2.py", "opt")
rng = random.Random(77)
state = lambda e: repr((e.count, e.markers(), e.quantile() if e.count else None))
PS = (0.001, 0.01, 0.3, 0.5, 0.95, 0.99, 0.999)

def stream(trial):
    kind = trial % 5
    n = rng.choice([1, 3, 4, 5, 6, 7, rng.randint(8, 6000)])
    gen = {0: rng.random, 1: lambda: rng.lognormvariate(0, 2), 2: lambda: float(rng.randint(0, 3)),
           3: lambda: rng.gauss(0, 1e6), 4: lambda: rng.choice([0.0, -0.0, 1.0, -1.0])}[kind]
    return [gen() for _ in range(n)]

steps = mism1 = 0
for trial in range(30):
    xs = stream(trial)
    for p in PS:
        a, b = base.P2Quantile(p), opt.P2Quantile(p)
        for x in xs:
            a.add(x); b.add(x); steps += 1
            if state(a) != state(b): mism1 += 1
print(f"1. add() steps compared {steps}, mismatches {mism1}")

configs = mism2 = 0
for trial in range(200):
    xs = stream(trial)
    for p in PS:
        a, b = base.P2Quantile(p), opt.P2Quantile(p)
        for x in xs: a.add(x)
        i = 0
        while i < len(xs):
            j = min(len(xs), i + rng.choice([1, 2, 4, 5, 64, 10_000]))
            b.extend(tuple(xs[i:j]) if rng.random() < 0.5 else xs[i:j]); i = j
        configs += 1; mism2 += state(a) != state(b)
    for ps in ((0.95, 0.99), (0.5, 0.95, 0.99), (0.2,)):
        A, B = base.MultiQuantile(ps), opt.MultiQuantile(ps)
        for x in xs: A.add(x)
        B.extend(xs[:3]); B.extend(xs[3:])
        configs += 1; mism2 += repr(A.quantiles()) != repr(B.quantiles())
print(f"2. extend() fast-path configurations compared {configs}, mismatches {mism2}")

mism3 = cases = 0
for xs in ([1, 2.5, 3, 4, 5, 6, 7.0], [0.1] * 10 + [float("nan")] + [0.2] * 5, [0.1] * 3 + [True], [0.5] * 8 + ["x"], [1e308] * 6 + [float("inf")]):
    for mk in (lambda m: m.P2Quantile(0.95), lambda m: m.MultiQuantile((0.95, 0.99))):
        for wrap in (list, tuple, iter):
            a, b = mk(base), mk(opt); ea = eb = None
            try: a.extend(wrap(xs))
            except Exception as e: ea = type(e)
            try: b.extend(wrap(xs))
            except Exception as e: eb = type(e)
            sa = repr(a.quantiles()) if hasattr(a, "quantiles") else state(a)
            sb = repr(b.quantiles()) if hasattr(b, "quantiles") else state(b)
            cases += 1; mism3 += (ea != eb) or (sa != sb)
print(f"3. generic-path cases compared {cases} (ints, bool, str, nan, inf; list/tuple/iterator), mismatches {mism3}")
sys.exit(1 if mism1 or mism2 or mism3 else 0)
