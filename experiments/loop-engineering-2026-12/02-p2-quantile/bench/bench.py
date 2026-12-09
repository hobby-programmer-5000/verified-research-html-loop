"""Benchmark: ingest N lognormal observations into MultiQuantile((0.95, 0.99)).

stdout: SHA-256 of repr(quantiles()) only (bench_guard parity). Timing -> --timings-out JSON.
"""
import argparse, hashlib, importlib.util, json, random, sys, time

def load(path):
    spec = importlib.util.spec_from_file_location("impl", path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--impl", required=True); ap.add_argument("--n", type=int, default=1_000_000)
    ap.add_argument("--repeats", type=int, default=1); ap.add_argument("--timings-out")
    a = ap.parse_args()
    mod = load(a.impl)
    rng = random.Random(1985)
    xs = [rng.lognormvariate(0, 1) for _ in range(a.n)]
    # warmup on a separate stream (>= 500 ms of work is not needed for CPython; keep a short one)
    mod.MultiQuantile((0.95, 0.99)).extend(xs[:20_000])
    times = []
    for _ in range(a.repeats):
        mq = mod.MultiQuantile((0.95, 0.99))
        t = time.perf_counter(); mq.extend(xs); times.append(time.perf_counter() - t)
    res = repr(sorted(mq.quantiles().items()))
    digest = hashlib.sha256(res.encode()).hexdigest()
    print(digest)
    if a.timings_out:
        times.sort()
        json.dump({"impl": a.impl, "n": a.n, "repeats": a.repeats, "ingest_s_median": round(times[len(times) // 2], 4),
                   "ingest_s_min": round(times[0], 4), "ns_per_obs_median": round(times[len(times) // 2] / a.n * 1e9, 1),
                   "quantiles_repr": res, "sha256": digest, "python": sys.version.split()[0]},
                  open(a.timings_out, "w"), indent=2)

if __name__ == "__main__":
    main()
