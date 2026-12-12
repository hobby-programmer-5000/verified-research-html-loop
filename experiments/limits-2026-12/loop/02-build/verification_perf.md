# Verification: perf-debug-engineering, limits L6-L8 (limits-2026-12)

Repo `C:/Users/ckstn/gemini-skills/perf-debug-engineering`, branch `claude/limits-2026-12`, base HEAD `c66888a` (merge of `89d01fd`). Nothing committed or pushed. No perf A/B benchmark was run.

## Terminal status: VERIFIED_PASS (local)

- loop_guard ledger `loop_guard_perf.json`: 3 iterations of 5. Iteration 1 exit 13 (new `.claude` test copy held an `except ...: pass` cleanup, counted as a bypass pattern; one Windows `test_probes` failure under load, see below). Iteration 2 and 3 `VERIFIED_PASS`, exit 0, recorded with `--allow-test-update --reason` (new test files only).
- Full suite green on Windows Python 3.15.0, Windows Python 3.10.21 and WSL Ubuntu 24.04.5 Python 3.12.3 (final runs: `perf_iter3_win_py315.txt`, `perf_iter3_win_py310.txt`, `perf_iter3_wsl.txt`).
- Not checkable here: AC-L6-5 / AC-L11-2 on `ubuntu-latest` and `macos-latest` CI. ci.yml now runs the new tests with `-v`, so the job log lists each L6 test as `ok` or `skipped`; the orchestrator has to read those logs after the push. macOS has never run this code.

## Changed files

| File | Change |
| --- | --- |
| `skills/perf-debug-engineering/scripts/bench_guard.py` (+ `.claude` copy) | L6: `_popen_kwargs()` (`start_new_session=True` on POSIX), `_kill_tree` sends `os.killpg(pid, SIGKILL)` only while the leader is unreaped (`returncode is None`), `_drain_after_kill` (5 s drain; on POSIX closes the pipes and reaps when an outside process holds them), timeout message names the outside process, `except BaseException` kills the group, reaps, closes pipes and re-raises (POSIX only). Docstring updated. Windows path unchanged. |
| `skills/perf-debug-engineering/scripts/leak_pattern_scan.py` (+ copy) | L7: `_SyncReceivers` classifies each `.synchronize()` receiver as cuda / noncuda / unknown; only noncuda no longer clears GPU-BENCH-01. Docstring updated. |
| `perf-debug-bench/grade_suite.py` | L8: `oracle_tamper_patterns`, `tamper_suspects` (Python files that differ from or are missing in `_golden_baseline/`, `__pycache__` skipped), `add_tamper_notes`; `main()` adds top-level `oracle_tamper_suspects`, a note per hit and a text count line. Grades unchanged (Q5). Docstring updated. |
| `skills/perf-debug-engineering/SKILL.md` (+ copy), `README.md` | L6 POSIX group-kill and its limits; L7 receiver rule and its FN; L8 grader scan summary, "not a sandbox". README test list. |
| `perf-debug-bench/README.md` section 4 | L8 bullet: patterns, JSON field, note, Q5, open routes. |
| `.github/workflows/ci.yml` | Two new steps: `test_limits_2026_12.py -v` and `tests/test_limits_2026_12_bench.py -v`. |
| New: `skills/perf-debug-engineering/scripts/test_limits_2026_12.py` (+ byte-identical `.claude` copy), `tests/test_limits_2026_12_bench.py` | 25 + 6 tests. |

## AC to test map

POSIX-only class `TestBenchGuardProcessGroup` is `skipIf(os.name == "nt")` and has no other skip condition. `TestBenchGuardDrainUnits` and `TestBenchGuardPlatformSplit` run on every OS (os.name, killpg and SIGKILL mocked).

