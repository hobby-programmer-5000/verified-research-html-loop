"""Differential probe for surviving mutants #1 (`now <= self._last` -> `<`) and #7 (`now > self._last` -> `>=`)
after D-2 rejects non-finite time values. Compares every public result, float for float (repr), on random
operation sequences rich in repeated timestamps, signed zeros and large magnitudes."""
import random, sys
def _load_module(src, name):
    """Load generated source as a module through a temporary file + importlib (no exec(); run_static_gates --strict-security)."""
    import importlib.util, os, tempfile
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, name + ".py")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(src)
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    return mod
from pathlib import Path
SRC = Path(__file__).resolve().parents[2] / "src" / "token_bucket.py"
text = SRC.read_text()
def load(name, old=None, new=None):
    src = text if old is None else text.replace(old, new, 1)
    assert old is None or src != text, f"pattern not found for {name}"
    return _load_module(src, name)
orig = load("orig")
mut1 = load("m1", "if now <= self._last:", "if now < self._last:")
mut7 = load("m7", "if now > self._last:", "if now >= self._last:")
ctrl = load("ctrl", "if n <= self.burst and tokens >= n:", "if n <= self.burst and tokens > n:")  # control: must differ
rng = random.Random(2697)
def times():
    pool = [0.0, -0.0, 1.0, 1.0, 2.5, 1e15, 1e15 + 1, -3.0, 1e-300, 5e-324]
    t = rng.choice([0.0, -0.0, 1e15, -3.0]); out = [t]
    for _ in range(rng.randint(1, 40)):
        r = rng.random()
        if r < 0.35: pass                      # repeat the same timestamp
        elif r < 0.55: t = rng.choice(pool)    # jump, possibly backwards
        elif r < 0.65: t = -t                  # signed zero / mirror
        else: t = t + rng.choice([1e-9, 0.001, 0.5, 3.0, rng.random()])
        out.append(t)
    return out
def run(mod, rate, burst, ts, ns):
    b = mod.TokenBucket(rate, burst, clock=lambda: ts[0]); res = []
    for t, n in zip(ts, ns):
        res.append(repr(b.available(t))); res.append(b.try_acquire(n, t)); res.append(repr(b.available(t)))
    k = mod.KeyedLimiter(rate, burst, clock=lambda: ts[0])
    for i, (t, n) in enumerate(zip(ts, ns)):
        res.append(k.try_acquire(i % 3, n, t))
        if i % 4 == 3: res.append(k.evict_idle(t))
    return res
seqs = diffs1 = diffs7 = diffs_ctrl = 0
for _ in range(60000):
    rate = rng.choice([0.5, 1.0, 3.0, 1e-9, 1e9]); burst = rng.choice([1.0, 2.0, 10.0, 0.25, 1e6])
    ts = times(); ns = [rng.choice([1, 0.5, 1e-9, 2, 10, burst, burst * 2]) for _ in ts]
    try:
        a = run(orig, rate, burst, ts, ns)
    except Exception as e:
        a = ("raise", type(e).__name__)
    for mod, tag in ((mut1, 1), (mut7, 7), (ctrl, 0)):
        try: b = run(mod, rate, burst, ts, ns)
        except Exception as e: b = ("raise", type(e).__name__)
        if a != b:
            if tag == 1: diffs1 += 1
            elif tag == 7: diffs7 += 1
            else: diffs_ctrl += 1
    seqs += 1
print(f"sequences={seqs} mutant1_differing={diffs1} mutant7_differing={diffs7} control_tokens_gt_n_differing={diffs_ctrl}")
sys.exit(1 if diffs1 or diffs7 or not diffs_ctrl else 0)
