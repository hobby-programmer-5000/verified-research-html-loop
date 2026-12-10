"""Benchmark harness for chosung search (stage 3).

stdout: only the SHA-256 of all search results (for bench_guard parity).
--timings-out: JSON with per-query latency stats measured in-process after warmup.
"""
import argparse
import hashlib
import importlib.util
import json
import random
import statistics
import sys
import time
import unicodedata

SURNAMES = "김이박최정강조윤장임한오서신권황안송류홍"
GIVEN = "민서준예지도하윤우현수아은재영호진성연유주희승태동혁채원"


def make_names(n, seed=7):
    rng = random.Random(seed)
    names = []
    for i in range(n):
        name = rng.choice(SURNAMES) + "".join(rng.choice(GIVEN) for _ in range(rng.randint(1, 3)))
        r = rng.random()
        if r < 0.05:
            name += f" {rng.choice(['Kim', 'Lee', 'Park'])}{rng.randint(0, 99)}"
        elif r < 0.06:
            name = unicodedata.normalize("NFD", name)
        names.append(name)
    return names


def make_queries(n=200, seed=11):
    rng = random.Random(seed)
    cho = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
    qs = []
    for i in range(n):
        kind = i % 5
        if kind == 0:
            qs.append("".join(rng.choice(cho) for _ in range(rng.randint(1, 3))))
        elif kind == 1:
            qs.append(rng.choice(SURNAMES) + rng.choice(cho))
        elif kind == 2:
            qs.append(rng.choice(GIVEN) + rng.choice(GIVEN))
        elif kind == 3:
            qs.append("ᄀ" + rng.choice(cho))
        else:
            qs.append(rng.choice(["Kim", "ㄳ", "ㅋㅋㅋ", "zz"]))
    return qs


def load(path):
    spec = importlib.util.spec_from_file_location("impl", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--impl", required=True)
    ap.add_argument("--n", type=int, default=100_000)
    ap.add_argument("--warmup-ms", type=int, default=500)
    ap.add_argument("--timings-out")
    a = ap.parse_args()
    mod = load(a.impl)
    names, queries = make_names(a.n), make_queries()
    t0 = time.perf_counter()
    idx = mod.ChosungIndex(names)
    build_ms = (time.perf_counter() - t0) * 1e3
    end = time.perf_counter() + a.warmup_ms / 1e3
    w = 0
    while time.perf_counter() < end:
        idx.search(queries[w % len(queries)])
        w += 1
    h = hashlib.sha256()
    lat = []
    for q in queries:
        t = time.perf_counter()
        res = idx.search(q)
        lat.append((time.perf_counter() - t) * 1e3)
        h.update(q.encode()); h.update(json.dumps(res).encode())
    print(h.hexdigest())
    if a.timings_out:
        lat_sorted = sorted(lat)
        stats = {
            "impl": a.impl, "n_items": a.n, "n_queries": len(queries), "warmup_queries": w,
            "build_ms": round(build_ms, 2),
            "p50_ms": round(statistics.median(lat), 3),
            "p95_ms": round(lat_sorted[int(0.95 * (len(lat) - 1))], 3),
            "max_ms": round(lat_sorted[-1], 3),
            "sha256": h.hexdigest(),
            "python": sys.version.split()[0],
        }
        with open(a.timings_out, "w") as f:
            json.dump(stats, f, indent=2)


if __name__ == "__main__":
    main()
