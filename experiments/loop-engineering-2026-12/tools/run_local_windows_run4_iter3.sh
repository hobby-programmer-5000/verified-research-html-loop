#!/bin/bash
# Iteration 3 (tests only changed since iteration 2): default TAG local_run4_iter3.
# Iteration 2 (after the clean-room run 4 back-edge): parity_probe_run4_iter2.py, default TAG local_run4_iter2.
# Local (Windows) perf stage of pipeline run 4 for experiments 1 and 3 only (experiment 2 is not part of run 4).
# Same procedure as run_local_windows.sh (copy in WORK, regress jobs in parallel, then A/B one at a time with the
# BEFORE_AB/AFTER_AB power-plan hooks, outputs copied back with a $TAG name), with the run-4 gate arguments of
# run_exp1_build_run4_local.sh / run_exp3_build_run4_local.sh: edge_probe_run4.py, parity_probe_run4_iter2.py and the
# run-4 equivalent-mutant declarations.
# Usage: PY=/path/to/python3.13 WORK=~/loop-local-run TAG=local_run4 bash tools/run_local_windows_run4.sh  (writes $WORK/DONE)
set -u
TAG="${TAG:-local_run4_iter3}"
SRC="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PY:?set PY to a CPython 3.13 interpreter}"
WORK="${WORK:-$HOME/loop-local-run}"
W="$WORK/loop-engineering-2026-12"
LOG="$WORK/run.log"
rm -f "$WORK/DONE"
rm -rf "$W"; mkdir -p "$WORK"
cp -r "$SRC" "$W"
find "$W" -name __pycache__ -type d -prune -exec rm -rf {} +
echo "start $(date -Is) PY=$PY TAG=$TAG (run 4: experiments 1 and 3)" > "$LOG"
"$PY" -c "import sys,platform,os;print(sys.version);print(platform.platform());print('cpus',os.cpu_count())" >> "$LOG" 2>&1

regress1() {
  cd "$W/01-hangul-chosung" || return
  "$PY" -B ../tools/regress.py --root . --source src/chosung.py --edge-probe loop/03-perf/edge_probe_run4.py --max-mutants 400 --min-killed 1 --mutant-timeout 180 \
    > loop/03-perf/regression_${TAG}.log 2>&1
  echo "regress_exit=$?" >> loop/03-perf/regression_${TAG}.log
}
regress3() {
  cd "$W/03-token-bucket" || return
  P="invariant 0 <= tokens <= burst, tokens never -0.0: proof in loop/02-build/verification.md (build run 3) and locked test test_ac2_ac3_invariant_tokens_in_range_and_never_negative_zero"
  A="at now==last (finite: D-2 rejects inf) the mutant returns min(burst, tokens+0.0) == tokens since 0 <= tokens <= burst and tokens is never -0.0"
  B="at now==last it stores an equal value (0.0 vs -0.0 only); last is read only by comparisons and by now-last when now>last, where both signs of zero give the same result"
  C="at now==F the mutant replaces now by F: equal floats (they can differ only as 0.0 vs -0.0); the effective now is used only in comparisons, in min(now, F), as a bucket's last, as the new F on a grant, and in now-last times a finite positive rate added to tokens >= 0 that are never -0.0, all of which give the same results for either sign of zero (proof in loop/02-build/verification.md, build run 4 iteration 2)"
  "$PY" -B ../tools/regress.py --root . --source src/token_bucket.py --edge-probe loop/03-perf/parity_probe_run4_iter2.py --max-mutants 400 --min-killed 1 --mutant-timeout 180 \
   --equivalent "5=TokenBucket._tokens_at now<=last -> <: $A; $P" \
   --equivalent "11=TokenBucket.try_acquire now>last -> >=: $B; $P" \
   --equivalent "14=KeyedLimiter.try_acquire now<F -> now<=F: $C; $P" \
   > loop/03-perf/regression_${TAG}.log 2>&1
  echo "regress_exit=$?" >> loop/03-perf/regression_${TAG}.log
}

(regress1) & (regress3) &
wait
echo "regress done $(date -Is)" >> "$LOG"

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
ab 03-token-bucket bench/baseline_run2_token_bucket.py s_median "--repeats 3" src/token_bucket.py ab_acquire_${TAG}.json
echo "ab3 done $(date -Is)" >> "$LOG"

[ -n "${AFTER_AB:-}" ] && eval "$AFTER_AB" >> "$LOG" 2>&1

for e in 01-hangul-chosung 03-token-bucket; do
  cp "$W/$e"/loop/03-perf/*_"$TAG".* "$SRC/$e/loop/03-perf/"
done
echo "end $(date -Is)" >> "$LOG"
touch "$WORK/DONE"
