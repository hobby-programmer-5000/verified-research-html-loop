#!/bin/bash
# exp3 build run 3 (after the D-1/C-3 research back-edge), local Windows: B-4, the invariant behind the four
# equivalent-mutant declarations is now a locked property test plus a short proof (loop/02-build/verification.md).
# The source is the perf-stage version, so the mutant numbers and declarations are those of run_exp3_perf_iter2.sh.
# Usage: PY=/path/to/python3.13 bash tools/run_exp3_build_run3_local.sh   (writes loop/02-build/gates_run3_local.log)
cd "$(dirname "$0")/../03-token-bucket" || exit 1
PY="${PY:?set PY to a CPython 3.13 interpreter}"
P="invariant 0 <= tokens <= burst, tokens never -0.0: proof in loop/02-build/verification.md (build run 3) and locked test test_ac2_ac3_invariant_tokens_in_range_and_never_negative_zero; random probe loop/03-perf/probe_equivalent_mutants.py: 60000 sequences, 0 differing public results"
A="at now==last (finite: D-2 rejects inf) the mutant returns min(burst, tokens+0.0) == tokens since 0 <= tokens <= burst and tokens is never -0.0"
B="at now==last it stores an equal value (0.0 vs -0.0 only); last is read only by comparisons and by now-last when now>last, where both signs of zero give the same result"
"$PY" -B ../tools/regress.py --root . --source src/token_bucket.py --edge-probe loop/03-perf/parity_probe.py --max-mutants 400 --min-killed 1 --mutant-timeout 180 \
 --equivalent "5=TokenBucket._tokens_at now<=last -> <: $A; $P" \
 --equivalent "11=TokenBucket.try_acquire now>last -> >=: $B; $P" \
 --equivalent "14=KeyedLimiter inlined now<=last -> <: $A; $P" \
 --equivalent "20=KeyedLimiter inlined now>last -> >=: $B; $P" \
 --allow-test-update "build run3 (B-4): added test_ac2_ac3_invariant_tokens_in_range_and_never_negative_zero, a property test of 0 <= tokens <= burst and tokens != -0.0 after every operation (TokenBucket and the inlined KeyedLimiter path; repeated timestamps, signed zeros, backward jumps, magnitudes to 1e15), the premise of the four equivalent-mutant declarations. Added only; no existing test changed." \
 > loop/02-build/gates_run3_local.log 2>&1
echo "regress_exit=$?" >> loop/02-build/gates_run3_local.log
touch loop/02-build/gates_run3_local.DONE
