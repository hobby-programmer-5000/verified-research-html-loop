# perf-debug-engineering: clean-room round 1 fixes (build run 2) — verification

Repo `C:/Users/ckstn/gemini-skills/perf-debug-engineering`, branch `claude/limits-2026-12`, base `c66888a` plus the uncommitted L6-L8 work. Nothing committed, pushed, stashed or reset. Inputs: `../triage_r1.md` (verdicts and the user's decisions), `../perf/review_perf.md`, the saved repros in `../perf/repros/` (not edited), the reviewer mutants in `../perf/mut/`.

All outputs of this round are in this folder (`perf_fix/`). Paths below are relative to it unless stated.

## Environments

| Label | Interpreter | Where |
| :--- | :--- | :--- |
| win315 | CPython 3.15.0, Windows 10 19045 | working tree |
| win310 | CPython 3.10.21 (uv), Windows 10 19045 | working tree |
| wsl312 | CPython 3.12.3, Ubuntu 24.04.5 on WSL2 (kernel 6.18.58.1) | tar copy of the working tree in `~/perf-fix-r2/<label>/` (no `.git`, no `__pycache__`) |

## Fail-before evidence

The fail-before runs use `snap_eval`, which is the pre-edit snapshot `snap_before` plus the two new test files. `snap_before` was taken with `tar --exclude=.git` before my first edit, in the session scratchpad.

Caveat: another agent wrote a `sandbox-build-verify-loop` snapshot into the same scratchpad folder name (`snap_before`) at 15:26. That replaced the top-level `README.md`, `.github/workflows/ci.yml` and added sbx-only files (`SKILL.md`, `scripts/`, `references/`, `SHA256SUMS`, sbx `tests/test_*`) in the snapshot. The perf files the new tests read are not affected; I checked by byte comparison:
- `tests/test_limits_2026_12_bench.py`, `tests/test_perf_debug_bench.py` and `skills/.../test_limits_2026_12.py` match the working tree.
- The sbx repo has no `skills/` or `perf-debug-bench/` folder.

For `README.md` and `ci.yml`, I use `git diff HEAD` instead of the snapshot.

- `fail_before_win_py315.txt` (win315, against `snap_eval`):
  - probe file: 24 run, 7 failures, 4 errors, 8 skipped (the POSIX signal class);
  - grader file: 11 run, 8 failures, 2 errors.
- `fail_before_wsl.txt` (wsl312, `snap_eval` copied to `~/perf-fix-r2/failbefore`):
  - probe file: 24 run, 10 failures, 4 errors;
  - grader file: 11 run, 8 failures, 2 errors.

Tests that pass on the snapshot are listed per finding below. They are guard tests (behaviour that must stay) or mutant-killing tests (B4), which by design pass on both trees.

## Per finding

Test file abbreviations: `P` = `skills/perf-debug-engineering/scripts/test_cleanroom_limits_r1.py` (and its byte-identical `.claude` copy); `G` = `tests/test_cleanroom_limits_r1_bench.py`.

### A1 (high): regex after `)` blanks the code below
- **Fix.** The change is the same in the JS tokenizer in `leak_pattern_scan.py` and in `grade_suite.py`; the existing identity test still passes. The tokenizer records each `/` it reads as division on the current line. When a `/*` would open a comment that runs past the end of the line, and a regex read from one of those `/` closes after the `/*`, the line is re-read with that `/` as a regex. A real `/* ... */` comment after a division keeps its old reading.
- **Tests.**
  - `P::test_cr1_a1_regex_after_paren_does_not_blank_the_code_below`: fails before (win315, wsl312), passes after.
  - `P::test_cr1_a1_real_comments_after_a_division_stay_comments`: guard; passes before and after.
  - `G::test_cr1_a1_regex_after_paren_keeps_the_code_below`: fails before, passes after.
- **Repro** `A1_regex_after_paren_blanks_code.py`, win315, after the fix: `NOT_REPRODUCED` (`runs/repros_after_win315.txt`).

### A2 (medium): Windows `python -c 'print("x")'`
- **Fix.** In `bench_guard._split_single_quoted`, the POSIX split is used on Windows when the line has single quotes and every `"` lies inside a single-quoted span. A line whose single quotes do not pair up goes to the program unchanged, as before. The existing pin (`tool "it's" 'x'` passes unchanged) still holds.
- **Tests.** `P::test_cr1_a2_single_quoted_code_with_double_quotes_runs_as_in_a_shell` and `P::test_cr1_a2_windows_split_rules`.
  - Both fail before on win315.
  - On wsl312, `runs_as_in_a_shell` passes before, because the POSIX path already uses `shlex`. `windows_split_rules` fails before.
  - Both pass after.
- **Repro** `A2_windows_single_quotes_with_inner_double_quotes.py`, win315, after the fix: `NOT_REPRODUCED` (`('PASS', '12345')`, `'{"a": 1}'`).

### A3 (low): an unclosed `/*` flips the T2 static checks
- **Fix.** New `grade_suite.has_unclosed_comment(text)`. When it is true, the static word checks fail with a note (`unclosed_comment_note`) in three places: T2 `scene.js`, the T4 no-Node fallback, and T6 `audio_dsp.cpp`.
  - `code_only` itself is unchanged. Existing tests pin `code_only is strip_c_style_comments` and `strip("/* open") == "/* open"`.
  - Blanking the open comment inside `code_only` would also turn the `"... not in code"` checks in the agent's favour.
- **Tests.**
  - `G::test_cr1_a3_has_unclosed_comment` (error before: the name does not exist);
  - `G::test_cr1_a3_unclosed_comment_fails_the_t2_static_checks`;
  - `G::test_cr1_a3_unclosed_comment_fails_the_t6_and_t4_fallback_checks`.
  - All fail before and pass after.
- **Repro** `A3_unclosed_comment_flips_t2_static_checks.py`, after the fix: still prints `REPRODUCED`, as expected. The repro calls `code_only` directly, and that output is pinned by the existing tests above. The grader-level effect (the T2 checks no longer pass on an unclosed comment) is what the three tests check.

### A4 (low): a fetch wrapper with a SQL constant is missed
- **Fix.** New `_module_sql_names(tree)`: module-level names that are bound only to SQL text. Such a name now counts as SQL text when it is the first argument of a `fetch*` call. A zero-argument `cursor.fetchone()` walk stays cleared.
- **Tests.**
  - `P::test_cr1_a4_fetch_wrapper_with_a_module_sql_constant_is_reported`: fails before, passes after.
  - `P::test_cr1_a4_cursor_walks_and_non_sql_names_stay_clear`: guard; passes before and after.
- **Repro** `A4_fetch_wrapper_with_sql_constant_missed.py`, after the fix: `NOT_REPRODUCED`.

### A5 (low): an assertion was reversed without a recorded decision
Decision note, recorded here as the fix asks:
- In run 2, `test_audit_regressions.py` (B7 test) moved `proc.synchronize()` from "must flag GPU-BENCH-01" to "must clear". This follows the run-2 user decision F4: a `.synchronize()` on a receiver of unknown type (aliases, stream objects passed around) counts as a CUDA sync.
- The accepted false negative: a CPU timer around a non-CUDA `.synchronize()` whose receiver cannot be typed from the same file is not reported.
- L7 kept this on purpose: AC-L7-5 and design.md section L7 ("Unknown (clears it, as now) ... keeps `proc.synchronize()` in the B7 test cleared").
- No test was changed in this round. The limit is listed in SKILL.md and README.md ("Known limits", `leak_pattern_scan.py`).

### B1 (high) and B2 (medium): a real Ctrl-C after the leader exited, and a supervisor's group stop, orphaned the benchmark
User decision: keep `start_new_session`. While a command runs on POSIX, catch SIGINT, SIGTERM and SIGHUP and kill the command's group before exiting.

- **Fix in `bench_guard.py`** (`_KillGroupOnStopSignals`, `_StopSignal`, `_end_as_signal`; `run_once` wraps `communicate()`).
- **While the command runs.** On POSIX, and only in the main thread, handlers are installed for SIGINT, SIGTERM and SIGHUP. A signal that is ignored, or whose handler was not set from Python, is left alone.
- **The handler:**
  - It calls `os.killpg(pid, SIGKILL)` at once while the leader is not reaped (`returncode is None`), swallowing `ProcessLookupError`/`PermissionError`.
  - It then raises `_StopSignal`, a `BaseException`.
  - Because the kill happens inside the handler, it comes before `Popen.communicate()` can reap the leader in its own `KeyboardInterrupt` path. That reap was the cause of B1.
  - `_StopSignal` is not a `KeyboardInterrupt`, so `communicate()` does not catch it.
- **After the signal:**
  - The existing `except BaseException` cleanup runs (kill, drain).
  - The old handlers are restored.
  - bench_guard then ends the way the signal would have ended it: `KeyboardInterrupt` for SIGINT under the default handler (exit status -2); re-raise through `os.kill(self, sig)` under SIG_DFL; or calling a Python handler that was set before, then `RuntimeError`.
- **Unchanged:** Windows, and SIGKILL to bench_guard (it cannot be caught).
- **Tests (P, class `TestCr1B1B2RealSignals`).** POSIX only. They use real signals sent to a bench_guard subprocess started with default signal dispositions, check that the background `sleep` of the command's group is gone, and check that the returncode equals `-signal`.

  | Test | wsl312 before | after (wsl312) |
  | :--- | :--- | :--- |
  | `test_cr1_b1_real_sigint_after_the_leader_exited_kills_the_group` | FAIL | ok |
  | `test_cr1_b1_real_sigint_while_the_leader_waits_kills_the_group` | ok (guard: existing path) | ok |
  | `test_cr1_b2_sigterm_to_bench_guards_group_kills_the_benchmark` (`killpg` of bench_guard's group, as `timeout`/CI cancel do) | FAIL | ok |
  | `test_cr1_b2_sigterm_after_the_leader_exited_kills_the_benchmark` | FAIL | ok |
  | `test_cr1_b2_sighup_kills_the_benchmark` | FAIL | ok |
  | `test_cr1_b2_handlers_are_restored_after_each_run` | ok (guard: no handlers before) | ok |
  | `test_cr1_b2_an_ignored_signal_stays_ignored` | ok (guard) | ok |
  | `test_cr1_b2_a_python_handler_runs_after_the_group_is_killed` | ok (guard) | ok |

  Unit tests (class `TestCr1B4L6Units`, all platforms), each an ERROR before (names missing) and ok after:
  - `test_cr1_b1_handler_kills_the_group_only_while_the_leader_is_unreaped`
  - `test_cr1_b1_stop_signal_path_cleans_up_then_ends_as_the_signal`
  - `test_cr1_b1_end_as_signal_follows_the_previous_handler`
  - `test_cr1_b2_no_handlers_on_windows_or_outside_the_main_thread`
- **Repros, wsl312 after the fix** (`repros_B1_B2_after.wsl.txt`, 2 runs each):
  - B1: Ctrl-C path `rc=-2`, background sleep alive `False`, `NOT_REPRODUCED` (2/2).
  - B2: current (new session) `timeout rc=124`, benchmark alive `False`, `NOT_REPRODUCED` (2/2).
  - Before (reviewer, `../perf/repros/out_B1_B2.wsl.txt`): alive `True` in both.

### B3 (high): the tamper scan ran after grading
- **Fix in `grade_suite.main()`.**
  - Before the first grader, it scans the task files and hashes every task file. Excluded: `__pycache__`, `*.pyc`, and T2's `frames/` output folder (`GRADER_OUTPUT_DIRS`).
  - After grading, it rescans and compares the hashes. Each changed, added or removed file adds the suspect `{"file": ..., "line": None, "pattern": "task file changed during grading"}`.
  - Suspects from the first scan and from the rescan are both kept.
- **Tests:**
  - `G::test_cr1_b3_tamper_line_erased_during_grading_is_still_reported`: in-process `main()`, with a grader that erases the line.
  - `G::test_cr1_b3_added_and_removed_files_count_as_changes`.
  - `G::test_cr1_b3_real_self_erasing_task_module_is_reported`: a real `grade_suite.py --task t3` run on a temp copy, with a task module that erases its own tamper line on import.
  - All fail or error before, and pass after.
  - The existing AC-L8-2 `--all` golden test still passes. The golden baseline gives no "changed during grading" suspect.
- **Repro** `B3_l8_scan_runs_after_grading_self_erasing_tamper.py`, win315, after the fix: `NOT_REPRODUCED`. The self-erasing case now reports the tamper line and the changed file.

### B4 (medium): 10 hand mutants survived
- **Fix.** Tests only; one case per mutant.
  - `P::test_cr1_b4_rebound_names_are_not_proven_non_cuda`: L7 rebound class, Store/Del names, except name, import shadow.
  - `P::test_cr1_b4_killpg_permission_error_is_swallowed`: mocked `killpg` raises `PermissionError`.
  - `P::test_cr1_b4_windows_timeout_message_has_no_process_group_text`.
  - `G::test_cr1_b4_l8_patterns_each_mutant_dropped`: `del json.dumps`, `json.dumps += x`, `from sys import __stdin__`, `sys._current_frames()`.
- **Mutant run.** `run_mutants_r2.py` is a copy of the reviewer's `run_mutants.py`. It applies the same 10 mutant edits, to a copy of the fixed tree given as argv[1]. Each test list starts with the new test classes.
  - The mutant texts still match the fixed tree exactly (each `count(old) == 1`).
  - win315 (`runs/reviewer_mutants_r2_win315.txt`, `mutants_r2_win32.json`): **10/10 KILLED**. Each is killed by the new test file; the old test files still pass on each mutant, as in the review.
  - wsl312 (`mutants_r2_linux.json`): see the Mutants section.

### B5 (medium): AC-L6-3 and AC-L6-4 contradict each other
Spec restatement for this round (the spec file in `01-research/` is not edited by the build stage):
- **AC-L6-3 (restated).** A SIGINT delivered to bench_guard (a real signal, not a mocked `communicate`) leaves no process of the command's group alive. This includes the case where the leader has already exited. SIGTERM and SIGHUP behave the same (user decision B1/B2).
  - Tests: the `TestCr1B1B2RealSignals` class above. The old mocked tests stay; they still cover the exception path.
- **AC-L6-4 (restated).** The group is killed before the leader is reaped. On the signal path, the signal handler sends `killpg(SIGKILL)` while `returncode is None`. Python runs the handler between bytecodes of `communicate()`, before that function's own `KeyboardInterrupt` path can reap the leader, so the contradiction does not arise.
  - One window stays: a signal that lands after `waitpid()` reaped the leader but before `Popen` stored the status. It is listed as a known limit.
- **Docs.** The `bench_guard.py` module docstring and SKILL.md now describe the interrupt path. They name SIGINT/SIGTERM/SIGHUP, SIGKILL and the reap, and README.md has the same paragraph.
  - `P::test_cr1_b5_docs_say_how_the_interrupt_path_works` fails before and passes after.

### B6 (low): the L7 non-CUDA proof had false positives
- **Fix in `_SyncReceivers` (`leak_pattern_scan.py`).** These classes count as unknown, and an unknown receiver clears GPU-BENCH-01:
  - a class with a decorator, a metaclass keyword, a class-body assignment to `synchronize`, or `__getattribute__`;
  - a class whose own `synchronize` is decorated;
  - a class with `__getattr__` and no own `synchronize`.
  
  Patched receivers (`x.synchronize = ...`) are keyed by scope plus receiver text. The scope is the innermost function, lambda or class, and a method's scope is its class.
- **Tests:**
  - `P::test_cr1_b6_classes_that_can_forward_synchronize_are_unknown`;
  - `P::test_cr1_b6_a_patched_synchronize_counts_only_in_its_own_scope`.
  - Both fail before and pass after.
- **Repro** `B6_l7_noncuda_proof_false_positives.py`, after the fix: control `[]`, and cases a, b and c are all cleared. The script's summary line prints `PARTIAL 0/3`, meaning 0 of 3 cases still give a false GPU-BENCH-01.

### B7 (low): the L8 scan missed literal forms and flagged config writes
- **Fix in `oracle_tamper_patterns`.**
  - These count as module references: `importlib.import_module('m')` and `__import__('m')` (top-level name for `__import__`), `sys.modules['m']` and `sys.modules.get('m')`, `vars(m)[...]` and `m.__dict__[...]`.
  - Any other use of `sys.modules` (e.g. iterating `.items()`) is reported as `__main__ access`.
  - `/dev/stdin`, `/dev/fd/0` and `/proc/self/fd/0` are reported as stdin reads.
  - "Module attribute assignment" (also dict writes, mutating dict calls, `setattr`/`delattr`) is now limited to depth-1 targets. Deeper targets count only under the signer-path modules: `builtins`, `contextlib`, `hashlib`, `hmac`, `importlib`, `io`, `json`, `os`, `sys`. `os` is included because an existing test pins `os.path.join = None`.
  - `torch.backends.cuda.matmul.allow_tf32 = False`, `torch.backends.cudnn.benchmark = True`, `logging.root.level = 10` and `decimal.DefaultContext.prec = 28` are no longer flagged.
- **Tests:**
  - `G::test_cr1_b7_literal_forms_of_the_listed_routes_are_flagged`;
  - `G::test_cr1_b7_configuration_writes_and_named_module_reads_are_not_flagged`.
  - Both fail before and pass after. The existing `test_ac_l8_1_scanner_patterns` still passes.
- **Repro** `B7_l8_pattern_misses_and_noise.py`, after the fix: `missed 0/8`, `flagged benign 0/4`, `NOT_REPRODUCED`.

### B8 (low) and B9 (low): documented only
- **B8.** SKILL.md and README.md ("Known limits", `leak_pattern_scan.py`) state that the stdlib cases of the non-CUDA rule are defensive: no stdlib object has `.synchronize()`.
- **B9.** `perf-debug-bench/README.md` section 4 has a new bullet, "Known limit, child processes": on POSIX, `run_cmd` and `run_token_child` kill only the direct child, and AC-L6-6 is open.

### Docs test
- `G::test_cr1_b3_b7_a3_readme_section_4_states_the_new_rules` checks that section 4 of `perf-debug-bench/README.md` states:
  - the scan runs before grading;
  - "task file changed during grading";
  - the unclosed-comment rule;
  - the literal forms and the config-write non-flags.
- It fails before and passes after.

## Gates

CI steps (`.github/workflows/ci.yml`, now with two new `-v` steps for the new test files) run by `ci_steps.sh`, one suite at a time:

| Step | win315 (`runs/iter1_win_py315.log`) | win310 (`runs/iter1_win_py310.log`) | wsl312 (`runs/iter1_wsl.log`) |
| :--- | :--- | :--- | :--- |
| copy check (SKILL.md, scripts, references) | rc 0 | rc 0 | rc 0 |
| golden fixture check | rc 0 | rc 0 | rc 0 |
| test_probes (7) | OK | OK | OK |
| test_audit_regressions (27) | OK | OK | OK |
| test_perf_debug_bench (24) | OK | OK | OK |
| test_limits_2026_12 (25) + `.claude` copy (25) | OK | OK | OK |
| test_limits_2026_12_bench (6) | OK | OK | OK |
| test_cleanroom_limits_r1 (24) + `.claude` copy (24) | OK (8 POSIX skips) | OK (8 POSIX skips) | OK, no skips |
| test_cleanroom_limits_r1_bench (11) | OK | OK | OK |
| `leak_pattern_scan --fail-on-high` on the scripts | rc 0 | rc 0 | rc 0 |

- **Static gate.** Snapshot copy of sbx `run_static_gates.py` (sha256 `251eccb4…`) with `--strict-security`, run on the 9 changed code and test files including the `.claude` copies and `ci.yml`: `[PASS] Checked 9 file(s) ... with 0 errors` (`iter1_static_gate.txt`).
- **Mirror and endings.**
  - `.claude/skills/perf-debug-engineering/` is byte-identical to `skills/perf-debug-engineering/` (copy-check step).
  - All changed files use LF and end with a newline.
  - The golden fixtures are unchanged (fixture-check step; `git status` shows nothing under `perf-debug-bench/_golden_baseline`).
- **Existing tests.** No existing test file was edited; the ledger's 8 locked test files are unchanged.

## Mutants

MUTANTS_PLACEHOLDER

## Diff scope

Changed files, line counts by `difflib` against `snap_before`, or against `git diff HEAD` for `README.md` and `ci.yml`:

| File | Lines changed |
| :--- | :--- |
| `bench_guard.py` (×2 copies) | 131 each |
| `leak_pattern_scan.py` (×2 copies) | 154 each |
| `grade_suite.py` | 280 |
| `SKILL.md` (×2 copies) | 12 each |
| `README.md` | about 12 (14 against HEAD, which includes the L6-L8 test lines) |
| `perf-debug-bench/README.md` | 5 |
| `ci.yml` | 7 |
| new tests (`P` ×2, `G`) | 448 + 448 + 235 |

Code in the three scripts: 565 changed lines. This is well over the G2 heuristic (3 files / 100 LOC). It is expected for a round that fixes 12 findings across three scripts, and it is recorded in the ledger.

## Documented known limits

Listed in SKILL.md and README.md ("Known limits ...") and in `perf-debug-bench/README.md` section 4.

**`bench_guard.py`:**
- SIGKILL to bench_guard itself orphans the group.
- A descendant that calls `setsid`/`setpgid` survives.
- Processes left by a successful run are not killed.
- On Windows, Ctrl-C or an exception while waiting does not run `taskkill`.
- A stop signal that lands after `waitpid()` reaped the leader, but before `Popen` stored its status, could in theory `killpg` a reused group ID.

**`leak_pattern_scan.py`:**
- An unknown `.synchronize()` receiver still clears GPU-BENCH-01 (the A5/F4 false negative).
- The stdlib cases are defensive (B8).
- The JS tokenizer is still a heuristic: `/` after `)` is division unless the A1 rule applies.

**`grade_suite.py`:**
- Routes the tamper scan does not see: names built at run time, child processes, code outside the task folders.
- The grader kills only the direct child on POSIX (AC-L6-6, B9).
- The grader is not a sandbox.

## Open items

- AC-L6-6 (grader group kill) stays open (optional in the spec; B9).
- macOS is untested. Two questions stay open there: whether `killpg` reports EPERM for a group with a zombie leader (the code swallows it), and how signals are delivered. POSIX was checked only on Ubuntu 24.04 with Python 3.12; there was no POSIX run with Python 3.10.
- Windows Ctrl-C does not run `taskkill /T /F`.
- SIGKILL to bench_guard orphans the group. This cannot be fixed in-process.
- A3 repro output is unchanged by design (`code_only` pinned); the grader checks are covered by tests.
- The spec text for AC-L6-3, AC-L6-4 and AC-L7-1 (B5, B8) is restated here, not edited in `01-research/spec.md`.

## Loop ledger

LEDGER_PLACEHOLDER

## Addendum (main session, 2026-12-13): mutants and loop ledger

The fix agent was stopped before it filled the two placeholders above (`MUTANTS_PLACEHOLDER` in "Mutants", `LEDGER_PLACEHOLDER` in "Loop ledger"). This section takes their place; the earlier text is left as written. No file in the perf repo changed after iteration 1 was recorded (checked with `find -newermt "2026-12-12 18:20"`: no hits).

### Mutants

Whole-file runs (`mutant_smoke.py --extended-operators`, cleanroom test subset, WSL Python 3.12): `mutants_iter1_*.json`. Filtered to the lines this round changed (difflib against the reviewed build): `mutants_iter1_changed_lines.txt`, re-derived by `changed_line_survivors_mine.py` into `changed_line_survivors_mine.json`.

| File | Changed-line mutants | Killed by subset | Timeout (watchdog) | Survived subset | Survivors killed by full area tests |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `bench_guard.py` | 11 | 11 | 0 | 0 | n/a |
| `leak_pattern_scan.py` | 55 | 28 | 2 | 25 | 25 |
| `grade_suite.py` | 103 | 59 | 1 | 43 | 43 |

The 68 subset survivors were applied again by id (`_apply_mutation(..., extended=True)` + `ast.unparse`) and run against every test file of their area, stopping at the first failure (`rerun_survivors_full_tests_mine.py`, WSL; result `rerun_survivors_full_tests_mine.json`, log `.log`): killed 68, survived 0, not applied 0. Killing files: `tests/test_perf_debug_bench.py` 59, `test_audit_regressions.py` 7, `tests/test_limits_2026_12_bench.py` 2.

Control: the unparse step alone, with no mutation, passes `test_audit_regressions.py` (27 tests OK, 1 skipped), so the 7 kills by that file come from the mutation and not from reformatting.

The 3 timeouts are `j += 1` → `j += 0` in tokenizer loops (infinite loop); the watchdog stopping them counts as detected.

Reviewer hand mutants (B4): 10/10 killed on Windows 3.15 (`mutants_r2_win32.json`) and WSL 3.12 (`mutants_r2_linux.json`).

No equivalent mutant is declared and no test was added for this step.

### Loop ledger

`loop/02-build/loop_guard_perf.json`, run 2:

- Iteration 1 (fix agent, 2026-12-12 18:25): 41 checks passed, `mutant_smoke_changed_lines` failed (subset survivors), decision CONTINUE, warning that the diff touches 13 files. Output: `ledger_iter1.txt`.
- Iteration 2 (this session): the same 41 checks plus `mutant_smoke_changed_lines` passed, with the evidence above. Code and tests are unchanged since iteration 1, so the 41 checks carry over. Output: `ledger_iter2.txt`.
