"""Before/after parity: baseline vs optimized estimates, float for float, after every add."""
import importlib.util, random, sys
def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
base, opt = load("bench/baseline_p2.py", "base"), load("src/p2.py", "opt")
rng = random.Random(77); checked = mism = 0
for trial in range(40):
    kind = trial % 4
    xs = [rng.random() if kind == 0 else rng.lognormvariate(0, 2) if kind == 1 else float(rng.randint(0, 3)) if kind == 2 else rng.gauss(0, 1e6)
          for _ in range(rng.randint(1, 4000))]
    for p in (0.01, 0.3, 0.5, 0.95, 0.99):
        a, b = base.P2Quantile(p), opt.P2Quantile(p)
        for x in xs:
            a.add(x); b.add(x); checked += 1
            if a.quantile() != b.quantile() or a.markers() != b.markers(): mism += 1
    for ps in ((0.95, 0.99), (0.5, 0.95, 0.99)):
        A, B = base.MultiQuantile(ps), opt.MultiQuantile(ps); A.extend(xs); B.extend(xs)
        if A.quantiles() != B.quantiles(): mism += 1
print(f"single-estimator steps checked={checked} multi configs=80 mismatches={mism}")
sys.exit(1 if mism else 0)
