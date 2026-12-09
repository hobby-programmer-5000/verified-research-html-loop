"""Benchmark: 1,000,000 KeyedLimiter.try_acquire calls over 100,000 keys with explicit now.

stdout: SHA-256 of the decision sequence only (bench_guard parity). Timing -> --timings-out JSON.
"""
import argparse, hashlib, importlib.util, json, random, sys, time

def load(path):
    spec = importlib.util.spec_from_file_location("impl", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--impl", required=True); ap.add_argument("--calls", type=int, default=1_000_000)
    ap.add_argument("--keys", type=int, default=100_000); ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--timings-out")
    a = ap.parse_args()
    mod = load(a.impl)
    rng = random.Random(2698)
    # Zipf-like key popularity: a few hot clients, a long tail; 20k req/s arrival.
    weights = [1.0 / (i + 1) ** 0.8 for i in range(a.keys)]
    keys = rng.choices(range(a.keys), weights=weights, k=a.calls)
    ns = [rng.choice((1, 1, 1, 2)) for _ in range(a.calls)]
    t, ts = 0.0, []
    for _ in range(a.calls):
        t += rng.expovariate(20_000.0); ts.append(t)
    times = []
    for _ in range(a.repeats):
        lim = mod.KeyedLimiter(5.0, 10, clock=lambda: 0.0)
        acq = lim.try_acquire
        t0 = time.perf_counter()
        out = [acq(k, n, ts_) for k, n, ts_ in zip(keys, ns, ts)]
        times.append(time.perf_counter() - t0)
    bits = bytes(out)
    digest = hashlib.sha256(bits).hexdigest()
    print(digest)
    if a.timings_out:
        times.sort()
        json.dump({"impl": a.impl, "calls": a.calls, "keys": a.keys, "repeats": a.repeats,
                   "s_median": round(times[len(times) // 2], 4), "s_min": round(times[0], 4),
                   "ns_per_call_median": round(times[len(times) // 2] / a.calls * 1e9, 1),
                   "granted": sum(out), "buckets": len(lim), "sha256": digest, "python": sys.version.split()[0]},
                  open(a.timings_out, "w"), indent=2)

if __name__ == "__main__":
    main()
