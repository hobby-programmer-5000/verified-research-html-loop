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

## Build run 3 (after back-edge perf → research; research run 3: P-1 = user decision D-1, C-3 URL pinning), local Windows

B-4: the four equivalent-mutant declarations (#5, #11, #14, #20 on the perf-stage source) rested on a random probe only. Their premise is now a locked property test plus the short proof below.

**Invariant I.** For every bucket, after construction and after every public call: `0 ≤ tokens ≤ burst`, and `tokens` is not −0.0.

*Proof* (IEEE 754 binary64, round to nearest; `rate`, `burst`, `n` are finite and > 0 by `_positive`, times are finite by `_time`, D-2):

1. Construction: `tokens = burst`, finite and > 0.
2. Refill, `now > last`: the rounded difference `d = now − last` of two finite values with `now > last` is ≥ +0.0 (never −0.0), `d·rate ≥ +0.0`, so `tokens + d·rate ≥ tokens ≥ 0` by monotonic rounding, and the sum is −0.0 only if both terms are −0.0, which neither is. `min(burst, ·)` keeps it ≤ burst. If `d·rate` overflows to +inf, `min` returns `burst`.
3. No refill, `now ≤ last`: `tokens` is returned unchanged.
4. Grant: only when `tokens ≥ n`; then `0 ≤ tokens − n ≤ tokens ≤ burst` by monotonic rounding, and `x − x = +0.0` in round-to-nearest, so an exact grant leaves +0.0, never −0.0. Refusals change nothing.
5. `evict_idle` only removes buckets; a recreated bucket is case 1.

**Consequences for the declared mutants.**

- #5 / #14 (`now <= last` → `<`): they differ only at `now == last`, where the mutant computes `min(burst, tokens + 0.0·rate) = min(burst, tokens + 0.0)`. With I, `tokens + 0.0 == tokens` with the same sign (only −0.0 + 0.0 would become +0.0), and `min(burst, tokens) = tokens`.
- #11 / #20 (`now > last` → `>=`): they differ only at `now == last`, where the mutant stores `last = now`, equal to the old value (they can differ only as 0.0 vs −0.0). `last` is read only by comparisons (sign-blind) and by `now − last` when `now > last`; if `last` is a zero then `now > 0` and `now − 0.0 == now − (−0.0)`. Unobservable.

**Test.** `test_ac2_ac3_invariant_tokens_in_range_and_never_negative_zero` (AC-2, AC-3): 300 random cases × 200 operations on TokenBucket and the inlined KeyedLimiter path (with `evict_idle`), timestamps repeating, jumping backwards, set to ±0.0 and scaled up to 1e15; rates 1e-3…1e6, bursts 1e-3…1e3. It checks I after every call. It fails on two invariant-breaking mutants applied by hand: dropping `min(burst, …)` in the inlined path (tokens 701.87 > burst 3.49) and storing `-(n - tokens)` (−0.0 after an exact grant).

| Iteration | Command | Result |
| :-- | :-- | :-- |
| 1 | `PY=<CPython 3.13> bash tools/run_exp3_build_run3_local.sh` (regress.py with the perf-stage equivalent declarations #5, #11, #14, #20 now citing this proof and test, `--allow-test-update`) | OVERALL PASS; 16/16 tests on 3.13, 3.10, 3.12, 3.14, 3.13t; mutants 24 tested, 20 killed, 4 declared equivalent, 0 timeouts (`gates_run3_local.log`) |

Terminal status: **VERIFIED_PASS**, 1 iteration of max 5. Source unchanged; the test file gained one test (added only). AC → test map: AC-2 and AC-3 also `test_ac2_ac3_invariant_tokens_in_range_and_never_negative_zero`.

## Build run 4 (new pipeline run after the B-6 clean-room review; research run 4: D-2 overflow, D-3/D-5 limiter time), local Windows

The run-2 ledger (back-edges 2/2) is kept in `.loop-engineering.run2/`; run 4 is a new ledger. B-6 (`../B6_CLEANROOM_REVIEW.md`) reproduced two spec violations, both fixed here:

- **D-2**: `10**400` (or `Fraction(10**400)`) as rate, burst, n or a time raised OverflowError. `_positive` and `_time` now map OverflowError from `float()` to ValueError on both the int/float fast path and the general path.
- **D-5**: `evict_idle(now)` judged fullness at `now`, so with explicit times that go backwards a recreated bucket granted what the kept bucket refused (rate 1, burst 10: acquire 10 at t=0, `evict_idle(now=10)`, acquire 10 at t=5 → True vs False). User decision (2026-12-11): `KeyedLimiter` keeps one monotonic time F, decides every request at max(now, F) and evicts the buckets that are full at min(now, F); `evict_idle` never moves F.

**Why eviction is now unobservable.** Every bucket's `last` is an effective time, so last ≤ F, and every later decision uses an effective time t ≥ F. A bucket full at a ≤ F is full at every t ≥ a (refill is monotonic and capped). At a later decision at t, the kept bucket and the fresh one a recreating request would build both hold `burst` tokens. A grant leaves both at `burst − n` with `last = t`. A refusal (n > burst) changes neither, and both stay full at every later t' ≥ t. Induction over the calls gives identical decisions.

**Inlined decision.** Since t ≥ F ≥ last, the `now <= last` branch is gone: `tokens = min(burst, tokens + (t − last)·rate)` and `last = t` unconditionally. At t == last the added term is ±0.0, which leaves tokens unchanged by invariant I (build run 3). That run's mutants #14/#20 on the removed branches no longer exist.

**Equivalent mutant #14 (`now < F` → `now <= F`).** It differs only when now == F. The mutant then sets `now = F` instead of `F = now`. The two are equal floats and can differ only as 0.0 vs −0.0. The effective time and F are used only in `<` comparisons and `min(now, F)` (sign-blind for the result's value), as a bucket's `last` (read by the same operations), and in `(t − last)·rate`. That product is ±0.0 or the same non-zero value for either sign of a zero operand, and adding ±0.0 to tokens ≥ 0 that are never −0.0 returns tokens. #5 and #11 are the run-3 declarations on the unchanged `TokenBucket`.

**Tests** (all failed before the fix: `test_d2_numbers…` with OverflowError, the other four with wrong decisions or eviction counts):
`test_d2_numbers_too_large_for_float_raise_value_error`, `test_d3_keyed_limiter_time_is_limiter_wide_and_monotonic` (also pins no double credit on the keyed path, the D-3 gap of B-6), `test_d3_keyed_matches_oracle_on_effective_time`, `test_d5_eviction_is_unobservable_with_backward_times` (contains the B-6 reproduction). Changed with `--allow-test-update`: `test_d5_recent_bucket_not_evicted` (D-5 changed: `evict_idle(now=10)` after the last request at 9.9 keeps the refilling bucket; it is evicted once a request reaches t=10).

**Edge probe.** `loop/03-perf/parity_probe_run4.py` uses the traces of `parity_probe.py` against `bench/baseline_run2_token_bucket.py`. The baseline gets the effective times max(now, F) and min(now, F), and its OverflowError may map to ValueError; nothing else may differ. Result: 601,441 results checked, 0 mismatches, 2,376 overflow cases mapped, 178,378 keyed requests raised to F. `parity_probe.py` now differs by design (106,996 mismatches) and stays as run-3 evidence. The A/B workload uses non-decreasing times only, and its checksum is unchanged: `998d40c0…` for both src and baseline.

| Iteration | Command | Result |
| :-- | :-- | :-- |
| 1 | `PY=<CPython 3.13> bash tools/run_exp3_build_run4_local.sh` | OVERALL PASS; 20/20 tests on 3.13, 3.10, 3.12, 3.14, 3.13t (3.10 28.3 s, 3.12 27.9 s); mutants 23 tested, 20 killed, 3 declared equivalent (#5, #11, #14), 0 timeouts (`gates_run4_local.log`) |

Terminal status: **VERIFIED_PASS**, 1 iteration of max 5. AC → test map additions: D-2 `test_d2_numbers_too_large_for_float_raise_value_error`; D-3 `test_d3_keyed_limiter_time_is_limiter_wide_and_monotonic`, `test_d3_keyed_matches_oracle_on_effective_time`; D-5 `test_d5_eviction_is_unobservable_with_backward_times`.
Not covered (from B-6, outside this run's scope): the lock in `evict_idle` is still not pinned by a test; a refused first request for a new key still stores a bucket.

### Build run 4, iteration 2 (after the perf → research back-edge for the run-4 clean-room review)

The run-4 clean-room review (`../B6_CLEANROOM_REVIEW_RUN4.md`, findings reproduced) found that iteration 1 broke AC-3. A refused request moved F and stored a bucket for a new key. A call that raised TypeError for an unhashable key had already moved F (V1). User decision (2026-12-11): F moves only on grants. Refused or raising calls change nothing.

- `try_acquire` validates n and the time before taking the lock, as before. Under the lock it raises the time to F, then looks the key up, which is where an unhashable key raises, before any change. A new key's tokens are `burst`, and its bucket is stored only on a grant. F is set to the effective time only on a grant.
- The eviction proof of iteration 1 still holds. Every bucket's `last` is a grant time ≤ F, every decision uses an effective time ≥ F, and F moves only on grants. A refused decision at an effective time above F changes nothing. A kept full bucket and the absent bucket of an evicted key both give `burst` tokens, so they decide alike.
- #14 (`now < F` → `<=`) now only replaces `now` by an equal F. That value is used as before and also as the new F on a grant, which is sign-blind for the same reasons.

Tests: `test_ac3_keyed_refused_or_raising_call_changes_no_state` (V1 and refused-request reproductions; it failed on iteration 1). `test_d3_keyed_matches_oracle_on_effective_time` was changed with `--allow-test-update`: its floor and its new-key oracle bucket now move only on grants. Four tests were added for the review's surviving mutants, each killed by hand: `test_d5_eviction_judged_at_min_of_now_and_f` (evict at F), `test_d5_eviction_threshold_is_exact` (tolerance `>= burst*0.9999999`), `test_d3_keyed_negative_times_before_first_grant` (F initialised to 0) and `test_d2_positive_value_that_rounds_to_zero_is_rejected` (spec D-2 underflow). The hand mutants "F moves on every call", "store bucket on refusal" and "no F update on grant" are also killed.

Edge probe `loop/03-perf/parity_probe_run4_iter2.py`. F moves only on grants. The baseline's bucket for a refused new key is dropped (984 times). V1 is checked explicitly. Result: 601,443 checked, 0 mismatches. The A/B checksum is unchanged (`998d40c0…`).

| Iteration | Command | Result |
| :-- | :-- | :-- |
| 2 | `PY=<CPython 3.13> bash tools/run_exp3_build_run4_iter2_local.sh` | OVERALL PASS; 25/25 tests on 3.13, 3.10, 3.12, 3.14, 3.13t; mutants 23 tested, 20 killed, 3 declared equivalent (#5, #11, #14), 0 timeouts (`gates_run4_iter2_local.log`) |

Terminal status: **VERIFIED_PASS**, iteration 2 of max 5. Still open from the review: `TokenBucket` alone keeps D-3's per-bucket rule, so AC-4 holds on its effective time, not on raw backward `now`. The lock in `evict_idle` is still not pinned by a test.

### Build run 4, iteration 3 (after the last perf → research back-edge, clean-room run 4 iteration 2)

The second run-4 review (`../B6_CLEANROOM_REVIEW_RUN4_ITER2.md`, reproduced) found the following:
- AC-5 does not hold beyond float precision: `TokenBucket(1, 2**53).try_acquire(2**53 + 1)` is granted. This has been so since run 1. Spec D-2 now states that every number is converted to binary64 first and that the criteria apply to the converted values. The code is unchanged, and `test_ac5_comparisons_use_binary64_values` pins the behaviour.
- Test gaps: the default `n=1` of `KeyedLimiter.try_acquire`; non-float reals accepted as times; float-subclass inf/nan values rejected on the general validation path. Added `test_d1_keyed_default_n_is_one`, `test_d2_non_float_reals_accepted_as_times` and `test_d2_float_subclass_values_take_the_checked_path`. Each one kills its mutant by hand. src is unchanged.

| Iteration | Command | Result |
| :-- | :-- | :-- |
| 3 | `PY=<CPython 3.13> bash tools/run_exp3_build_run4_iter3_local.sh` | OVERALL PASS; 29/29 tests on 3.13, 3.10, 3.12, 3.14, 3.13t; mutants 23 tested, 20 killed, 3 declared equivalent (`gates_run4_iter3_local.log`) |

Terminal status: **VERIFIED_PASS**, iteration 3 of max 5. Not addressed: loop_guard's iteration counter is cumulative across pipeline runs (10 > max 5), because `loop_guard.json` was carried over on purpose to keep the locked oracle. This is tooling, not module behaviour.
