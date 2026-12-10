"""Interleaved, CPU-pinned A/B timing with bootstrap confidence intervals.

Each command is run as a subprocess; it must print a checksum as the first stdout line and
write a timings JSON to the path given by the {out} placeholder. Runs alternate A,B / B,A so
drift in machine load affects both sides equally. A target passes only if the upper bound of
the 95% bootstrap CI of B's median metric is at or below it.
"""
import argparse
import json
import os
import random
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile


def run_once(cmd, cpu, metric):
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
        out = tf.name
    try:
        # Forward slashes: shlex.split (POSIX rules) drops the backslashes of a Windows temp path, so the
        # benchmark wrote to "C:Users...tmp.json" in the working folder and the real file stayed empty.
        argv = shlex.split(cmd.replace("{out}", out.replace(os.sep, "/")))
        if cpu is not None:
            argv = ["taskset", "-c", str(cpu)] + argv
        proc = subprocess.run(argv, capture_output=True, text=True, check=True)
        checksum = proc.stdout.strip().splitlines()[0]
        with open(out, encoding="utf-8") as fh:
            value = float(json.load(fh)[metric])
        return checksum, value
    finally:
        os.unlink(out)


def boot_ci(xs, fn, rng, n=4000):
    stats = sorted(fn([rng.choice(xs) for _ in xs]) for _ in range(n))
    return stats[int(0.025 * n)], stats[int(0.975 * n) - 1]


def summary(xs):
    q = statistics.quantiles(xs, n=4)
    return {"n": len(xs), "median": statistics.median(xs), "p25": q[0], "p75": q[2], "min": min(xs), "max": max(xs),
            "rel_iqr_pct": round((q[2] - q[0]) / statistics.median(xs) * 100, 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True, help="baseline command with {out}")
    ap.add_argument("--b", required=True, help="candidate command with {out}")
    ap.add_argument("--metric", required=True)
    ap.add_argument("--runs", type=int, default=9)
    ap.add_argument("--cpu", type=int, default=None, help="pin every run to this CPU (taskset)")
    ap.add_argument("--target", type=float, help="B's metric must be <= target (upper 95%% CI bound)")
    ap.add_argument("--min-speedup", type=float,
                    help="median(A)/median(B) must be >= this (lower 95%% CI bound), e.g. 2.0 for P-1 'at least 2x'")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.cpu is not None and shutil.which("taskset") is None:
        print("warning: taskset not found; runs are NOT pinned (cpu_pinned recorded as null)", file=sys.stderr)
        a.cpu = None
    rng = random.Random(12345)
    va, vb, sums = [], [], set()
    order = []
    for i in range(a.runs):
        pair = (("A", a.a), ("B", a.b)) if i % 2 == 0 else (("B", a.b), ("A", a.a))
        for label, cmd in pair:
            checksum, value = run_once(cmd, a.cpu, a.metric)
            sums.add(checksum)
            (va if label == "A" else vb).append(value)
            order.append(label)
            print(f"run {i} {label} {a.metric}={value:.6g}", file=sys.stderr)
    ratio = statistics.median(va) / statistics.median(vb)
    res = {
        "metric": a.metric, "runs_per_side": a.runs, "cpu_pinned": a.cpu, "order": "".join(order),
        "checksum_parity": len(sums) == 1, "checksum": sorted(sums)[0] if len(sums) == 1 else sorted(sums),
        "A": {"cmd": a.a, **summary(va), "values": va},
        "B": {"cmd": a.b, **summary(vb), "values": vb},
        "B_median_ci95": boot_ci(vb, statistics.median, rng),
        "speedup_median": round(ratio, 3),
        "speedup_ci95": [round(x, 3) for x in boot_ci(list(range(a.runs)), lambda idx: statistics.median([va[i] for i in idx]) / statistics.median([vb[i] for i in idx]), rng)],
    }
    if a.target is not None:
        res["target"] = a.target
        res["target_met"] = res["B_median_ci95"][1] <= a.target
    if a.min_speedup is not None:
        res["min_speedup"] = a.min_speedup
        res["min_speedup_met"] = res["speedup_ci95"][0] >= a.min_speedup
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=2)
    print(json.dumps({k: res[k] for k in ("checksum_parity", "speedup_median", "speedup_ci95", "B_median_ci95") if k in res}
                     | {k: res[k] for k in ("target_met", "min_speedup_met") if k in res}))
    ok = res["checksum_parity"] and res.get("target_met", True) and res.get("min_speedup_met", True)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
