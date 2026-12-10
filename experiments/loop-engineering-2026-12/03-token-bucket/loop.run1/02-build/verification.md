# Build verification: token bucket (experiment 3)

Terminal status: **VERIFIED_PASS**, 2 iterations of max 5.

## Commands and observed results

| Gate | Command | Result |
| :-- | :-- | :-- |
| Static | `run_static_gates.py --strict-security src tests` | exit 0, 2 files (`static_gates.log`) |
| Tests iter 1 | `python3 -B -m unittest discover -s tests -v` | 12/13; `test_ac4_conformance_property` failed: window 0..52, 61.0 > 10 + 20·2.5027 (`tests_iter1.log`) |
| loop_guard iter 1 | `loop_guard.py record --failed test_ac4_conformance_property` | exit 0, failure recorded (`loop_guard_iter1.json`) |
| Tests iter 2 | same | 13/13 (`tests_iter2.log`) |
| loop_guard iter 2 | without / with `--allow-test-update` | exit 13 TEST_TAMPERING_DETECTED as expected, then exit 0 |
| Bidirectional check | Go behaviour injected (`_last = now` unconditionally) | `test_ac4_conformance_property` and `test_d3_clock_backwards_no_double_credit` both fail |
| Mutant smoke | `mutant_smoke.py --max-mutants 10` | 8/10 killed; the 2 survivors are equivalent (below) (`mutant_smoke.json`) |

## Defect caught in the loop

- Iteration 1: the AC-4 test sorted granted events by raw clock reading. The trace includes clock steps backwards, and under D-3 the bucket's timeline is the running maximum of readings, so raw timestamps made spans look shorter than the bucket experienced. Measured on effective time, every seed's worst excess is ≤ 0 (seed 3: raw 3.96 vs effective 0.0).
- Fix (test change): AC-4 is measured on effective time. The comparison and tolerance are unchanged, and the bidirectional check shows the test still fails on the double-crediting Go behaviour.

## Equivalent mutants

- line 40 `now <= self._last` → `now < self._last`: at equality `min(burst, tokens + 0 * rate)` equals `tokens`.
- line 56 `now > self._last` → `now >= self._last`: at equality, assigning `_last = now` changes nothing.

## AC → test map

| Spec item | Test |
| :-- | :-- |
| AC-1 | `test_ac1_new_bucket_is_full` |
| AC-2 | `test_ac2_refill_is_capped_linear` |
| AC-3 | `test_ac3_differential_vs_oracle` (6 seeds × 3,000 requests, exact decisions and token counts), `test_ac3_refusal_changes_no_state` |
| AC-4 | `test_ac4_conformance_property` |
| AC-5 | `test_ac5_request_above_burst_always_refused` |
| D-1 | `test_d1_clock_used_when_now_omitted` |
| D-2 | `test_d2_invalid_arguments` |
| D-3 | `test_d3_clock_backwards_no_double_credit` (probe src-4 scenario) |
| D-4 | `test_d4_thread_safety_conformance` (8 threads, switch interval 1 µs, 0.3 s) |
| D-5 | `test_d5_keyed_matches_per_key_buckets`, `test_d5_eviction_is_unobservable`, `test_d5_recent_bucket_not_evicted` |

## Implementation notes

- As in src-1, the refilled token count is stored only on a grant, so a refusal leaves the state bit-identical (AC-3).
- D-5 is implemented as "evict when available(now) ≥ burst", the exact float condition under which a bucket equals a fresh one, rather than comparing idle time with burst/rate.

## Verification boundary

- D-4 checks the conformance bound under thread interleaving; it cannot prove the absence of every race. No free-threaded (no-GIL) build was tested.
- The real-clock path (`time.monotonic`) is exercised only by D-4; all other tests inject time.
