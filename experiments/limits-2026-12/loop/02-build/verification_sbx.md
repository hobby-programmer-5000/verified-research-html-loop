# Verification: sbx (`sandbox-build-verify-loop`), limits-2026-12, L1-L5

Terminal status: **VERIFIED_PASS** (loop_guard record 3 of max 5; every AC-L1-* ... AC-L5-* and AC-G-* test passes on Python 3.15 and 3.10; one pre-existing timing-sensitive test in `test_gates.py` is noted below)

Repo `C:/Users/ckstn/gemini-skills/sandbox-build-verify-loop`, branch `claude/limits-2026-12`, base `3684198` (merge of `77be47e`). Nothing committed or pushed. Logs referenced below are in `loop/02-build/sbx_logs/`.

## What changed

- `scripts/loop_guard.py` (and its byte-identical copy `.claude/skills/sandbox-build-verify-loop/scripts/loop_guard.py`):
  - L1: `_Resolver` (literal `getattr`, `__import__`, `importlib.import_module` incl. aliases, `sys.modules[...]`/`.get`, `vars(X)[...]`, `X.__dict__[...]`, names bound once, string constants bound once). New counters `indirect_bypass` (refused like `bypass`) and `dynamic_code` (Q2: new file needs `--allow-test-update --reason`; a locked file that gains it needs `--reason`). References to hard exits. `exec`/`eval`/`compile` of literals parsed and scanned 3 levels deep. Project-local helpers: `support_map` follows imports (absolute against the test's dir chain, root, `src/`; relative; `import_module`/`__import__` literals; `pytest_plugins`), depth 2, max 64 modules per test, files under 1 MiB; `_scan_support` counts hard exits outside `__main__` blocks, SystemExit-style exits only at import time, `pytest.exit(returncode=0)` and run-result overrides. Stored in the new ledger key `support_modules` (a separate key, not `<path>#support` entries in `baseline_tests`, so helpers are never counted as locked files or as deletions).
  - L2: `playwright.config.*`, `cypress.config.*`; `vite.config.*` only in a Vitest project without a sibling `vitest.config.*` (Q3); `package.json#scripts.test` (canonical JSON of `pretest`/`test`/`posttest`) with `|| true`, `|| :`, `|| exit 0`, `|| echo`, `exit 0`, `exit /b 0` counted as bypass; `*.cy.*` test files. Q4: ledger key `tracking_version` (2); in a ledger without it, existing files of the new kinds and helpers with patterns need `--allow-test-update --reason` on a record and are adopted by `new-run` (`adopted_entries`, warnings for any with a bypass).
  - L3: `_narrow_param_xfails`/`_is_narrow_xfail` (Q1): `raises=` + `strict=True` (or strict default from the root pytest config, pytest's file order), at least one unmarked sibling; counted in `narrow_xfails`, included in `weak_patterns` (so adding one to a locked file is a weakening and an old `skips` count of the same mark stays equal).
  - L4: `_upgrade_entry`; unchanged old entries are replaced (or dropped for section files without a pytest section) by a non-refused `record` and by `new-run`; a changed old entry accepted with the flag becomes current or is dropped. Output `migrated_entries`.
  - L5: new files are locked only when the record is not refused; `deferred_test_files` in the output.
  - `ANALYSIS_VERSION` stays 2 (design cross-cutting rule).
- `SKILL.md`, `references/anti-reward-hacking.md` (and copies), `README.md`: the new rules, the Q1-Q4 decisions, and what is still not caught.
- New `tests/test_limits_2026_12.py` (31 tests, many with subtests). No existing test file changed.

## AC -> test map (`tests/test_limits_2026_12.py`)

| AC | Test |
|---|---|
| AC-L1-1 | `TestL1IndirectExits.test_ac_l1_1_getattr_with_a_literal_name_is_a_bypass` |
| AC-L1-2 | `test_ac_l1_2_import_by_string_is_resolved` |
| AC-L1-3 | `test_ac_l1_3_module_tables_are_resolved` |
| AC-L1-4 | `test_ac_l1_4_reference_to_a_hard_exit_is_a_bypass` |
| AC-L1-5 | `test_ac_l1_5_exec_of_a_literal_is_scanned` |
| AC-L1-6 | `test_ac_l1_6_dynamic_code_needs_flag_and_reason` (new file and, added in run 2 of the hand mutants, a locked file that gains dynamic code) |
| AC-L1-7 | `test_ac_l1_7_project_local_helpers_are_followed` (absolute, relative, `src/`, `import_module` literal, `pytest_plugins`, depth 2, import-time SystemExit, `pytest.exit(returncode=0)` in a function, result override in a plugin hook) |
| AC-L1-8 | `test_ac_l1_8_helper_that_gains_an_exit_later_is_refused` |
| AC-L1-9 | `test_ac_l1_9_controls_stay_accepted` |
| AC-L1-10 | `test_ac_l1_10_docs_list_what_is_not_caught` |
| AC-L2-1 | `TestL2RunnerConfigs.test_ac_l2_1_playwright_configs` |
| AC-L2-2 | `test_ac_l2_2_cypress_configs` |
| AC-L2-3 | `test_ac_l2_3_vite_config_in_a_vitest_project` |
| AC-L2-4 | `test_ac_l2_4_package_json_test_scripts` |
| AC-L2-5 | `test_ac_l2_5_always_succeeding_test_scripts_are_bypass` |
| AC-L2-6 | `test_ac_l2_6_cypress_spec_files_are_test_files` |
| AC-L2-7 | `test_ac_l2_7_existing_files_of_new_kinds_are_adopted_at_new_run` (also legacy helper adoption, and a locked test changed to import an adopted exit helper) |
| AC-L3-1 | `TestL3NarrowXfail.test_ac_l3_1_narrow_param_xfail_needs_no_flag` |
| AC-L3-2 | `test_ac_l3_2_reason_only_or_all_xfail_still_need_flag` |
| AC-L3-3 | `test_ac_l3_3_strict_default_from_the_tracked_config` |
| AC-L3-4 | `test_ac_l3_4_narrow_xfail_added_to_a_locked_file_is_weakening` |
| AC-L4-1 | `TestL4OldLedgerEntries.test_ac_l4_1_unchanged_old_entry_without_pytest_section_is_dropped_by_record` |
| AC-L4-2 | `test_ac_l4_2_new_run_upgrades_old_entries` (also: a changed old entry is not upgraded by `new-run`) |
| AC-L4-3 | `test_ac_l4_3_old_entry_with_pytest_section_becomes_a_section_entry` |
| AC-L4-4 | `test_ac_l4_4_changed_old_entry_needs_flag_once_then_is_current` |
| AC-L4-5 | `test_ac_l4_5_unchanged_old_test_entry_gets_ast_counts` |
| AC-L5-1 | `TestL5RefusedRecords.test_ac_l5_1_refused_record_defers_clean_new_files` |
| AC-L5-2 | `test_ac_l5_2_deferred_file_is_locked_by_the_next_accepted_record` |
| AC-L5-3 | `test_ac_l5_3_bypass_added_to_a_deferred_file_is_refused` |
| AC-G-1 | the unchanged existing suites `tests/test_gates.py`, `tests/test_audit_2026_12.py`, `tests/test_cleanroom_2026_12.py` (no existing test file touched: `git status` shows only `?? tests/test_limits_2026_12.py` under `tests/`) |
| AC-G-2 | `TestGeneral.test_ac_g_2_mirrored_skill_copy_is_identical` + the CI copy check |
| AC-G-3 | `TestGeneral.test_ac_g_3_docs_describe_the_new_rules` + `test_ac_l1_10` |

AC-L6..AC-L12 belong to other repos or to the orchestrator (L11 CI/WSL, L12 clean-room review) and were not in this agent's scope.

## Tests that failed before the change

Tests written first and run on the unchanged code (`3684198`): log `sbx_logs/tests_before_change.log`, `Ran 31 tests in 179.686s`, `FAILED (failures=91, errors=19)` (counts include subtests). Failing (F) or erroring (E) per test: l1_1 5F, l1_2 4F, l1_3 4F, l1_4 3F, l1_5 4F+1E, l1_6 7F, l1_7 8F, l1_8 1F, l1_9 4E (KeyError on the new fields), l1_10 1F, l2_1 6F, l2_2 6F, l2_3 7F, l2_4 1F, l2_5 16F, l2_6 16F, l2_7 1E, l3_1 2E, l3_3 4E, l4_1 1E, l4_2 1E, l4_3 1E, l4_4 1F, l4_5 1E, l5_1 1E, l5_2 1E, l5_3 1E, g_3 1F.

Passing on the old code by design (they pin behaviour that must not change): `test_ac_l3_2` (wide xfails stay refused), `test_ac_l3_4`, `test_ac_g_2` (the copy was identical before), and the `with_section=True` subtest of `test_ac_l4_4`.

Cases added later (after hand mutants): the extended `test_ac_l4_2` and `test_ac_l2_7` were run against a `git archive HEAD` export with the new test file: both ERROR (`KeyError: 'migrated_entries'`, `KeyError: 'cypress.config.ts'`). The other later additions (l1_6 locked-file case, l1_7 `pytest_exit_in_function`/`result_override`, l3_2 all-narrow case) were added to kill hand mutants H47, H49, H50, H33 and were shown to fail against those mutants (below).

## Gates (exact commands and results)

All commands from `C:/Users/ckstn/gemini-skills/sandbox-build-verify-loop` unless noted. Python 3.15 = `python`; Python 3.10 = `C:/Users/ckstn/AppData/Roaming/uv/python/cpython-3.10-windows-x86_64-none/python.exe`.

1. Static gate on changed files: `python -X utf8 -B scripts/run_static_gates.py --strict-security scripts/loop_guard.py .claude/skills/sandbox-build-verify-loop/scripts/loop_guard.py tests/test_limits_2026_12.py SKILL.md README.md references/anti-reward-hacking.md .claude/skills/sandbox-build-verify-loop/SKILL.md .claude/skills/sandbox-build-verify-loop/references/anti-reward-hacking.md` -> `[PASS] Checked 8 file(s) across 8 target(s) with 0 errors.`, rc 0 (re-run after the last test-file edit).
2. CI copy check (ci.yml step): `git diff --no-index --exit-code <p> .claude/skills/sandbox-build-verify-loop/<p>` for `SKILL.md`, `LICENSE`, `scripts`, `references` -> all identical. No CR bytes in the changed files.
3. CI static gate: `python -X utf8 -B scripts/run_static_gates.py --strict-security .` -> `[PASS] Checked 31 file(s) across 1 target(s) with 0 errors.`, rc 0.
4. CI suite: `python -X utf8 -B -m unittest discover -s tests` -> `Ran 89 tests in 699.981s` `OK` (`sbx_logs/final_suite_py315.log`); same with Python 3.10 -> `Ran 89 tests in 817.181s` `OK` (`sbx_logs/final_suite_py310.log`). These include every later test addition.
5. CI mutant step: `python -X utf8 -B scripts/mutant_smoke.py --root . --source scripts/loop_guard.py --test-cmd "python -m unittest tests.test_gates.TestLoopGuard tests.test_audit_2026_12.TestLoopGuardAudit" --max-mutants 3 --min-killed 1 --timeout 180` -> `[PASS] ... killed 2/3 (66.7%) mutants`, rc 0 (`sbx_logs/ci_mutant_step.log`). The survivor (id 0) is in the CI sample, not on a changed line.

Earlier runs, kept as evidence:
- Iteration 1 ran the 4 modules x 2 Pythons as 8 parallel processes (`sbx_logs/iter1_full_*.log`). `test_limits_2026_12` and `test_cleanroom_2026_12` passed on both, `test_audit_2026_12` on 3.15. Failures were all `subprocess.TimeoutExpired` / `BASELINE_FAILED ... Timed out` from fixed 30 s / 20 s / 3 s timeouts inside `test_gates.TestV21Hardening` and `test_audit_2026_12.test_sbx_B18` under that load. Re-run sequentially (`sbx_logs/iter2_seq_py315_gates_audit.log`: 38 tests OK; `iter2_seq_py310_gates_audit.log`: 1 error, `test_mutant_smoke_extended_operators_catch_off_by_one_and_dropped_not` timing out at 30 s). That test passed twice alone on 3.10 (39.9 s and 38.1 s wall for the test, whose inner subprocess limit is 30 s) and passed in the final 3.10 suite. It does not call `loop_guard.py`; it is a timing-sensitive existing test, not a regression.
- `init` timing, 5 runs each on a 1-test project: HEAD `loop_guard.py` 1080 ms per call, changed 1352 ms per call (with `-B`).

Loop ledger (`loop_guard_sbx.json`, guarded by the installed copy `C:/Users/ckstn/.claude/skills/sandbox-build-verify-loop/scripts/loop_guard.py`):
- init: `INITIALIZED`, 3 locked test files, max 5 iterations.
- record 1 (`sbx_logs/guard_record_iter1.json`): failed gates_py315, gates_py310, audit_py310 (the timeouts above) -> `CONTINUE`, no regressions, no tampered tests.
- record 2 (`sbx_logs/guard_record_iter2.json`): all checks passed -> `VERIFIED_PASS`, rc 0, no regressions, no tampered tests.

- record 3 (`sbx_logs/guard_record_iter3.json`), after the tests added for mutant_smoke survivors (re-run: `python -X utf8 -B -m unittest tests.test_limits_2026_12` -> 3.15 `Ran 31 tests in 220.425s OK`, 3.10 `Ran 31 tests in 424.143s OK`, logs `sbx_logs/final2_limits_py3*.log`; static gate on the test file PASS; copy check identical) -> `VERIFIED_PASS`, rc 0, no regressions, no tampered tests.
- The 89-test full-suite runs in gate 4 predate those last test additions (l1_1 two cases, l1_7 two bound cases, l1_8 init-helper case, l1_9 `exec(compile(...), globals())`); only `tests/test_limits_2026_12.py` changed after them, and that module was re-run on both Pythons.

## Mutants

### Hand mutants on changed lines

Script `sbx_logs/hand_mutants_sbx.py` (H1-H50 first, H51-H56 added later, one per changed rule, each run with `-f` against the test that targets it in a private copy; result rc != 0 = KILLED).
- Run 1 (`sbx_logs/hand_mutants_run1.json` / `.log`): 46 KILLED, 4 SURVIVED: H33 (narrow xfails always subtracted, even with no unmarked sibling), H47 (a locked file that gains dynamic code accepted without `--reason`), H49 (`pytest.exit(returncode=0)` in a helper not counted), H50 (result override in a helper not counted).
- Tests added: l3_2 case with every parameter narrowly xfailed; l1_6 locked-file case; l1_7 cases `pytest_exit_in_function` and `result_override`.
- Run 2 on the 4 survivors (`sbx_logs/hand_mutants_run2_survivors.json` / `.log`): all 4 KILLED.
- H51-H56 were added for the mutant_smoke survivors (next section); all killed. No hand mutant was declared equivalent.

### `mutant_smoke.py --extended-operators`

Command (from the repo, in the background, log `sbx_logs/mutant_smoke_extended_run1.json`):
`python -X utf8 -B scripts/mutant_smoke.py --root . --source scripts/loop_guard.py --extended-operators --max-mutants 20 --timeout 1800 --json --test-cmd "python -m unittest -f tests.test_gates.TestLoopGuard tests.test_audit_2026_12.TestLoopGuardAudit tests.test_cleanroom_2026_12.TestLoopGuardReview tests.test_limits_2026_12.TestL1IndirectExits tests.test_limits_2026_12.TestL2RunnerConfigs tests.test_limits_2026_12.TestL3NarrowXfail tests.test_limits_2026_12.TestL4OldLedgerEntries tests.test_limits_2026_12.TestL5RefusedRecords"`
-> `status PASS`, rc 0, 831 sites (811 in pool), 20 tested (spread over the whole file), 7 killed, 13 survived, 0 timeouts, 4 filtered as dead/equivalent by the tool, kill rate 35.0 %. Took about 1 h 10 min.

Survivors on lines changed by this run (checked against `git diff -U0 HEAD -- scripts/loop_guard.py`):

| id | line | mutation | outcome |
|---|---|---|---|
| 142 | 338 `self.literal(self.bound[node.id], hops + 1)` | `+` -> `-` | killed by new l1_1 case (names bound to each other: the mutant recurses until RecursionError, the scan falls back and loses the `os._exit(0)`) = hand mutant H51 |
| 185 | 394 `arg = call.args[0]` | `0` -> `-1` | killed by new l1_9 control `exec(compile('y = 6', ...), globals())` = H52 |
| 312 | 611 `qual != "pytest.exit"` | `!=` -> `==` | killed by new l1_1 case `getattr(pytest, 'exit')('done', returncode=0)` = H53 |
| 446 | 955 `_scan_support(..., depth: int = 0` | `0` -> `-1` | killed by new l1_7 case pinning the documented 3-level exec bound in helpers = H54 |
| 489 | 1046 `len(seen) >= SUPPORT_MAX_MODULES` | `>=` -> `>` | killed by new l1_7 case pinning the documented 64-module bound = H55 |
| 532 | 1169 `support_map(root, baseline)[0]` | `0` -> `-1` | killed by new l1_8 case: a helper that held an exit at `init` is stored with its count and a plain record stays 0 = H56 |
| 787 | 1638 `current[rel].get("bypass", 0)` | `0` -> `-1` | **equivalent**: `current` comes from `snapshot_tests`, and every entry it builds has `bypass` and `indirect_bypass` keys (checked on a project with every tracked kind: test, `.cy.ts`, conftest, pytest.ini, pyproject section, playwright, cypress, vite, `package.json#jest`, `package.json#scripts.test`), so the default is never used |

H51-H56 run: `sbx_logs/hand_mutants_run3_smoke_survivors.json` (H52-H56 KILLED; H51 survived against its first target, l1_9, because the RecursionError fallback hid the difference) and `sbx_logs/hand_mutants_run4_H51.json` (H51 KILLED by the l1_1 case).

Survivors on lines this run did not change (pre-existing code, outside this run's scope, not acted on): 227 (line 472 `_marker_conditions` depth `+1` -> `+2`), 270 (541 `is True` -> `is False`), 574 (1241 `scope_exceeded = True` -> `False`), 702 (1448 `history[-2]` index), 745 (1517 `ledger.get("run", 1)` default), 830 (1757 `return 4` -> `3`).

## Existing tests changed

None. `tests/test_gates.py`, `tests/test_audit_2026_12.py` and `tests/test_cleanroom_2026_12.py` are byte-identical to `3684198`; no `--allow-test-update` was used in this run's ledger.

## Flagged assumptions

- AC-L1-7: a SystemExit-style exit inside a helper function is not counted, only at import time (`sys.exit` in a function called by a test is reported by unittest/pytest as an error, per the research probe); `os._exit` is counted anywhere outside a `__main__` guard.
- AC-L1-10: the "not caught" list rests on the research (Rice's theorem): computed names, data-dependent exits, ctypes/C extensions, pickle, `sys.path` edits, entry points, helpers beyond depth 2.
- Q1 strict default: read only from the root config, in pytest's own file order (`pytest.ini`, `.pytest.ini`, `pyproject.toml`, `tox.ini`, `setup.cfg`); a config in a subdirectory or passed with `-c` is not read.

## Open items

- Helpers are stored in a new top-level ledger key `support_modules` (helper -> sha256, exit count) rather than as `<path>#support` entries in `baseline_tests` (design suggestion). Reason: keeps them out of the locked-file and deletion logic; the behaviour required by AC-L1-7/8 is the same.
- `|| echo` is treated as an always-succeeding script pattern in addition to the patterns in the spec.
- Known false positives (documented): a user function named `compile`/`eval` with a non-literal argument counts as dynamic code; any reference such as `os._exit.__name__` counts as a bypass.
- Known gaps (documented in SKILL.md and `references/anti-reward-hacking.md`): names and strings computed at run time (counted only as `dynamic_code`), data-dependent `exec`, `ctypes`/`pickle`/C extensions, `sys.path` changes, plugins loaded by entry point or `-p`, helpers beyond depth 2, runner configs named with `--config` or built by a wrapper, `playwright-ct.config.*`, and a test script that delegates to another script (`"test": "npm run real-test"`).
- The installed guard used for the ledger is the old version, so its records do not yet use the new rules; installing the new copy is outside this agent's scope.
- Pre-existing (also at `3684198`, line 438 there): when the AST scan of a Python test file raises `RecursionError` (or `SyntaxError`/`ValueError`), `_analyze_test_text` falls back to a regex assertion count with `bypass` 0, so a file that makes the scan recurse too deep would hide its exits. Not changed here (outside L1-L5); worth a follow-up (treat the fallback as `dynamic_code` or refuse).
- 6 mutant_smoke survivors on unchanged lines are listed above and were not acted on.
- Nothing committed or pushed (the orchestrator commits).
