#!/bin/bash
# exp3 perf (run 2 pipeline): full regress on the optimized code (CPUs 0-2), then an interleaved A/B on CPU 3
# after experiment 2's A/B has finished (no two A/B runs at once).
cd "$(dirname "$0")/../03-token-bucket" || exit 1
taskset -c 0-2 python3 -B ../tools/regress.py --root . --source src/token_bucket.py --edge-probe loop/03-perf/parity_probe.py --max-mutants 400 --min-killed 1 --mutant-timeout 180 \
 > loop/03-perf/regression_iter1.log 2>&1
echo "regress_exit=$?" >> loop/03-perf/regression_iter1.log
until grep -q "ab_exit=" ../02-p2-quantile/loop/03-perf/regression.log 2>/dev/null; do sleep 15; done
python3 -B ../tools/ab_interleaved.py --a "python3 -B bench/bench.py --impl bench/baseline_run2_token_bucket.py --repeats 3 --timings-out {out}" \
 --b "python3 -B bench/bench.py --impl src/token_bucket.py --repeats 3 --timings-out {out}" --metric s_median --runs 7 --cpu 3 --min-speedup 2.0 \
 --out loop/03-perf/ab_acquire.json > loop/03-perf/ab_acquire.stderr.log 2>&1
echo "ab_exit=$?" >> loop/03-perf/regression_iter1.log
