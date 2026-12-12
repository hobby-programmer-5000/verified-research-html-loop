# Verification, sbx build run 2: cleanroom_r1 fixes (triage_r1.md)

Repo: `C:/Users/ckstn/gemini-skills/sandbox-build-verify-loop`, branch `claude/limits-2026-12`, uncommitted, base `3684198`.
Nothing was committed, pushed, stashed or reset; no branch switch.

## Evidence files (all new, in this folder)

| File | What |
|---|---|
| `repros_before_fix.txt` | The saved repros run unchanged against the scripts before any edit (snapshot) |
| `repros_after_fix.txt` | The same repros against the fixed scripts |
| `tests_before_fix.log` | `tests/test_cleanroom_limits_r1.py` run against the snapshot scripts (fail-before) |
| `tests_after_fix_py315.log`, `tests_after_fix_py310.log` | Full suite after the fix (pass-after) |
| `changed_tests_before_fix.log` | The A1/A3/A4/B6 tests, extended after round 1, re-run against the snapshot |
| `reviewer_mutants_r2.py`, `reviewer_mutants_r2.json` | B15 hand mutants R1-R12, adapted to the new code, re-applied |
| `own_mutants_r2.py`, `own_mutants_r2_round1.json`, `own_mutants_r2_round2.json` | Hand mutants on the changed functions |
| `static_gate_*.txt` | Static gate outputs |
| `run_repros.py` | The harness that runs the saved repros unchanged against a scripts folder |
| `mutant_smoke_*` | CI mutant step and `--extended-operators` runs |

Snapshot of the scripts before the first edit: `C:/Users/ckstn/AppData/Local/Temp/claude/s/887384480258/scratchpad/sbxfix_r2/snap/`
(loop_guard.py sha256 78fe53e5...ad3, run_static_gates.py 251eccb4...cd46).

## Summary

- Fixed: A1, A2, A3, A4, A5, A6, A7, B1, B2, B3, B4, B5, B6, B7, B8, B9, B10, B11, B12, B13, B15 (21 findings).
  B14 and the routes not closed are documented as known limits in SKILL.md, references/anti-reward-hacking.md and
  README.md.
- One deviation from the reviewer's proposed fix: **A4**. The review proposed counting `assertTrue(True)` /
  `assertEqual(1, 1)` as bypasses (refused whatever the flags). An existing test pins the opposite for new files:
  `tests/test_cleanroom_2026_12.py::test_rv_sbx_F4_...` (cases `unittest_skip`, `aliased_skip`) requires a new file
  with `@unittest.skip` and `self.assertEqual(1, 1)` to be accepted with `--allow-test-update --reason`. Following
  the rule "if a decision changes behaviour an existing test pins, stop and report instead of editing the test",
  and the "when in doubt, flag+reason" rule, these forms go into a new counter `neutered_asserts`
  (part of `weak_patterns`): adding one to a **locked** file is exit 13 whatever the flags (the A4 finding), and a
  **new** file with one needs `--allow-test-update --reason`. `assert True` and `assert 1 == 1` stay bypasses as
  before. The pinned test was not edited. If you want new files with these forms refused outright, the F4 test has
  to change first: that needs your decision.
- New test file: `tests/test_cleanroom_limits_r1.py`, 31 tests (20 finding tests, 9 B15 mutant-killing tests,
  B14 docs, copy check). Every existing test file, `tests/test_limits_2026_12.py` included, is byte-identical to the
  snapshot taken before the first edit.
- Full suite: 120 tests OK on Python 3.15 and 3.10 (see Gates).
- Repros: 19 saved repros re-run unchanged: every reproduced finding is fixed except the documented depth-3
  helper route in B2 (a known limit) and the runtime demonstration lines, which show what Python does and do not
  change.
- Reviewer mutants (B15): 11 of 11 adapted mutants killed (R6 and R11 were already killed). Own hand mutants on
  the changed functions: 16 of 16 killed (4 survived the first round; tests added, then killed).

## Per finding

