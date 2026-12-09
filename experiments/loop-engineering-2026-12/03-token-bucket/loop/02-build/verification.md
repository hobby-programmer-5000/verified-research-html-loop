# Build verification: token bucket rate limiter (experiment 3, run 2)

Terminal status: **VERIFIED_PASS**. Build run 1 used 2 iterations of 5 and found a race (below), then the back-edge build → research (1/2) extended D-2 to time values. Build run 2 used 2 iterations.

## Commands and observed results

All gates run through `tools/regress.py` (static gates `--strict-security`, `unittest discover`, `loop_guard.py record`, `mutant_smoke.py --max-mutants 400 --timeout 180`, `leak_pattern_scan.py`, locked suite on CPython 3.10, 3.12, 3.14 and 3.13 free-threaded).

| Run / iteration | Script | Result |
| :-- | :-- | :-- |
| run 1, iter 1 | (gates_iter1.log) | new test `test_d4_keyed_concurrent_acquire_and_evict_never_exceed_burst` failed on all 4 interpreters: race found |
| run 1, iter 2 | `tools/run_exp3_build_iter2.sh` | OVERALL PASS after the fix; survivors #1, #7 (`gates_iter2.log`) |
| run 2, iter 1 | `tools/run_exp3_build_run2.sh` (`--allow-test-update`) | OVERALL PASS, 15/15 tests; survivors #1, #7 (`gates_run2.log`) |
| run 2, iter 2 | `tools/run_exp3_build_run2_iter2.sh` | OVERALL PASS; mutants 11 tested, 9 killed, 2 declared equivalent, 0 timeouts; 15/15 on 3.10, 3.12, 3.14, 3.13t (`gates_run2_iter2.log`) |

## Defects caught

1. **Race in `KeyedLimiter.try_acquire`** (run 1): the bucket was looked up under the limiter lock but consumed outside it, so `evict_idle` could drop a full bucket in between and a later call got a fresh full one. Dense probe (`tools/race_probe_keyed2.py`): 20/6000 keys over burst with the GIL, 50/6000 on 3.13t. Fix: decide inside `with self._lock` (lock order limiter → bucket, as in `evict_idle`); probe 0/40000 on both.
2. **`now = inf` refilled an empty bucket** (inf − inf = nan, run 1 survivor #1): spec gap, resolved by research run 2 (D-2: time values must be finite reals). Implementation: `_time()` on every time value; test `test_d2_time_values_must_be_finite_reals` fails on the pre-change code and passes now.

## Equivalent mutants (run 2, iter 2)

`probe_equivalent_mutants.py` compares every public result (repr of `available`, every decision, `evict_idle` counts) of the source and each mutant on 60,000 random operation sequences rich in repeated timestamps, signed zeros, backwards jumps and magnitudes up to 1e15. Output (`probe_equivalent_mutants_output.txt`): `mutant1_differing=0 mutant7_differing=0`; a control mutant (`tokens >= n` → `>`) differs in 50,652 sequences, so the probe can see boundary changes.

- #1 `now <= self._last` → `<`: at `now == last` the mutant returns `min(burst, tokens + 0.0)`, equal to `tokens` because 0 ≤ tokens ≤ burst always holds and tokens is never −0.0. Only `now = inf` told them apart, and D-2 now rejects it.
- #7 `now > self._last` → `>=`: at `now == last` it stores an equal value.

## AC → test map

| Spec ID | Tests |
| :-- | :-- |
| AC-1 | `test_ac1_new_bucket_is_full` |
| AC-2 | `test_ac2_refill_is_capped_linear` |
| AC-3 | `test_ac3_differential_vs_oracle`, `test_ac3_refusal_changes_no_state` |
| AC-4 | `test_ac4_conformance_property` |
| AC-5 | `test_ac5_request_above_burst_always_refused` |
| D-1 | `test_d1_clock_used_when_now_omitted` |
| D-2 | `test_d2_invalid_arguments`, `test_d2_time_values_must_be_finite_reals` |
| D-3 | `test_d3_clock_backwards_no_double_credit` |
| D-4 | `test_d4_thread_safety_conformance`, `test_d4_keyed_concurrent_acquire_and_evict_never_exceed_burst` |
| D-5 | `test_d5_keyed_matches_per_key_buckets`, `test_d5_eviction_is_unobservable`, `test_d5_recent_bucket_not_evicted` |

## Correctness oracle for stage 3

Locked suite `tests/` (SHA-256 baseline in `.loop-engineering/loop_guard.json`, 5 passing records). Stage 3 must keep the single-lock decision of `KeyedLimiter.try_acquire` and `_time()` validation.

## Verification boundary

Offline, this container (4 CPUs). Thread-safety evidence is probabilistic (stress tests and probes), not a proof; no TSan-style tool exists for CPython code.
