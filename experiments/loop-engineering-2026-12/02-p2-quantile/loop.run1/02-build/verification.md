# Build verification: P² estimator (experiment 2)

Terminal status: **VERIFIED_PASS**, 2 iterations of max 5.

## Commands and observed results

| Gate | Command | Result |
| :-- | :-- | :-- |
| Static | `run_static_gates.py --strict-security src tests` | exit 0, 2 files, 0 errors (`static_gates.log`) |
| Tests iter 1 | `python3 -B -m unittest discover -s tests -v` | 12/12 pass (`tests_iter1.log`) |
| Mutant smoke iter 1 | `mutant_smoke.py --max-mutants 10 --timeout 60` | 10/10 "killed", 9 of them by timeout (rc 124), not by a test failure |
| Tests iter 2 | same | 12/12 pass (`tests_iter2.log`) |
| loop_guard iter 2 | `loop_guard.py record` without `--allow-test-update` | exit 13 TEST_TAMPERING_DETECTED (`loop_guard_iter2_tamper.json`), as expected |
| loop_guard iter 2 | same with `--allow-test-update` | exit 0 (`loop_guard_iter2.json`) |
| Mutant smoke iter 2 | `mutant_smoke.py --max-mutants 10 --timeout 30` | 10/10 killed, all by test failure (rc 1) (`mutant_smoke.json`) |

## Defect caught in the loop

- Iteration 1 mutant kills were timeouts. Cause, reproduced by hand: the differential test compared 3,000-element lists with `assertEqual`, whose difflib diff on failure ran past 100 s. The mutant did fail the test, but too slowly to report.
- Fix (test change, recorded with `--allow-test-update`): `assertSameSequence` keeps exact element-wise equality and reports the first mismatching index. The same mutant now fails in 0.06 s. No assertion was weakened.

## AC → test map

| Spec item | Test |
| :-- | :-- |
| AC-1 | `test_ac1_initialization_after_five` |
| AC-2 | `test_ac2_extremes_are_min_and_max` |
| AC-3, AC-4, AC-7 | `test_ac3_ac4_ac7_differential_vs_src2_reference` (7 p values incl. p < 0.5, 7 stream shapes, 3 seeds, exact equality vs an independent src-2 transliteration) |
| AC-4 | `test_ac4_desired_positions_not_accumulated` (200,000 steps) |
| AC-5 | `test_ac5_small_n_exact_with_half_even_rounding` |
| AC-6 | `test_ac6_marker_invariants` |
| AC-8 | `test_ac8_accuracy_uniform_100k` |
| D-1 | `test_d1_multiquantile_equals_independent_estimators`, `test_d1_extend_equals_repeated_add`, `test_d1_int_observations_accepted` |
| D-2 | `test_d2_invalid_inputs` |
| D-4 | `test_d4_constant_size_state` |

D-3 (float-for-float equality with src-2's operation order) is enforced by the exact-equality differential test.

## Additions not in spec.md

- `markers()` returns `(heights, positions)` so AC-1, AC-2 and AC-6 can be tested without reading private fields.

## Verification boundary

- The reference oracle is a transliteration of src-2 written for the tests. It is independent code, but from the same source as the implementation. Agreement with src-1 (Boost) is not tested, because the two sources disagree by design (AC-4).
- No hold-out test set was reserved.

Loop-guard ledger: `.loop-engineering/loop_guard.json` (copy: `loop/02-build/loop_guard_ledger.json`).
