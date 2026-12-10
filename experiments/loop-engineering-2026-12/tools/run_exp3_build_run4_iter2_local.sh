#!/bin/bash
# exp3 build run 4 iteration 2 (after the perf -> research back-edge for clean-room run 4: F moves only on grants,
# refused or raising calls change nothing, AC-3). Iteration 1 is run_exp3_build_run4_local.sh (gates_run4_iter2_local.log).
# exp3 build run 4 (new pipeline run after the B-6 clean-room review), local Windows.
# Fixes D-2 (numbers beyond float range raise ValueError, not OverflowError) and D-5 with the user's decision
# (2026-12-11): KeyedLimiter decides at the limiter-wide monotonic time F = max(now, F); evict_idle judges fullness
# at min(now, F) and never moves F. The inlined decision no longer branches on now <= last (now >= F >= last always),
# so the run-3 mutants #14/#20 are gone; mutant numbers below follow src/token_bucket.py of build run 4.
# Edge probe: parity_probe_run4_iter2.py (baseline run 2 fed with the effective time max(now, F), OverflowError -> ValueError
# allowed, nothing else); parity_probe.py stays as the run-3 evidence and now differs by design.
# Usage: PY=/path/to/python3.13 bash tools/run_exp3_build_run4_local.sh   (writes loop/02-build/gates_run4_iter2_local.log)
cd "$(dirname "$0")/../03-token-bucket" || exit 1
PY="${PY:?set PY to a CPython 3.13 interpreter}"
P="invariant 0 <= tokens <= burst, tokens never -0.0: proof in loop/02-build/verification.md (build run 3) and locked test test_ac2_ac3_invariant_tokens_in_range_and_never_negative_zero"
A="at now==last (finite: D-2 rejects inf) the mutant returns min(burst, tokens+0.0) == tokens since 0 <= tokens <= burst and tokens is never -0.0"
B="at now==last it stores an equal value (0.0 vs -0.0 only); last is read only by comparisons and by now-last when now>last, where both signs of zero give the same result"
C="at now==F the mutant replaces now by F: equal floats (they can differ only as 0.0 vs -0.0); the effective now is used only in comparisons, in min(now, F), as a bucket's last, as the new F on a grant, and in now-last times a finite positive rate added to tokens >= 0 that are never -0.0, all of which give the same results for either sign of zero (proof in loop/02-build/verification.md, build run 4 iteration 2)"
"$PY" -B ../tools/regress.py --root . --source src/token_bucket.py --edge-probe loop/03-perf/parity_probe_run4_iter2.py --max-mutants 400 --min-killed 1 --mutant-timeout 180 \
 --equivalent "5=TokenBucket._tokens_at now<=last -> <: $A; $P" \
 --equivalent "11=TokenBucket.try_acquire now>last -> >=: $B; $P" \
 --equivalent "14=KeyedLimiter.try_acquire now<F -> now<=F: $C; $P" \
 --allow-test-update "build run4 iteration 2 (clean-room run 4, spec AC-3/D-2/D-3/D-5 of research run 4 iteration 2, user decision 2026-12-11: F moves only on grants): test_d3_keyed_matches_oracle_on_effective_time now moves its floor only on grants and stores a new key's oracle bucket only on a grant (the spec change; it failed on the iteration-1 code); test_d5_recent_bucket_not_evicted: two comments only (F stays 0 after the refusal), no assertion changed. Added: test_ac3_keyed_refused_or_raising_call_changes_no_state (V1 and refused-request reproductions; failed before the fix), test_d5_eviction_judged_at_min_of_now_and_f, test_d5_eviction_threshold_is_exact, test_d3_keyed_negative_times_before_first_grant, test_d2_positive_value_that_rounds_to_zero_is_rejected (the clean-room surviving mutants: each killed by hand). No assertion removed or weakened." \
 > loop/02-build/gates_run4_iter2_local.log 2>&1
echo "regress_exit=$?" >> loop/02-build/gates_run4_iter2_local.log
touch loop/02-build/gates_run4_iter2_local.DONE
