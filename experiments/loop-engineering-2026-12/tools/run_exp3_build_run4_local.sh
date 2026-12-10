#!/bin/bash
# exp3 build run 4 (new pipeline run after the B-6 clean-room review), local Windows.
# Fixes D-2 (numbers beyond float range raise ValueError, not OverflowError) and D-5 with the user's decision
# (2026-12-11): KeyedLimiter decides at the limiter-wide monotonic time F = max(now, F); evict_idle judges fullness
# at min(now, F) and never moves F. The inlined decision no longer branches on now <= last (now >= F >= last always),
# so the run-3 mutants #14/#20 are gone; mutant numbers below follow src/token_bucket.py of build run 4.
# Edge probe: parity_probe_run4.py (baseline run 2 fed with the effective time max(now, F), OverflowError -> ValueError
# allowed, nothing else); parity_probe.py stays as the run-3 evidence and now differs by design.
# Usage: PY=/path/to/python3.13 bash tools/run_exp3_build_run4_local.sh   (writes loop/02-build/gates_run4_local.log)
cd "$(dirname "$0")/../03-token-bucket" || exit 1
PY="${PY:?set PY to a CPython 3.13 interpreter}"
P="invariant 0 <= tokens <= burst, tokens never -0.0: proof in loop/02-build/verification.md (build run 3) and locked test test_ac2_ac3_invariant_tokens_in_range_and_never_negative_zero"
A="at now==last (finite: D-2 rejects inf) the mutant returns min(burst, tokens+0.0) == tokens since 0 <= tokens <= burst and tokens is never -0.0"
B="at now==last it stores an equal value (0.0 vs -0.0 only); last is read only by comparisons and by now-last when now>last, where both signs of zero give the same result"
C="at now==F the mutant assigns now=F instead of F=now: both are equal floats (they can differ only as 0.0 vs -0.0); F and the effective now are used only in comparisons, in min(now, F), as a bucket's last, and in now-last times a finite positive rate added to tokens >= 0 that are never -0.0, all of which give the same results for either sign of zero (proof in loop/02-build/verification.md, build run 4)"
"$PY" -B ../tools/regress.py --root . --source src/token_bucket.py --edge-probe loop/03-perf/parity_probe_run4.py --max-mutants 400 --min-killed 1 --mutant-timeout 180 \
 --equivalent "5=TokenBucket._tokens_at now<=last -> <: $A; $P" \
 --equivalent "11=TokenBucket.try_acquire now>last -> >=: $B; $P" \
 --equivalent "14=KeyedLimiter.try_acquire now<F -> now<=F: $C; $P" \
 --allow-test-update "build run4 (B-6, research run 4 spec D-2/D-3/D-5, user decision 2026-12-11): test_d5_recent_bucket_not_evicted changed because D-5 changed: evict_idle(now=10.0) after the last request at 9.9 now judges at min(10, F=9.9) and keeps the refilling bucket (the old rule evicted at now=10, the behaviour B-6 showed can change a later decision); the test now also requires that the bucket is evicted once a request has reached t=10 and that the recreated bucket grants 10. Added: test_d2_numbers_too_large_for_float_raise_value_error, test_d3_keyed_limiter_time_is_limiter_wide_and_monotonic, test_d3_keyed_matches_oracle_on_effective_time, test_d5_eviction_is_unobservable_with_backward_times (includes the B-6 reproduction). All failed before the fix. No other test changed." \
 > loop/02-build/gates_run4_local.log 2>&1
echo "regress_exit=$?" >> loop/02-build/gates_run4_local.log
touch loop/02-build/gates_run4_local.DONE
