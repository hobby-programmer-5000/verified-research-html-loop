# Build verification: Hangul choseong search (experiment 1, run2)

Terminal status: **VERIFIED_PASS**, 1 iteration of max 5 (the test fix from run1 is already in the locked suite).

Run1 history (wrong test expectation, a false all-pass loop_guard record) is kept in `loop.run1/02-build/`.

## Commands and observed results

| Gate | Command | Result |
| :-- | :-- | :-- |
| Static | `run_static_gates.py --strict-security src tests` | exit 0 (`static_gates.log`) |
| Tests | `python3 -B -m unittest discover -s tests -v` | 13/13 (`tests_iter1.log`) |
| loop_guard | `loop_guard.py init` then `record` | exit 0 (`loop_guard_init.json`, `loop_guard_iter1.json`) |
| Mutant smoke (fixed tool) | `mutant_smoke.py --max-mutants 10 --timeout 120` | 9 tested, 9 killed by test failure, 0 timeouts, 0 declared equivalent (`mutant_smoke.json`) |
| Other Python / UCD versions | locked suite on 3.10.20 (UCD 13.0.0), 3.12.13 (15.0.0), 3.14.6 (16.0.0), 3.13.14 free-threaded (15.1.0) | 13/13 on each (`tests_crossversion.log`) |

## AC → test map

| Spec ID | Test |
| :--- | :--- |
| AC-1 | `test_ac1_choseong_all_11172_syllables`, `test_ac1_non_syllables_have_no_choseong` |
| AC-2 | `test_ac2_exactly_19_compat_letters_in_order` |
| AC-3 | `test_ac3_non_choseong_compat_letters_are_literal` |
| AC-4 | `test_ac4_conjoining_choseong_in_query` |
| AC-5 | `test_ac5_nfd_haystack_is_normalized` (AC-5 is ENTAILED in run2 via NormalizationTest) |
| D-1 | `test_d1_mixed_query_syllable_and_choseong` |
| D-2 | `test_d2_contiguous_substring_any_position` |
| D-3 | `test_d3_empty_query_matches_all_in_order` |
| D-4 | `test_d4_non_hangul_literal_case_sensitive` |
| all | `test_differential_random_vs_oracle` (300 queries × 400 items vs an independent `unicodedata` oracle) |

## Correctness oracle for stage 3

Locked suite `tests/test_chosung.py`; SHA-256 baseline in `.loop-engineering/loop_guard.json` (copy `loop_guard_ledger.json`).

## Verification boundary

Offline in this container. The oracle itself is built on the interpreter's `unicodedata`, so the cross-version runs check agreement with each UCD version, not with an external reference.

## Build run 2 (after back-edge perf → research; research run 2 added Unicode 18.0 ch.3 §3.12, src-5)

Terminal status: **VERIFIED_PASS**, 2 iterations of max 5. Source `src/chosung.py` unchanged; the spec change was source-only (AC constants now cite src-5), so no test expectation changed.

| Iteration | Command | Result |
| :-- | :-- | :-- |
| 1 | `tools/run_exp1_build_run2.sh` (regress.py: static, unittest, edge probe, loop_guard record, mutant smoke `--max-mutants 400 --timeout 180`, leak scan, 3.10/3.12/3.14/3.13t) | OVERALL PASS, but mutant smoke 18 tested, 17 killed, **1 TIMEOUT** (`gates_run2.log`) |
| 2 | `tools/run_exp1_build_run2_iter2.sh` (same, `--allow-test-update`) | OVERALL PASS; mutant smoke 18/18 killed, 0 timeouts, 0 equivalent; 15/15 tests on all four interpreters (`gates_run2_iter2.log`) |

Defect found in iteration 1: mutant #14 (`pos = starts[i + 1]` → `starts[i - 1]`, line 110) makes `_search_blob` rescan an earlier item forever. The suite did detect nothing; it hung until the 180 s limit, and the fixed `mutant_smoke.py` correctly refuses to count a timeout as a kill. Fix (tests only, `--allow-test-update`):

- `TestSpec.setUp`/`tearDown`: a 20 s `SIGALRM` watchdog per test (POSIX; skipped where `setitimer` is absent), so a non-terminating search fails its test instead of hanging the suite. With #14 applied, the suite now ends in about 41 s with 2 failures and 2 watchdog errors.
- `test_d2_multi_hit_search_advances_past_each_hit` (D-2): `["가", "나", "가가", "다가", "가"]`, query `ㄱ` → `[0, 2, 3, 4]`; #14 fails it in 1 ms with a wrong answer.

AC → test map additions: D-2 also `test_d2_multi_hit_search_advances_past_each_hit`; D-4 `test_d4_newline_in_items_and_query_differential` (added in perf run 2).
