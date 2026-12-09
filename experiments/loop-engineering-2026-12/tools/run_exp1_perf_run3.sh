#!/bin/bash
# exp1 perf re-verify after research run 2 + build run 2 (code unchanged; tests gained a watchdog and one D-2 test).
# 1) full regress gate on the optimized code; 2) once no other regress job is running, a fresh interleaved A/B.
cd "$(dirname "$0")/../01-hangul-chosung" || exit 1
python3 -B ../tools/regress.py --root . --source src/chosung.py --edge-probe loop/03-perf/edge_probe.py --max-mutants 400 --min-killed 1 --mutant-timeout 180 \
 > loop/03-perf/regression.log 2>&1
echo "regress_exit=$?" >> loop/03-perf/regression.log
while pgrep -f "tools/regress.py" | grep -v $$ >/dev/null; do sleep 15; done
python3 -B ../tools/ab_interleaved.py --a "python3 -B bench/bench.py --impl bench/baseline_chosung.py --warmup-ms 500 --timings-out {out}" \
 --b "python3 -B bench/bench.py --impl src/chosung.py --warmup-ms 500 --timings-out {out}" --metric p95_ms --runs 7 --cpu 3 --min-speedup 2.0 \
 --out loop/03-perf/ab_p95_run3.json > loop/03-perf/ab_p95_run3.stderr.log 2>&1
echo "ab_exit=$?" >> loop/03-perf/regression.log
