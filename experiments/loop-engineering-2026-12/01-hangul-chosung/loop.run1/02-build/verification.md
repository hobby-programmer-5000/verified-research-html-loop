# Stage 2 verification: 한글 초성 검색

**Terminal status:** VERIFIED_PASS (loop_guard iteration 2 of max 5)

## Commands and observed results

| Gate | Command | Result |
| :--- | :--- | :--- |
| Tier 1 static/security | `run_static_gates.py --strict-security src tests` | PASS, 2 files, 0 errors (`static_gates.log`) |
| Tier 2 unit + differential | `python -B -m unittest discover -s tests` | 13/13 OK (`tests_iter2.log`) |
| Tier 3 loop guard | `loop_guard.py record --iteration 2 --allow-test-update` | VERIFIED_PASS, 0 regressions |
| 1-mutant smoke | `mutant_smoke.py --source src/chosung.py --max-mutants 8` | 8/8 killed (`mutant_smoke.json`) |

## AC → test map

| Spec ID | Test |
| :--- | :--- |
| AC-1 | `test_ac1_choseong_all_11172_syllables`, `test_ac1_non_syllables_have_no_choseong` |
| AC-2 | `test_ac2_exactly_19_compat_letters_in_order` |
| AC-3 | `test_ac3_non_choseong_compat_letters_are_literal` |
| AC-4 | `test_ac4_conjoining_choseong_in_query` |
| AC-5 | `test_ac5_nfd_haystack_is_normalized` |
| D-1 | `test_d1_mixed_query_syllable_and_choseong` |
| D-2 | `test_d2_contiguous_substring_any_position` |
| D-3 | `test_d3_empty_query_matches_all_in_order` |
| D-4 | `test_d4_non_hangul_literal_case_sensitive` |
| all | `test_differential_random_vs_oracle` (300 queries × 400 items vs an independent `unicodedata` oracle) |

## Defects caught during the loop

1. Iteration 1: `test_ac4` expected `[1]` for query `ᄂ`, but `강하늘` contains `늘` (choseong ㄴ), so D-2 requires `[0, 1]`. The independent oracle confirmed `[0, 1]`. The test was corrected (assertions 21 → 22, adds a `ᄂᄆ → [1]` case). loop_guard flagged the change as `TEST_TAMPERING_DETECTED` (exit 13) until it was recorded with `--allow-test-update`.
2. Process error: an earlier loop_guard ledger recorded iteration 2 as all-passing while the suite still failed (the test edit had silently not applied). That ledger is kept as `loop_guard_INVALID-iter2-false-pass.json`; the ledger was restarted before any test change, so the lock baseline is the original test file.

## Correctness oracle for stage 3

Locked suite: `tests/test_chosung.py` (SHA-256 baseline in `.loop-engineering/loop_guard.json`). The differential test is the main guard against optimization regressions.

## Verification boundary

Everything above ran offline in this container (Python 3.13.18, UCD 15.1.0). Behaviour on other Python versions/UCD versions was not tested.
