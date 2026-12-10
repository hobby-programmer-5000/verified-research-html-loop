#!/bin/bash
# Local (Windows / no taskset) re-verification of the three perf stages, same gate arguments as
#   run_exp1_perf_run3.sh, run_exp2_perf_run3.sh, run_exp3_perf_iter2.sh (+ the A/B half of run_exp3_perf.sh).
# Differences, and only these:
#   - runs in a copy of this folder (WORK), because regress.py rewrites .loop-engineering/loop_guard.json and
#     mutant_smoke edits src/ while it runs; the cloud evidence files stay untouched;
#   - every output gets a $TAG name (regression_$TAG.log, ab_*_$TAG.json) and is copied back next to the cloud files;
#   - PY instead of python3 (on Windows python3 is the Store alias); no taskset/pgrep: the three regress jobs run in
#     parallel, then the three A/B runs one at a time with nothing else running (ab_interleaved records cpu_pinned null).
# Usage: PY=/path/to/python3.13 WORK=~/loop-local-run bash tools/run_local_windows.sh   (writes $WORK/DONE at the end)
#   TAG (default local) names the outputs: regression_$TAG.log, ab_*_$TAG.json; use a new TAG per run so earlier
#   local results are not overwritten (e.g. TAG=local_run3 after the research back-edge).
set -u
TAG="${TAG:-local}"
SRC="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PY:?set PY to a CPython 3.13 interpreter}"
WORK="${WORK:-$HOME/loop-local-run}"
W="$WORK/loop-engineering-2026-12"
LOG="$WORK/run.log"
rm -f "$WORK/DONE"
if [ -n "${ONLY_AB:-}" ]; then
  # A/B only, on the copy a previous full run left (regress results kept); refresh the tools from SRC.
  [ -d "$W" ] || { echo "ONLY_AB needs an earlier run in $W" >&2; exit 1; }
  cp "$SRC"/tools/*.py "$W/tools/"
  echo "start ONLY_AB $(date -Is) PY=$PY" >> "$LOG"
else
  rm -rf "$W"; mkdir -p "$WORK"
  cp -r "$SRC" "$W"
  find "$W" -name __pycache__ -type d -prune -exec rm -rf {} +
  echo "start $(date -Is) PY=$PY TAG=$TAG" > "$LOG"
fi
"$PY" -c "import sys,platform,os;print(sys.version);print(platform.platform());print('cpus',os.cpu_count())" >> "$LOG" 2>&1

regress1() {
  cd "$W/01-hangul-chosung" || return
  "$PY" -B ../tools/regress.py --root . --source src/chosung.py --edge-probe loop/03-perf/edge_probe.py --max-mutants 400 --min-killed 1 --mutant-timeout 180 \
    > loop/03-perf/regression_${TAG}.log 2>&1
  echo "regress_exit=$?" >> loop/03-perf/regression_${TAG}.log
}
regress2() {
  cd "$W/02-p2-quantile" || return
  # mutant numbers follow src/p2.py after build run 3 (D-2 removed one site; see run_exp2_build_run3_local.sh)
  R="path selection only: both paths are pinned bit-identical by test_d3_extend_equals_add_bitwise and validate inputs (test_d2_extend_rejects_non_finite_on_every_path)"
  "$PY" -B ../tools/regress.py --root . --source src/p2.py --edge-probe loop/03-perf/parity_probe.py --max-mutants 400 --min-killed 1 --mutant-timeout 120 \
   --equivalent "4=x+x!=0.0 in the fast-path guard: only finite floats can pass to the fast path either way; $R" \
   --equivalent "6=guard always False: every call takes the generic path; $R" \
   --equivalent "52=count<=5 in the warm-up loop: one extra element goes through _add_valid, same arithmetic as the fused loop; $R" \
   --equivalent "99=len(adds)!=2: swaps the 2-estimator loop and the n-estimator loop, same calls in the same order; $R" \
   --equivalent "101=x+x!=0.0 in the generic 2-estimator loop: non-finite values still reach _check_observation and raise; only 0.0 skips a check that would return it unchanged" \
   --equivalent "103=x+x!=0.0 in the generic n-estimator loop: same as 101" \
   > loop/03-perf/regression_${TAG}.log 2>&1
  echo "regress_exit=$?" >> loop/03-perf/regression_${TAG}.log
}
regress3() {
  cd "$W/03-token-bucket" || return
  P="loop/03-perf/probe_equivalent_mutants.py: 60000 sequences, 0 differing public results; controls tokens>=n -> > differ in 37398 (TokenBucket) and 50430 (inlined KeyedLimiter path)"
  A="at now==last (finite: D-2 rejects inf) the mutant returns min(burst, tokens+0.0) == tokens since 0 <= tokens <= burst and tokens is never -0.0"
  B="at now==last it stores an equal value (0.0 vs -0.0 only, unobservable by later subtraction)"
  "$PY" -B ../tools/regress.py --root . --source src/token_bucket.py --edge-probe loop/03-perf/parity_probe.py --max-mutants 400 --min-killed 1 --mutant-timeout 180 \
   --equivalent "5=TokenBucket._tokens_at now<=last -> <: $A; $P" \
   --equivalent "11=TokenBucket.try_acquire now>last -> >=: $B; $P" \
   --equivalent "14=KeyedLimiter inlined now<=last -> <: $A; $P" \
   --equivalent "20=KeyedLimiter inlined now>last -> >=: $B; $P" \
   > loop/03-perf/regression_${TAG}.log 2>&1
  echo "regress_exit=$?" >> loop/03-perf/regression_${TAG}.log
}

if [ -z "${ONLY_AB:-}" ]; then
  (regress1) & (regress2) & (regress3) &
  wait
  echo "regress done $(date -Is)" >> "$LOG"
else
  # drop ab_exit lines of the earlier A/B attempt (they stay in run.log history) so each log ends with this run's
  for e in 01-hangul-chosung 02-p2-quantile 03-token-bucket; do
    sed -i '/^ab_exit=/d' "$W/$e/loop/03-perf/regression_${TAG}.log"
  done
fi

# Hook for the caller to switch power plans etc. before timing (optional).
[ -n "${BEFORE_AB:-}" ] && eval "$BEFORE_AB" >> "$LOG" 2>&1

ab() {  # dir baseline-impl metric bench-args candidate-impl out.json
  cd "$W/$1" || return
  "$PY" -B ../tools/ab_interleaved.py --a "$PY -B bench/bench.py --impl $2 $4 --timings-out {out}" \
    --b "$PY -B bench/bench.py --impl $5 $4 --timings-out {out}" --metric "$3" --runs 7 --cpu 3 --min-speedup 2.0 \
    --out "loop/03-perf/$6" > "loop/03-perf/${6%.json}.stderr.log" 2>&1
  echo "ab_exit=$?" >> loop/03-perf/regression_${TAG}.log
}
ab 01-hangul-chosung bench/baseline_chosung.py p95_ms "--warmup-ms 500" src/chosung.py ab_p95_${TAG}.json
echo "ab1 done $(date -Is)" >> "$LOG"
ab 02-p2-quantile bench/baseline_p2.py ingest_s_median "--repeats 3" src/p2.py ab_ingest_${TAG}.json
echo "ab2 done $(date -Is)" >> "$LOG"
ab 03-token-bucket bench/baseline_run2_token_bucket.py s_median "--repeats 3" src/token_bucket.py ab_acquire_${TAG}.json
echo "ab3 done $(date -Is)" >> "$LOG"

[ -n "${AFTER_AB:-}" ] && eval "$AFTER_AB" >> "$LOG" 2>&1

for e in 01-hangul-chosung 02-p2-quantile 03-token-bucket; do
  cp "$W/$e"/loop/03-perf/*_"$TAG".* "$SRC/$e/loop/03-perf/"
done
echo "end $(date -Is)" >> "$LOG"
touch "$WORK/DONE"
