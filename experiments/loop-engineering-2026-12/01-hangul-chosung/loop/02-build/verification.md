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

## Build run 3 (after back-edge perf → research; research run 3: P-1 = user decision D-1, C-3 URL pinning), local Windows

Terminal status: **VERIFIED_PASS**, 1 iteration of max 5. Source `src/chosung.py` unchanged; the research changes (P-1, pinned URLs) change no acceptance criterion.

| Iteration | Command | Result |
| :-- | :-- | :-- |
| 1 | `PY=<CPython 3.13> bash tools/run_exp1_build_run3_local.sh` (regress.py, same arguments as run 2 iteration 2, `--allow-test-update`) | OVERALL PASS; mutant smoke 18/18 killed, 0 timeouts, 0 equivalent (#14 KILLED); 15/15 tests on 3.13 and on 3.10/3.12/3.14/3.13t (`gates_run3_local.log`) |

Defect fixed (B-3, Windows): the run-2 watchdog used `SIGALRM`, which Windows lacks, so there it was skipped and mutant #14 hung the suite again (local regress: TIMEOUT, `../03-perf/regression_local.log`). Fix (tests only, `--allow-test-update`, reason recorded in the loop-guard ledger):

- `TestSpec.setUp`/`tearDown`: a `threading.Timer` calls `_thread.interrupt_main(SIGINT)` after 20 s; the test's own SIGINT handler raises `TimeoutError` when the timer fired (a real Ctrl-C still raises `KeyboardInterrupt`). Backstop: `faulthandler.dump_traceback_later(40 s, exit=True)` if the main thread is stuck where the interrupt cannot land. Same mechanism on every OS; no assertion changed.
- Check with #14 applied by hand on Windows (CPython 3.13.15): 2 failures + 2 watchdog `TimeoutError`s, suite ends in 44 s instead of hanging.

## Build run 4 (new pipeline run after the B-6 clean-room review; research run 4: D-1(a) as written, D-4 metacharacters/U+1113, D-5 query NFC), local Windows

The run-2 ledger (back-edges 2/2) is kept in `.loop-engineering.run2/`; run 4 is a new ledger. B-6 (`../B6_CLEANROOM_REVIEW.md`) reproduced one D-1(a) violation and three test gaps:

- **D-1(a) defect**: `ChosungIndex(["ᄀ"]).search("ᄀ")` returned `[]`. `search()` mapped U+1100..U+1112 in the query to the compatibility letter before matching, so the char as written was never compared. Now the query keeps its NFC chars. `_char_pattern` builds `[ᄀㄱ가-깋]` for a conjoining choseong: itself (D-1(a)), the compat letter and its syllables (AC-4). `_char_matches` (naive path) applies the same rule. AC-4 is about the query only, so query `ㄱ` still does not match a standalone `ᄀ` item.
- **Gaps**: dropping `re.escape`, widening the AC-4 bound to `<= L_COUNT` (U+1113), and dropping query NFC all survived the old suite. Each is now killed (hand-applied mutants: `test_d4_regex_metacharacters_are_literal` / the new differential, `test_ac4_range_upper_bound_u1113_is_literal`, `test_d5_query_is_nfc_normalized`). Two more hand mutants of the new code are killed as well: dropping the conjoining char from its class, and dropping `letter == t` on the naive path.
- **Oracle fix** (`--allow-test-update`): `oracle_char_match` said query `ᄀ` does not match item `ㄱ`, against AC-4. src always matched; no existing test had that pair. `oracle_search` now NFC-normalizes the query (D-5). No existing expectation changed.

**Edge probe.** `loop/03-perf/edge_probe_run4.py` compares the regex blob path with the naive path. It follows the run-4 internal contract: `_search_naive` gets the NFC chars unmapped. It adds U+1112, U+1113, ㅎ and regex metacharacters: 3,000 trials, 0 mismatches. `edge_probe.py` passes pre-mapped chars and stays as run-3 evidence. The A/B checksum is unchanged: `7470b80b…` for both src and baseline.

| Iteration | Command | Result |
| :-- | :-- | :-- |
| 1 | `PY=<CPython 3.13> bash tools/run_exp1_build_run4_local.sh` | OVERALL PASS; 20/20 tests on 3.13, 3.10, 3.12, 3.14, 3.13t; mutants 20 tested, 20 killed, 0 equivalent, 0 timeouts (`gates_run4_local.log`) |

Terminal status: **VERIFIED_PASS**, 1 iteration of max 5. AC → test map additions: AC-4 `test_ac4_range_upper_bound_u1113_is_literal`; D-1 `test_d1a_standalone_conjoining_choseong_item_matches_itself`; D-4 `test_d4_regex_metacharacters_are_literal`; D-5 `test_d5_query_is_nfc_normalized`; all of them plus `test_differential_conjoining_metachar_newline_alphabet_vs_oracle`.

### Build run 4, iteration 2 (after the perf → research back-edge for the run-4 clean-room review)

The run-4 clean-room review (`../B6_CLEANROOM_REVIEW_RUN4.md`) found no violation in this module. It found one surviving mutant: deleting the empty-query shortcut makes `ChosungIndex([]).search("")` return `[-1]`. It also noted that the D-4 metacharacter list lacked `-`. Spec D-3 now states that an empty index returns `[]`, and D-4 lists `-`. Added tests: `test_d3_empty_index_returns_empty_list` (kills that mutant by hand) and `test_d4_hyphen_is_literal`. src is unchanged.

| Iteration | Command | Result |
| :-- | :-- | :-- |
| 2 | `PY=<CPython 3.13> bash tools/run_exp1_build_run4_iter2_local.sh` | OVERALL PASS; 22/22 tests on 3.13, 3.10, 3.12, 3.14, 3.13t; mutants 20 tested, 20 killed, 0 equivalent (`gates_run4_iter2_local.log`) |

Terminal status: **VERIFIED_PASS**, iteration 2 of max 5.

### Build run 4, iteration 3 (after the last perf → research back-edge, clean-room run 4 iteration 2)

The second run-4 review (`../B6_CLEANROOM_REVIEW_RUN4_ITER2.md`) found that the regex class bounds were unpinned. With the block start −1 or the block end ±1, the suite still passed; the edge probe caught only the end −1 case. Spec D-1(b) now names the exact block, and `test_d1b_block_bounds_for_every_choseong` checks the first and last syllable of all 19 blocks and the neighbouring syllables outside them. It kills all three mutants by hand. src is unchanged.

| Iteration | Command | Result |
| :-- | :-- | :-- |
| 3 | `PY=<CPython 3.13> bash tools/run_exp1_build_run4_iter3_local.sh` | OVERALL PASS; 23/23 tests on 3.13, 3.10, 3.12, 3.14, 3.13t; mutants 20/20 (`gates_run4_iter3_local.log`) |

Terminal status: **VERIFIED_PASS**, iteration 3 of max 5.

## Build run 5 (2026-12-11): extended-operator mutants after run 4

Run 5 changes no spec, src or test. It re-gates run 4's final code with the new loop-engineering `scripts/regate.py`, which mutates every site with the extended operators (integer constants ±1, dropped `not`) and fails on undeclared survivors. On run 4's final state, four mutants did not die (`LOCAL_RESUME.md`, skill change notes). The ids below are mutant_smoke's ids under `--extended-operators` for this `src/chosung.py`.

| Id | Mutant | Verdict |
| :-- | :-- | :-- |
| #31 | line 83 `starts, offset = [], 0` → `offset = -1` | **Equivalent** (proof E-31) |
| #38 | line 106 `pos = 0` → `pos = -1` | **Equivalent** (proof E-38) |
| #41 | line 111 `bisect_right(...) - 1` → `- 2` | Killed. The loop finds the same match forever, and the test watchdog fails the test after 20 s. Run 4 hit the per-mutant timeout only because all 22 tests each waited 20 s. `regate.py` now stops at the first failing test (`-f`) |
| #49 | line 115 `starts[i + 1]` → `starts[i + 0]` | Killed, same as #41 |

**E-31.** `_search_blob` is used only when the query has no `_SEP` (`"\n"`). Every element of the pattern matches exactly one character, and no element can match `"\n"`:
- a plain character is `re.escape`d and is not `"\n"`;
- a choseong class holds the query character, the compatibility letter and one syllable range, and none of these is `"\n"`.

So a match starts at a character of some text `k`, at a position `p` with `start_k ≤ p ≤ start_{k+1} − 2`; the position `start_{k+1} − 1` holds the separator. The mutant stores `start_j − 1` for every `j`. Then `start_k − 1 ≤ p < start_{k+1} − 1`, so `bisect_right(starts, p) − 1` is still `k`. The next search starts at `start_{k+1} − 1`, the separator, where no match can start, so it finds the same next match as a search from `start_{k+1}`. Empty texts do not change the argument.

**E-38.** `Pattern.search(string, pos)` treats a negative `pos` as 0 (CPython `_sre`; checked: `re.compile('b').search('ab', -5).start() == 1`). The first search is therefore the same.

**Checks.** A differential run of 20,000 random item lists and queries compared the original and each mutant; the alphabet held syllables, conjoining and compatibility letters, regex metacharacters and empty strings. Mismatches: #31 0, #38 0. With `-f`, #41 and #49 fail the suite in 20.7 s each (`TimeoutError` from the watchdog).

| Iteration | Command | Result |
| :-- | :-- | :-- |
| 1 | `python run_detached.py start --dir loop/02-build --name gates_run5_local -- python regate.py --root . --source src/chosung.py --edge-probe loop/03-perf/edge_probe_run4.py --equivalent 31=E-31 --equivalent 38=E-38` | OVERALL PASS; 23/23 tests on 3.13, 3.10, 3.12, 3.14, 3.13t; edge probe 0 mismatches; mutants (extended) 45 of 45 pool sites tested, 43 killed, 2 declared equivalent, 0 timeouts (`gates_run5_local.log`) |

Terminal status: **VERIFIED_PASS**, iteration 1 of max 5 (loop_guard run 2 of this ledger; `new-run` was first used here, so earlier pipeline runs count as its run 1).