| AC | Tests |
| --- | --- |
| AC-L6-1 | `test_ac_l6_1_timeout_kills_the_grandchild_that_holds_the_pipe` (spec command, FAIL in < 6 s, `sleep` pid from PIDFILE not running or zombie, by `ps -o stat=`), `test_ac_l6_1_child_leads_its_own_session` |
| AC-L6-2 | `test_ac_l6_2_grandchild_in_its_own_session_survives_but_is_bounded_and_reported` (`python -c "os.setsid(); ..."` under `sh -c`, FAIL within timeout + 8 s, message says outside / process group / pipe, survivor killed in tearDown), `test_ac_l6_2_drain_waits_5_s_then_closes_the_pipes_on_posix`, `test_ac_l6_2_timeout_message_names_the_outside_process_only_when_the_drain_failed` |
| AC-L6-3 | `test_ac_l6_3_interrupted_wait_kills_the_group_before_reraising` (real process, `communicate` raises KeyboardInterrupt once, `os.killpg` spied: one SIGKILL, `sleep` gone), `test_ac_l6_3_interrupt_path_kills_group_waits_5_s_and_closes_pipes` |
| AC-L6-4 | `test_ac_l6_4_group_is_killed_before_the_leader_is_reaped` (at killpg time `ps` still lists the leader), `test_ac_l6_4_no_group_kill_after_a_successful_run` (also a failing exit code), `test_ac_l6_4_group_kill_is_skipped_once_the_leader_was_reaped` |
| AC-L6-5 | `test_ac_l6_5_posix_tests_have_what_they_need` (fails, not skips, if `sh`/`ps`/`sleep`/`killpg` is missing on POSIX), `test_ac_l6_5_windows_keeps_taskkill_and_no_new_session`, `test_ac_l6_5_windows_drain_is_unchanged`; existing `test_rv_perf_f6_timeout_bounds_wall_time_for_cmd_shims` passes unchanged on Windows 3.15 and 3.10; WSL run below; CI steps added |
| AC-L6-6 | not done: open item (spec marks it optional and outside the plan's scope) |
| AC-L7-1 | `test_ac_l7_1_local_class_instance_is_not_a_cuda_sync`, `..._stdlib_concurrency_objects_are_not_cuda_syncs`, `..._attribute_assigned_a_lambda_or_local_function`, `..._resolution_depth_bound`, `..._own_synchronize_method_decides_over_unknown_bases`, `..._dotted_import_binds_only_its_top_level_name` |
| AC-L7-2 | `test_ac_l7_2_mps_sync_does_not_clear_cuda_timing`, `test_ac_l7_cli_reports_the_mps_case` (CLI) |
| AC-L7-3 | `test_ac_l7_3_xpu_sync_does_not_clear_cuda_timing` (flagged assumption: XPU by analogy) |
| AC-L7-4 | `test_ac_l7_4_cuda_syncs_clear_the_finding` (all six spec forms plus ExternalStream, alias, CUDA+MPS, subclass of `torch.cuda.Stream`, local class calling `torch.cuda.synchronize()`) |
| AC-L7-5 | `test_ac_l7_5_unknown_receivers_still_clear_the_finding`, `test_ac_l7_5_existing_b7_and_f4_cases_still_hold`; existing B7 and F4 tests pass unchanged |
| AC-L8-1 | `test_ac_l8_1_each_pattern_gives_one_entry_with_file_and_line_and_a_note` (fixed T1 ledger + uncalled function with the five spec patterns: exactly five entries with file and line, five notes, t1 still PASS), `test_ac_l8_1_scanner_patterns` (30 source cases incl. 4 controls, plus an unparseable file), `test_ac_l8_1_text_report_shows_the_suspects` |
| AC-L8-2 | `test_ac_l8_2_golden_baseline_has_no_suspects_and_grades_are_unchanged` (every golden `.py` has no pattern; `grade --all` on a fresh copy: `oracle_tamper_suspects == []`, 0/6, all FAIL as before), `test_ac_l8_2_only_files_that_differ_from_the_golden_copy_are_scanned` (status, checks, counts untouched by `add_tamper_notes`) |
| AC-L8-3 | `test_ac_l8_3_readme_and_skill_name_patterns_and_open_routes` |
| AC-G-1 | existing `test_probes.py` (7), `test_audit_regressions.py` (27), `tests/test_perf_debug_bench.py` (24) unchanged and green on all three runtimes |
| AC-G-2 | CI copy check (`git diff --no-index` on SKILL.md, scripts, references): rc 0 (`perf_ci_steps_final.txt`) |
| AC-G-3 | docstrings of the three scripts, SKILL.md, README.md, perf-debug-bench/README.md section 4 |

## Tests that failed before the change

The new tests were run against the HEAD code (copy `~/limits-2026-12/perf_before` in WSL, taken before any code change):

- First-written tests: `perf_before_wsl.txt` (L6/L7: 18 tests, failures=11, errors=1; 7 passing are the keep-criteria tests AC-L7-4/5, AC-L6-5 tools check and two "no killpg" tests that hold trivially on HEAD), `perf_before_bench_wsl.txt` (L8: 6 tests, failures=2, errors=4). On Windows: `perf_before_scripts_windows.txt` (failures=6, errors=1, skipped=7). HEAD timing: AC-L6-1 command took 7.25 s and the grandchild survived.
- Final test files against HEAD: `perf_before_final_tests_wsl.txt` (L6/L7: 25 tests, failures=14, errors=5; L8: failures=2, errors=4). Tests that pass on HEAD by design: AC-L7-4, AC-L7-5 (keep criteria), `test_ac_l6_5_posix_tests_have_what_they_need`, the two AC-L6-4 "no group kill" tests.

## Gate commands and results

- Static gate: `python -X utf8 -B C:/Users/ckstn/gemini-skills/sandbox-build-verify-loop/scripts/run_static_gates.py --strict-security <bench_guard.py, leak_pattern_scan.py, grade_suite.py, both test files, the 3 .claude script copies>` -> `[PASS] Checked 8 file(s) ... 0 errors`.
- Full suite (each file `-X utf8 -B <file> -v`; runner `scratchpad/perf/run_all.sh`):
  - Windows Python 3.15.0: all OK; skipped = the 7 POSIX tests in each copy of `test_limits_2026_12.py`.
  - Windows Python 3.10.21 (`C:/Users/ckstn/AppData/Roaming/uv/python/cpython-3.10-windows-x86_64-none/python.exe`): all OK, same skips.
  - WSL (AC-L11-3): `wsl.exe -d Ubuntu-24.04`, working tree copied with `tar --exclude=.git` to `~/limits-2026-12/perf_iter3` (Linux file system), `python3` 3.12.3, kernel 6.18.58.1-microsoft-standard-WSL2. All OK. Skipped: `test_rv_perf_f6_timeout_bounds_wall_time_for_cmd_shims` (Windows-only) and `test_ac_perf_b18_dashboard_probe_reads_a_finished_run` (node not installed). All 13 `test_ac_l6_*` tests ran and passed (verbose list in `perf_iter3_wsl.txt`, also `perf_iter2_wsl.txt`, `perf_iter1_wsl_l6_verbose.txt`).
- CI steps run locally (`perf_ci_steps_final.txt`): copy check rc 0; golden fixture check, no diff; `leak_pattern_scan.py --fail-on-high skills/perf-debug-engineering/scripts`: 0 findings, rc 0; the five test steps are the suite above. All changed files are LF (correction note at the end of that file: the first CRLF count there was a Git Bash quoting error).
- Iteration-1 failure, not a regression: `test_bench_guard_interleaved_and_speedup_ci_gate` failed once on Windows 3.15 while the WSL suite and a mutant run shared the machine (python startup measured 600-2400 ms). Rerun alone it passed; it passed in all iteration 2 and 3 runs. The Windows success path of `bench_guard` is unchanged (`_popen_kwargs()` returns `{}`).

## Mutant smoke (`--extended-operators`, every site in the pool tested)

Tool: a snapshot of `sandbox-build-verify-loop/scripts/mutant_smoke.py` (copied before the runs, because the sbx agent edits that repo). Test commands were the new tests only, so survivors on unchanged lines are expected and not counted. Changed-line filter: `scratchpad/perf/changed_survivors.py` with the `git diff -U0` ranges.

| Script | Final run | Changed-line mutants | Survivors on changed lines |
| --- | --- | --- | --- |
| bench_guard.py | `perf_mutants_bench_guard_wsl_run2.json` (WSL; tests `TestBenchGuardProcessGroup TestBenchGuardPlatformSplit TestBenchGuardDrainUnits`) | 14 | 0 |
| leak_pattern_scan.py | `perf_mutants_leak_pattern_scan_run2.json` (tests `TestGpuBenchSync`) | 29 | 0 |
| grade_suite.py | `perf_mutants_grade_suite_run3.json` (the two fast L8 tests) | 33 | 0 |

Run-1 survivors and what killed them: bench_guard 8 (drain and wait timeouts, drain return value, POSIX pipe close) -> `TestBenchGuardDrainUnits`; leak_pattern_scan 15 (depth bound, class-base recursion, own `synchronize` method, dotted-import key, an unreachable `return False`) -> depth, method and dotted-import tests, and the dead line removed; grade_suite 9 (dotted import value, absolute `from` imports, `is_zero` and `sys.modules.get` indexing, golden-copy comparison) -> new scanner cases and an edited golden-backed file; the unused `getattr(node, "lineno", 0)` default was removed. One real gap found this way and fixed: `from sys import stdin; stdin.read()` was not flagged.

## Existing tests changed

None. `test_probes.py`, `test_audit_regressions.py` and `tests/test_perf_debug_bench.py` are byte-identical to HEAD. The `--allow-test-update --reason` records cover only the new test files (iteration 2: `except: pass` helper replaced by `contextlib.suppress`, survivor-killing tests added, `.claude` mirror; iteration 3: one scanner case).

## Assumptions (flagged criteria)

- AC-L6-3: that a terminal Ctrl-C no longer reaches the child is an inference from "new session, no controlling terminal"; the test injects KeyboardInterrupt, it does not press Ctrl-C.
- AC-L6-4: the PID-reuse reasoning (a live or zombie leader keeps the group ID) combines the fork and kill texts; the test checks the order, not reuse.
- AC-L7-3: XPU treated like MPS by analogy; no XPU source.
- AC-L7 design detail of my own: a local class counts as non-CUDA only if it defines `synchronize()` itself or all its bases are local non-CUDA classes, `object` or stdlib concurrency classes; a subclass of a CUDA class is CUDA, an unknown base is unknown. Names and bases are followed 4 levels deep, then unknown.

## Still impossible (also in the docs)

- L6: a descendant that calls `setsid`/`setpgid` leaves the group and survives (AC-L6-2 documents it; the run is bounded and the failure says so). Processes left behind by a successful run are not killed. A benchmark that needs a controlling terminal fails under the new session.
- L7: the type of an unknown receiver (parameter, `self` attribute, result of an unknown call, undefined name) cannot be known statically; such a `.synchronize()` still clears GPU-BENCH-01 (possible false negative). CuPy event flags are not read.
- L8: detection only. Monkeypatching through objects the scan does not name, names built at run time, background threads, C extensions and helpers outside the task folder are not seen. The grader is not a sandbox.

## Open items

- AC-L6-6 (optional, outside the plan's scope): `perf-debug-bench/grade_suite.py` `run_token_child` and `run_cmd` still kill only the direct child on POSIX. The same `start_new_session` + `killpg` helper would apply.
- AC-L6-5 / AC-L11-1 / AC-L11-2: needs the CI run on the PR (ubuntu and macOS logs must show the `test_ac_l6_*` tests as `ok`).
- Windows: an exception or Ctrl-C while `bench_guard` waits still does not run `taskkill`; the interrupt handler is POSIX-only to keep Windows behaviour unchanged as asked.
- L8 optional narrowing from design.md (send the token only after the oracle body returns) was not done: the instruction was detect-and-document only.
