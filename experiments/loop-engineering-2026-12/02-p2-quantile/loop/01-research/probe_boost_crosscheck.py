"""Cross-check against compiled Boost 1.83 (boost_probe/boost_probe).

1. Transliteration: Python transliteration of src-1 vs compiled Boost, value after every observation.
2. AC-8 with the src-3 RNG: boost::lagged_fibonacci607 (default seed), 100,000 samples, the stream
   src-3 feeds its accumulators; relative error vs exact sample quantile and vs the true p.
Usage: python3 -B probe_boost_crosscheck.py [impl.py]
Without impl.py, part 2 uses perfolizer_classic() from probe_p2.py (transliteration of src-2).
"""
import bisect, importlib.util, math, random, subprocess, sys

PROBE = "boost_probe/boost_probe"

def boost_trace_py(xs, p):
    out = []
    h = []; n = [1.0, 2, 3, 4, 5]
    nd = [1.0, 1 + 2 * p, 1 + 4 * p, 3 + 2 * p, 5.0]; dn = [0.0, p / 2, p, (1 + p) / 2, 1.0]
    for idx, x in enumerate(xs):
        if idx < 5:
            h.append(x)
            if idx == 4:
                h.sort(); out.append(h[2])
            continue
        if x < h[0]: h[0] = x; k = 1
        elif h[4] <= x: h[4] = x; k = 4
        else: k = bisect.bisect_right(h, x)
        for i in range(k, 5): n[i] += 1
        for i in range(5): nd[i] += dn[i]
        for i in range(1, 4):
            d = nd[i] - n[i]; dp = n[i + 1] - n[i]; dm = n[i - 1] - n[i]
            hp = (h[i + 1] - h[i]) / dp; hm = (h[i - 1] - h[i]) / dm
            if (d >= 1 and dp > 1) or (d <= -1 and dm < -1):
                s = 1 if d > 0 else -1
                c = h[i] + s / (dp - dm) * ((s - dm) * hp + (dp - s) * hm)
                if h[i - 1] < c < h[i + 1]: h[i] = c
                else: h[i] += hp if s > 0 else -hm
                n[i] += s
        out.append(h[2])
    return out

def boost_trace_cpp(xs, p):
    r = subprocess.run([PROBE, "trace", repr(p)], input="\n".join(x.hex() for x in xs), capture_output=True, text=True, check=True)
    return [float.fromhex(t) for t in r.stdout.split()]

def exact(xs, p):
    s = sorted(xs); h = (len(s) - 1) * p; lo = math.floor(h)
    return s[lo] + (h - lo) * (s[min(lo + 1, len(s) - 1)] - s[lo])

def streams():
    rng = random.Random(1209)
    yield "uniform", [rng.random() for _ in range(3000)]
    yield "lognormal", [rng.lognormvariate(0, 1) for _ in range(3000)]
    yield "integers-with-ties", [float(rng.randint(0, 9)) for _ in range(3000)]
    yield "ascending", [float(i) for i in range(2000)]
    yield "descending", [float(-i) for i in range(2000)]
    yield "pareto-heavy-tail", [rng.paretovariate(1.2) for _ in range(3000)]

def main():
    import hashlib
    ver = subprocess.run([PROBE, "version"], capture_output=True, text=True, check=True).stdout.strip()
    sha = lambda f: hashlib.sha256(open(f, "rb").read()).hexdigest()
    inst = "/usr/include/boost/accumulators/statistics/p_square_quantile.hpp"
    print(f"BOOST_VERSION {ver}; installed header sha256 {sha(inst)}; sources/ copy sha256 {sha('sources/p_square_quantile.hpp')}; identical {sha(inst) == sha('sources/p_square_quantile.hpp')}")
    impl_path = sys.argv[1] if len(sys.argv) > 1 else None
    print("== 1. transliteration vs compiled Boost (value after every observation from the 5th) ==")
    total = mism = 0; worst = 0.0
    for name, xs in streams():
        for p in (0.001, 0.1, 0.5, 0.95, 0.99, 0.999):
            a, b = boost_trace_py(xs, p), boost_trace_cpp(xs, p)
            assert len(a) == len(b) == len(xs) - 4, (len(a), len(b))
            m = sum(1 for u, v in zip(a, b) if u != v)
            total += len(a); mism += m
            worst = max(worst, max(abs(u - v) for u, v in zip(a, b)))
        print(f"{name}: compared {len(xs) - 4} x 6 p values")
    print(f"TOTAL compared {total} values, bit mismatches {mism}, max abs diff {worst:.3e}")

    print("== 2. AC-8 on the src-3 stream: lagged_fibonacci607 default seed, 100000 samples ==")
    r = subprocess.run([PROBE, "rng", "100000"], capture_output=True, text=True, check=True)
    xs = [float.fromhex(t) for t in r.stdout.split()]
    print(f"first three samples {xs[0]!r} {xs[1]!r} {xs[2]!r}; n={len(xs)}")
    if impl_path:
        spec = importlib.util.spec_from_file_location("impl", impl_path); mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        def estimate(p):
            est = mod.P2Quantile(p); est.extend(xs); return est.quantile()
        print(f"estimator: {impl_path}")
    else:
        import ast
        tree = ast.parse(open("probe_p2.py").read())
        ns = {"bisect": bisect, "math": math}
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name == "perfolizer_classic":
                exec(compile(ast.Module([node], []), "probe_p2.py", "exec"), ns)
        estimate = lambda p: ns["perfolizer_classic"](xs, p)
        print("estimator: perfolizer_classic (src-2 transliteration, probe_p2.py)")
    worst_s = worst_t = 0.0
    for p in (0.5, 0.95, 0.99):
        e = estimate(p)
        b = boost_trace_cpp(xs, p)[-1]; ex = exact(xs, p)
        rs, rt, rb = abs(e - ex) / ex * 100, abs(e - p) / p * 100, abs(b - p) / p * 100
        worst_s, worst_t = max(worst_s, rs), max(worst_t, rt)
        print(f"p={p} impl={e!r} exact_sample={ex!r} boost={b!r} relerr_vs_sample={rs:.4f}% relerr_vs_true_p={rt:.4f}% boost_relerr_vs_true_p={rb:.4f}%")
    print(f"AC-8 max relerr vs exact sample quantile {worst_s:.4f}% (limit 1%) -> {'PASS' if worst_s <= 1 else 'FAIL'}")
    print(f"src-3 criterion (relerr vs true p <= 1% for p=0.5,0.99) max {worst_t:.4f}% -> {'PASS' if worst_t <= 1 else 'FAIL'}")

main()