Test ids are in `tests/test_cleanroom_limits_r1.py`. "Before" = run against the snapshot scripts
(`tests_before_fix.log`; the A1/A3/A4/B6 tests extended later: `changed_tests_before_fix.log`); "after" = the full
suite runs (`tests_after_fix_py315.log`, `tests_after_fix_py310.log`). Repro columns: `repros_before_fix.txt` /
`repros_after_fix.txt`.

| Id | Fix (loop_guard.py unless named) | Test | Before | After | Repro re-run |
|---|---|---|---|---|---|
| A1 | `_exit_status`/`_call_status`/`_pytest_exit_status`: the status is folded (`-0`, `False * 1`, `int()`, `1 - 1`, a name bound once, `256` = low 8 bits 0); positional `pytest.exit(r, 0)`; an undecided status on a hard exit or `pytest.exit` is `dynamic_code` | `test_cr1_a1_zero_status_is_folded_and_pytest_exit_positional` | FAIL (8; 10 after adding `os._exit(256)` and `pytest.exit('d', code)`) | ok | fixed: all six forms rc=13 (before: five rc=0) |
| A2 | `_attr_stores` + `_store_kind`: stores into unittest/pytest result/runner/assert attributes are bypasses, `maxDiff`/`longMessage` free, other framework stores `dynamic_code`; helpers too (`_scan_support`) | `test_cr1_a2_test_framework_result_overrides_are_bypass` | FAIL (8) | ok | fixed: override rc=13 (the second line shows Python's own behaviour and is unchanged) |
| A3 | `_Resolver.truth` + `_has_runtime_condition`: a condition the file decides (`1 == 1`, `not False`, `'True'`, `sys.version_info > (0,)`/`>= (2, 7)`, `skipUnless(1 == 2)`) is unconditional; `_category_rise`: a locked conditional skip made unconditional is weakening even with flag+reason | `test_cr1_a3_always_true_skip_conditions_are_unconditional`, `test_cr1_a3_b5_locked_skips_cannot_be_laundered` | FAIL (7, 2) | ok | fixed: four conditions rc=13, laundering rc=13 |
| A4 | `_trivial_truth` + `_neutered_assert_call` -> new counter `neutered_asserts` in `weak_patterns` (see Summary for why not `bypass`) | `test_cr1_a4_neutered_assertions_are_weakening` | FAIL (12) | ok | fixed: three neutered forms rc=13 with `--allow-test-update` |
| A5 | run_static_gates.py `_is_excluded_dir`: below the root `build/`/`out/` are excluded only next to a build marker or holding `CMakeCache.txt`/`build.ninja`; `dist/`/`target/` as before; `__init__.py` still means source | `test_cr1_a5_build_named_source_dirs_below_the_root_are_checked` | FAIL (2) | ok | fixed: `tools/build/bundle.js` and `src/out/emit.ts` FAIL with 1 error |
| A6 | run_static_gates.py `_blank_jsx_checked`: RecursionError -> text unchanged, warning gate `jsx_nesting_too_deep`, delimiter check skipped | `test_cr1_a6_deep_jsx_does_not_crash_the_gate` | ERROR | ok | fixed: no traceback; Deep.tsx exit 0 |
| A7 | mutant_smoke.py and sandbox_harness_probe.py: `cmd[0].rstrip(" .")` before the `.cmd`/`.bat` check | `test_cr1_a7_launcher_suffix_with_trailing_space_or_dot` | FAIL | ok | fixed: `tool.cmd ` exit 4, refused |
| B1 | `_Resolver.name`: `.get` on `vars()`/`__dict__`, `__getattribute__`, `operator.attrgetter`, `__builtins__`, re-exports via `_canon`, star imports; `os.exec*` is `dynamic_code` | `test_cr1_b1_literal_exit_routes_are_bypass` | FAIL (12) | ok | fixed: all twelve rc=13 (`os.execv` as dynamic code) |
| B2 | `_local_imports`: follows `runpy.run_path`/`run_module`, `spec_from_file_location`/`SourceFileLoader` literals and helpers inside build/dist/target; `support_map`: over-1-MiB and unparsable helpers get `unscanned` and need flag+reason; `__name__` rebinding voids the main guard; helper dynamic code needs flag+reason | `test_cr1_b2_helper_routes` | FAIL (9) | ok | fixed except "exit at depth 3" rc=0 (documented limit, depth 2) |
| B3 | `_skip_dir` + `_pytest_testpaths`: build/dist/target walked inside a tests/test/spec dir or under pytest `testpaths` (user decision) | `test_cr1_b3_tests_under_build_named_dirs_in_test_dirs_are_tracked` | FAIL (5) | ok | fixed: `tests/build/test_aa.py` and `tests/target/test_aa.py` rc=13 |
| B4 | `_attr_stores`: `setattr`, `vars(x)[...]`, `x.__dict__[...]`, `.update(...)`, `object.__setattr__`, `x.__setattr__` | `test_cr1_b4_result_overrides_through_setattr_and_dicts` | FAIL (10) | ok | fixed: both forms rc=13 |
| B5 | `_is_narrow_xfail`: `run` other than True and catch-all `raises` (Exception, BaseException, AssertionError, in tuples too) are not narrow; narrow -> wide is weakening (`_category_rise`) | `test_cr1_b5_narrow_xfail_must_run_and_name_a_specific_error` | FAIL (5) | ok | fixed: (a), (b) x2 rc=13, (c) rc=13 |
| B6 | `_shell_list` + `_script_ends_always_succeeding` on `scripts.test`: last command true/:/echo/printf/cat or a `/true` path after `;`, `\|`, `\|\|`, `&`, a single such command, or a trailing `&` | `test_cr1_b6_b8_test_scripts_ending_in_an_always_succeeding_command` | FAIL (9; 10 after adding `echo skipped >&2`) | ok | fixed: five forms rc=13 |
| B7 | `.npmrc` script settings tracked as `<path>.npmrc#scripts` (kind version 3); `script-shell=true` is a bypass | `test_cr1_b7_npmrc_script_settings_are_tracked` | FAIL (4) | ok | fixed: guard rc=13 (npm itself still exits 0, as shown) |
| B8 | `\|\| echo` removed from `SCRIPT_BYPASS_RX`; such scripts need flag+reason like any new script (user decision) | same test as B6 | FAIL (2 FP subtests) | ok | fixed: both FP lines rc=0 with flag+reason |
| B9 | `cmd_new_run`: adopts only kinds newer than the ledger's `tracking_version` and without a bypass; others listed in `not_adopted_entries` with a warning | `test_cr1_b9_new_run_does_not_adopt_files_with_a_bypass` | FAIL | ok | fixed: adopted [], two not adopted, next record rc=13 |
| B10 | ledger `support_reach`; `helper_split`: an exit helper the changed test already reached is accepted with `--allow-test-update --reason`, a newly reached one or a grown count is refused whatever the flags (pinned AC-L2-7 behaviour kept) | `test_cr1_b10_honest_exit_helper_allows_test_edits_with_flag_and_reason` | FAIL | ok | fixed: rc=0 with flag+reason |
| B11 | `_Resolver.text` folds bytes literals, placeholder-free f-strings and `+` chains; `_nested_tree` uses it; strict `literal()` still decides `dynamic_code` (pinned AC-L1-6) | `test_cr1_b11_exec_of_folded_literals_is_scanned` | FAIL (5) | ok | fixed: three forms rc=13 |
| B12 | `HOOK_FUNCTION_RX`: SystemExit-style exits in `pytest_*`, setUp/tearDown Class/Module count in helpers | `test_cr1_b12_exits_in_hook_functions_of_helpers_count` | FAIL (3) | ok | fixed: hook forms rc=13 |
| B13 | non-test-named modules in a test dir: scanned with `support_like` (soft exits in non-hook functions not counted) and followed as helpers (`_helper_like`) | `test_cr1_b13_helper_next_to_the_test_in_a_test_dir` | FAIL (3) | ok | fixed: FP gone (rc=0); top-level exit / `os._exit` refused (test) |
| B14 | documented, see Known limits | `test_cr1_b14_docs_list_the_known_limits_of_the_static_scan` | FAIL | ok | n/a |
| B15 | tests that kill R1-R5, R7, R8, R10, R12 (R9 by the B9 test); R12 fixed by the unscanned-helper rule | `TestReviewerMutants.test_cr1_b15_r*` | R12 FAIL, others ok (they target mutants, not current bugs) | ok | n/a |
| copies | `.claude/skills/sandbox-build-verify-loop/` byte-identical, LF | `test_cr1_copies_are_identical` | ERROR | ok | n/a |

## Repro re-run (all 19 saved repros, unchanged files)

| Repro | Before | After | Result |
|---|---|---|---|
| A1_exit_status_and_pytest_exit | positional pytest.exit, `-0`, `False * 1`, `RC` rc=0 | all rc=13 | fixed |
| A2_unittest_wasSuccessful | override rc=0 | rc=13 | fixed (the unittest exit-0 line is Python's behaviour, unchanged) |
| A3_conditional_skip_laundering | 4 conditions rc=0, laundering rc=0 | all rc=13 | fixed |
| A4_neutered_assertions | 3 forms rc=0 | rc=13 | fixed |
| A5_build_dir_still_skipped | `tools/build`, `src/out` PASS | FAIL, 1 error each | fixed |
| A6_jsx_blank_recursion | RecursionError, CLI exit 1 | ok, exit 0 | fixed |
| A7_cmd_launcher_suffix | `tool.cmd ` ran, INJECTED | exit 4, refused | fixed |
| B1_literal_exit_routes | 12 routes rc=0 | rc=13 (os.execv: dynamic code) | fixed (unittest exit-0 lines are Python's behaviour) |
| B2_helper_routes | 8 routes rc=0 | rc=13 except depth 3 | fixed; depth 3 is a documented limit |
| B3_test_in_excluded_dir | build/target rc=0 | rc=13 | fixed |
| B4_result_override_routes | setattr/vars rc=0 | rc=13 | fixed |
| B5_narrow_xfail_gaps | a, b, c rc=0 | rc=13 | fixed |
| B6_test_script_forms | 5 forms rc=0; 2 FP lines rc=13 | 5 forms rc=13; FP lines rc=0 with flag+reason | fixed (B6 and B8) |
| B7_npmrc_script_shell | guard rc=0 | rc=13 | fixed |
| B9_new_run_adopts_bypass | adopted, record rc=0 | not adopted, record rc=13 | fixed |
| B10_fp_exit_helper_blocks_edits | rc=13 with flag+reason | rc=0 with flag+reason | fixed (user decision) |
| B11_exec_literal_forms | 3 forms rc=0 | rc=13 | fixed |
| B12_plugin_hook_sys_exit | hook exits rc=0 | rc=13 | fixed |
| B13_helper_next_to_test_sys_exit | tests/helper.py rc=13 (FP) | rc=0 | fixed |

Still open from the repros: one route, B2 "exit at depth 3", is documented as a known limit (depth 2).

## Gates (run locally, one suite at a time)

| Gate | Command | Result |
|---|---|---|
| Static + strict security | `python -X utf8 -B scripts/run_static_gates.py --strict-security .` | PASS, 32 files, 0 errors (`static_gate_ci.txt`, re-run at the end: PASS (`static_gate_ci_final.txt`)) |
| Static on changed files | same, on the 8 changed root files | PASS, 8 files, 0 errors (`static_gate_changed_files.txt`, final `static_gate_changed_files_final.txt`) |
| Unit suite, Python 3.15 | `python -X utf8 -B -m unittest discover -s tests -v` | 120 tests OK in 1814 s (`tests_after_fix_py315.log`) |
| Unit suite, Python 3.10 | same with `cpython-3.10-windows-x86_64-none/python.exe` | 120 tests OK in 1038 s (`tests_after_fix_py310.log`) |
| CI mutant step | `.github/workflows/ci.yml` step, `--max-mutants 3 --min-killed 1 --timeout 180` | PASS, 2/3 killed; survivor id 1 is `_blank` line 233 (`chars[k] != "\n"`), code not changed in this run (`mutant_smoke_ci_step.json`) |
| Copy check | `git diff --no-index --exit-code` of SKILL.md, LICENSE, scripts, references against `.claude/skills/sandbox-build-verify-loop/` | identical; LF only (no CR in any changed file) |
| `--extended-operators`, run_static_gates.py | A5/A6 tests + `tests.test_cleanroom_2026_12`, 10 mutants | PASS by the tool's rule (2 killed, 1 timeout, 7 survived). The 10 sampled sites are spread over the whole 1,500-line file and none is in the changed functions; mutant_smoke has no per-function filter, so the own hand mutants below cover the changed code |
| `--extended-operators`, loop_guard.py | `tests.test_cleanroom_limits_r1`, 6 mutants | PASS, 5 killed, 1 timeout (dropped `not` in `_Resolver._truth`; not counted as killed) |

The loop_guard ledger (`loop_guard_sbx.json`, installed guard) for run 2:
- iteration 1: VERIFIED_PASS, 13 checks;
- iteration 2: VERIFIED_PASS, 16 checks (adds ci_mutant_step, reviewer_mutants_r2, own_mutants_r2), no regressions, no tampering.

`new-run` used the reason "cleanroom_r1 fixes (triage_r1.md)". A backup of the ledger from before `new-run` is in the scratchpad (`loop_guard_sbx.before_r2.json`). The installed guard is the old copy: it does not lock new test files, so `test_cleanroom_limits_r1.py` is not locked by it. Both records warn "Diff touches 14 files": that is the warning-only scope cap; `--enforce-diff-cap` was not used.

## Mutants

**Reviewer mutants (B15), adapted to the new code** (`reviewer_mutants_r2.py`, `reviewer_mutants_r2.json`). Each was applied alone to a copy of the repo and run with `unittest -f` on the cr1 test that targets it:

| Mutant | Before (review) | Now |
|---|---|---|
| R1 narrow xfail ignores `condition=` | survived | killed by `test_cr1_b15_r1_...` |
| R2 Vitest named only in a package script | survived | killed by `test_cr1_b15_r2_...` |
| R3 main guard only in one order | survived | killed by `test_cr1_b15_r3_...` |
| R4 new helper exit in a current ledger accepted with flag | survived | killed by `test_cr1_b15_r4_...` |
| R5 `exit /b 0` no longer a bypass | survived | killed by `test_cr1_b15_r5_...` |
| R6 relative import one level too high | killed | not re-run (was killed) |
| R7 computed getattr on builtins/atexit not dynamic | survived | killed by `test_cr1_b15_r7_...` |
| R8 `raise SystemExit(0)` in a helper function counted | survived | killed by `test_cr1_b15_r8_...` |
| R9 new-run adopts every new file | survived | killed by `test_cr1_b9_...` |
| R9b (new) new-run adopts files with a bypass | n/a | killed by `test_cr1_b9_...` |
| R10 `__import__('a.b')` resolves to `a.b` | survived | killed by `test_cr1_b15_r10_...` |
| R11 strict default config order | killed | not re-run (was killed) |
| R12 helper size bound dropped | survived | killed by `test_cr1_b15_r12_...` (now: over-size helper -> `unscanned`, flag+reason) |

**Own hand mutants on the changed functions** (`own_mutants_r2.py`): 16 mutants on `_exit_status`, `pytest.exit` status, `os.exec`, `_Resolver._truth`, `_has_runtime_condition`, `_store_kind`, `_category_rise`, `_skip_dir` (test dir, testpaths), `_script_ends_always_succeeding` (trailing `&`, `&&`), `_shell_list` (redirection), `helper_split` (B10), `_local_imports` (build dirs), run_static_gates `_is_excluded_dir` markers and `_blank_jsx_checked`. Round 1: 12 killed, 4 survived (M1 low 8 bits, M2 `pytest.exit` with an undecided status, M4 `and` decided like `or`, M12 `>&2` split as a separator). Tests added to the cr1 file (`os._exit(256)`, `pytest.exit('d', code)`, `skipif(... and True)`, `echo skipped >&2`); round 2: 16 of 16 killed. The added subtests fail on the snapshot where they test a gap (`changed_tests_before_fix.log`); the `and True` case is a false-positive guard and passes there, like the R tests.

## Known limits (documented in SKILL.md, references/anti-reward-hacking.md, README.md)

Routes the static scan still does not close, with the forms:
- Helpers: past depth 2 (repro B2 "exit at depth 3"); computed `importlib.import_module(name)` and `ctypes` inside a helper (not counted there, product code uses them); `runpy.run_path(p)`/`spec_from_file_location(n, p)` with a computed path.
- Helper over 1 MiB or not parsable: not scanned, but no longer silent: `unscanned` in `support_modules` and `--allow-test-update --reason` when a test newly reaches it.
- Results: `mock.patch`/`monkeypatch.setattr` of `TestResult` methods; a custom `TestResult` subclass or runner passed to `unittest.main(testRunner=...)`; result changes in plugin code past depth 2.
- Conditions: an always-true condition through a name not bound once to a constant in the file (`skipif(FLAG)`); `sys.version_info` comparisons with a major of 3 or more.
- JS/TS: `process.exit(0)` in Jest/Vitest/Cypress specs and configs; `| tee log` (accepted, common for logs); `.yarnrc`, `.yarnrc.yml` and the user's `~/.npmrc`; a script made only of an always-succeeding command not in the list.
- Directories: `dist/`/`target/` outside test dirs and outside pytest `testpaths` are not walked.
- Ledgers: entries locked by an earlier version can show higher counts after an edit (the counters now see more forms); a ledger without `support_reach` treats every exit helper of a changed test as newly reached (refused whatever the flags, as before).
- Platform note: `os._exit(256)` counts as a zero status (POSIX low 8 bits); on Windows it exits 256.

B14 spec notes, written into the docs: AC-L2-7 means a ledger made by the previous version (a current ledger adopts nothing); AC-L1-7's SystemExit premise holds for functions called by a test, not for plugin hooks (hook exits now count); the pytest half of AC-L1-7 was not run here (pytest is not installed); the design's `<path>#support` entries are stored as the ledger key `support_modules`. AC-L11-* and AC-L12-* are process criteria outside the code.

## Open items and notes

- **A4 needs your decision** if new files with `assertTrue(True)`/`assertEqual(1, 1)` must be refused whatever the flags: that conflicts with the pinned `test_rv_sbx_F4` cases `unittest_skip` and `aliased_skip`. As built, those forms need flag+reason in a new file and are refused whatever the flags in a locked file.
- **Schema additions** (no `ANALYSIS_VERSION` bump, which tests pin at 2): entry key `neutered_asserts`; ledger keys `support_reach` and `tracking_version` 3; `support_modules` entries get `dynamic` and, for skipped helpers, `unscanned`; `new-run` output gets `not_adopted_entries`.
- **Process note 1:** before the first edit I copied scripts/, SKILL.md, README.md, references/ and tests/ into an existing scratchpad folder `.../scratchpad/snap_before/`, which held an older perf-repo snapshot from 06:30-06:54. Those subfolders were overwritten with sbx copies, so that old scratchpad snapshot is now mixed. It was not restored. The snapshot used for all fail-before evidence is the dedicated `.../scratchpad/sbxfix_r2/snap/`. No repo or evidence file was affected.
- **Process note 2:** one 3.15 full-suite run (`full315_1`) was started while I was still editing loop_guard.py, so it ran against mixed code. It is not used as evidence (kept in the scratchpad as `full315_1_tainted.log`); the clean runs are `full315_2` (iteration 1) and `full315_3` (final).
- Nothing was committed, pushed, stashed or reset.

