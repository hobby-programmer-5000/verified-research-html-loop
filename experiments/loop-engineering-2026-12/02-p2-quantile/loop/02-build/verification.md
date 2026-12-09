# Build verification: P² estimator (experiment 2, run2)

Terminal status: **VERIFIED_PASS**, 2 iterations (cap 5). Run1 history is kept in `loop.run1/02-build/`.

## Gates (exact commands in `tools/regress.py`; logs `gates_iter1.log`, `gates_iter2.log`)

| Gate | Command | Result (iteration 2) |
| :-- | :-- | :-- |
| Static | `run_static_gates.py --strict-security src tests` | exit 0 |
| Unit | `python3 -B -m unittest discover -s tests -v` | 13/13 pass |
| loop_guard | `loop_guard.py init`, then `record` (iteration 2 with `--allow-test-update`, reason recorded) | exit 0 (`loop_guard_init.json`, `loop_guard_ledger.json`) |
| Mutant smoke, all mutants | `mutant_smoke.py --max-mutants 200 --equivalent 4=... --equivalent 22=...` | 53 tested: 51 killed by a failing test, 2 declared equivalent with reasons, 0 survivors, 0 timeouts |
| Leak scan | `leak_pattern_scan.py src` | exit 0 |
| Cross-version | same suite on 3.10, 3.12, 3.14 and free-threaded 3.13t (GIL off) | 13/13 on each |

## Defects caught in the loop

1. Iteration 1, full mutant run (`mutant_smoke_full.json`): 3 survivors. The fixed tool printed each survivor's source line, which made them reviewable:
   - #4 `ns[:] = [0, 2 * p, 4 * p, 2 + 2 * p, 4]` (`+` → `-`): equivalent. `ns[3]` is overwritten before `_adjust`, its only reader, runs.
   - #22 `s = 1 if d > 0 else -1` (`>` → `>=`): equivalent. The branch requires d ≥ 1 or d ≤ −1, so d = 0 never reaches it.
   - #9 `elif x < q[4]` (`<` → `<=`): **not equivalent**. With a max of 0.0 and a new observation −0.0, src-2's branch stores −0.0; the mutant keeps 0.0. Added `test_d3_signed_zero_follows_src2_max_branch`; it fails on the mutant and passes on the build.

## AC → test map

| Criterion | Test(s) |
| :-- | :-- |
| AC-1 | `test_ac1_initialization_after_five` |
| AC-2 | `test_ac2_extremes_are_min_and_max` |
| AC-3, AC-4, AC-7 | `test_ac3_ac4_ac7_differential_vs_src2_reference` (exact equality vs an independent src-2 transliteration) |
| AC-4 | `test_ac4_desired_positions_not_accumulated` (200,000 steps) |
| AC-5 | `test_ac5_small_n_exact_with_half_even_rounding` |
| AC-6 | `test_ac6_marker_invariants` |
| AC-8 | `test_ac8_accuracy_on_boost_test_stream` (first 100,000 values of lagged_fibonacci607, default seed; port `tests/lfib607.py` is bit-identical to compiled Boost per research src-7; checks error vs sample quantile and vs true p) |
| D-1 | `test_d1_multiquantile_equals_independent_estimators`, `test_d1_extend_equals_repeated_add`, `test_d1_int_observations_accepted` |
| D-2 | `test_d2_invalid_inputs` |
| D-3 | exact-equality differential test, plus `test_d3_signed_zero_follows_src2_max_branch` (sign of zero) |
| D-4 | `test_d4_constant_size_state` |

## Notes

- The reference oracle in the tests transliterates src-2. Research src-6 separately confirmed the src-1 (Boost) transliteration against compiled Boost; the build follows src-2, so it is not expected to equal Boost (conflict disclosed in the brief).
- Locked suite: `tests/test_p2.py` and helper `tests/lfib607.py`; SHA-256 baseline in `.loop-engineering/loop_guard.json` (copy `loop_guard_ledger.json`).

## Build run 2 (after back-edge perf → research; research run 2 read the P² paper and the src-2 author's posts)

Terminal status: **VERIFIED_PASS**, 1 iteration. The spec change was a relabel: AC-7 (adjusting order 1→3 for p ≥ 0.5, 3→1 for p < 0.5) moved from flagged assumption to hard criterion; AC-1, AC-3, AC-4 gained sources. `src/p2.py` and the tests are unchanged (the perf-stage source is the one gated).

- Bidirectional check that AC-7 is enforced by the locked suite: forcing the order to 1→3 for every p, and separately to 3→1 for every p, each makes `test_ac3_ac4_ac7_differential_vs_src2_reference` fail (first mismatch e.g. `(1, 'uniform', 0.5)` at index 18); the unmodified source passes. Research probe src-11 explains why this test can see it: the order changes the estimate for p < 0.5 in 12,050 of 18,000 stream/p pairs.
- `tools/run_exp2_build_run2.sh` → `gates_run2.log`: static exit 0; 15/15 tests; parity edge probe exit 0; loop_guard record exit 0; mutant smoke 105 tested, 100 killed, 5 declared equivalent (same declarations as perf iteration 2), 0 timeouts; leak scan exit 0; 15/15 on 3.10, 3.12, 3.14, 3.13t; OVERALL PASS.
- AC → test map: AC-7 stays on `test_ac3_ac4_ac7_differential_vs_src2_reference`.
