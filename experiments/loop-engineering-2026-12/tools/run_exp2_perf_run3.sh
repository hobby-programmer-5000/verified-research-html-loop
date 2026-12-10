#!/bin/bash
# exp2 perf re-verify (run 3) after research run 2 + build run 2; code and tests unchanged. ~12 min; background tasks got killed twice, so run detached:
#   setsid nohup bash tools/resume_exp2_regress.sh > /dev/null 2>&1 &
cd "$(dirname "$0")/../02-p2-quantile" || exit 1
R="path selection only: both paths are pinned bit-identical by test_d3_extend_equals_add_bitwise and validate inputs (test_d2_extend_rejects_non_finite_on_every_path)"
python3 -B ../tools/regress.py --root . --source src/p2.py --edge-probe loop/03-perf/parity_probe.py --max-mutants 400 --min-killed 1 --mutant-timeout 120 \
 --equivalent "4=x+x!=0.0 in the fast-path guard: only finite floats can pass to the fast path either way; $R" \
 --equivalent "6=guard always False: every call takes the generic path; $R" \
 --equivalent "53=count<=5 in the warm-up loop: one extra element goes through _add_valid, same arithmetic as the fused loop; $R" \
 --equivalent "100=len(adds)!=2: swaps the 2-estimator loop and the n-estimator loop, same calls in the same order; $R" \
 --equivalent "102=x+x!=0.0 in the generic 2-estimator loop: non-finite values still reach _check_observation and raise; only 0.0 skips a check that would return it unchanged" \
 --equivalent "104=x+x!=0.0 in the generic n-estimator loop: same as 102" \
 > loop/03-perf/regression.log 2>&1
echo "regress_exit=$?" >> loop/03-perf/regression.log
while pgrep -f "tools/regress.py|tools/ab_interleaved.py" >/dev/null; do sleep 15; done
python3 -B ../tools/ab_interleaved.py --a "python3 -B bench/bench.py --impl bench/baseline_p2.py --repeats 3 --timings-out {out}" \
 --b "python3 -B bench/bench.py --impl src/p2.py --repeats 3 --timings-out {out}" --metric ingest_s_median --runs 7 --cpu 3 --min-speedup 2.0 \
 --out loop/03-perf/ab_ingest_run3.json > loop/03-perf/ab_ingest_run3.stderr.log 2>&1
echo "ab_exit=$?" >> loop/03-perf/regression.log
