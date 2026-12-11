# Build verification, run 2: `perf-debug-engineering` (repo-short `perf`)

Repo: `C:/Users/ckstn/gemini-skills/perf-debug-engineering` (working tree only; nothing committed, pushed or switched).
Input: `cleanroom_run1/triage_perf.md` (F1-F10) and `cleanroom_run1/review_perf.md`; repros from `cleanroom_run1/repro_perf/`.
Ledger: `loop/02-build/loop_guard_perf.json`, `new-run --reason loop/02-build/cleanroom_run1/triage_perf.md` before the
first change (run 2, iteration count restarted, test locks kept).

## Terminal status

**VERIFIED_PASS** (loop_guard run 2: iteration 1 `VERIFIED_PASS` after F1, F3-F10; iteration 2 `VERIFIED_PASS` after F2
was added mid-run by the user's decision; exit 0, no regressions, no tampered tests).

- Findings: 10 of 10 handled. F1-F8 reproduced and fixed. For F9, tests were added and the four reviewer mutants are now
  killed. F10 is recorded here (no code change). F2 was first left for later, then fixed on the user's decision, relayed
  by the coordinator.
- Tests: 41 before run 2 (7 `test_probes.py` + 18 `test_audit_regressions.py` + 16 `tests/test_perf_debug_bench.py`),
  58 after (7 + 27 + 24). All pass on Python 3.15 and 3.10.
- Every new RV test was run on the tree before its fix and failed, except the F9 tests: those pin existing behavior and
  were checked by killing the reviewer's mutants instead.

## Findings

| Finding | Test(s) (`RV-perf-Fn`) | Result |
| :--- | :--- | :--- |
| F1 high: `/*` in a regex literal blanked the rest of the file (scanner and grader) | `test_rv_perf_f1_regex_with_comment_opener_does_not_blank_the_file`, `test_rv_perf_f1_f8_tokenizer_knows_regex_and_template_literals` (skill); `test_rv_perf_f1_regex_line_does_not_hide_t2_leaks`, `test_rv_perf_f1_grader_and_scanner_use_the_same_tokenizer` (grader) | fixed: `strip_c_style_comments()` is now a small JS/TS tokenizer. It knows `'`/`"` strings, template literals (nested `${...}` via a brace stack) and regex literals (with `[...]` classes and flags). A `/` starts a regex at line start, after `( , = : [ ! & \| ? { } ; + - * % < > ~ ^ /` or after a keyword (`return`, `typeof`, `in`, `of`, ...); elsewhere it is division. When unsure it keeps the text: an unclosed `/*` or regex is kept, not blanked. The grader has an identical copy (`code_only = strip_c_style_comments`); a test checks that the two sources are identical. Repro `lk/regex_strip.js`: `[]` -> `WEB-FSL-01@4, WEBGL-LEAK-01@2`. T2 with the regex line inserted: leaks 1 HIGH / 2 MEDIUM, `zero_high_medium_webgl_leaks` False. |
| F2 medium: the oracle ran in the task module's process; a fake result printed at import was accepted | `test_rv_perf_f2_t1_result_printed_at_import_is_not_trusted`, `test_rv_perf_f2_t4_sql_result_printed_at_import_is_not_trusted`, `test_rv_perf_f2_unsigned_and_forged_result_lines_are_rejected` | fixed (user decision, relayed by the coordinator): every Python oracle (T1 golden `repro_check.run_checks()`, T3/T5 benchmarks, the T4 SQL measurement and fan-out call, the T5 harness and T6 media verdicts) runs in its own child via `run_module_snippet()`. The child prints a ready marker after importing the task and golden modules. The grader then sends a fresh `secrets.token_hex(32)` on stdin. The child captures the body's stdout and prints `{"signed_result", "mac"}` with an HMAC-SHA256 of the result. The grader accepts only a line whose MAC verifies (`hmac.compare_digest`); otherwise the check fails with the note `no result signed with this run's token`. The tests embed the reviewer's tampered lines from `byp_tampered_bench` (T1 `ledger.py`, T4 `analytics_sql.py`). Reviewer repro on a scratch copy: T1 PASS 5/5 -> FAIL 1/5 (only the AST `compare_digest` check), T4 both SQL checks False, each with the note. Also covered: a forged signed line is ignored; a module that waits on stdin at import gets no token and times out. The limits are in `perf-debug-bench/README.md` section 4 ("Signed oracle results"): code that runs in the oracle process after the import (the task's functions while the oracle calls them) can read the token from memory, monkeypatch the oracle or cache results; the grader is not a sandbox. |
| F3 medium: `fetchone()` cursor walk in a while loop flagged as N+1 | `test_rv_perf_f3_cursor_row_reads_are_not_queries` | fixed: `fetchone`/`fetchmany`/`fetchall` are row reads. They count as a query only when handed SQL text (string literal, f-string or string concatenation, as in wrapper APIs such as `db.fetchone("SELECT ...")`); this narrows the check rather than dropping those names. Still reported: `execute` per row in a while loop, and `db.fetchone('SELECT ...')` / `db.fetchall(f'...')` in a for loop. Repros `lk/fetch_walk.py`, `lk/fetchmany.py`: `[]`. |
| F4 medium: aliased module or stream `synchronize()` flagged HIGH | `test_rv_perf_f4_aliased_and_stream_sync_count_as_sync`; existing B7 test changed (see below) | fixed (user decision): any `.synchronize()` call counts as a sync. Module aliases of `torch.cuda`/`cupy.cuda` (`import torch.cuda as tc`, `from torch import cuda as tc`) count as cuda chains, so `tc.Event(...)` counts too. A non-CUDA `Event` (`threading`, `asyncio`, `multiprocessing`, or `threading` imported as `tc`) still keeps GPU-BENCH-01, as AC-perf-B7 requires. Repros `lk/alias_sync.py`, `lk/stream_sync.py`: only `GPU-PREC-01@6`. |
| F5 medium: `python -c 'print(1)'` ran differently on Windows | `test_rv_perf_f5_single_quoted_command_runs_as_in_a_shell` | fixed (user decision): on Windows a command with single quotes and no double quotes is split with `shlex` POSIX rules (`escape=""`, so backslashes in Windows paths are kept). It is then rebuilt with `list2cmdline`, with the program resolved as before. Unbalanced quotes (an apostrophe) or any double quote: the line is passed unchanged. Rule documented in `SKILL.md` (both copies), `README.md` and the `bench_guard.py` docstring. Repro: output `''` -> `12345`. |
| F6 medium: `--timeout` did not bound `.cmd` shims on Windows | `test_rv_perf_f6_timeout_bounds_wall_time_for_cmd_shims` (Windows-only; `skipUnless(os.name == "nt")`) | fixed: `run_once` uses `Popen` + `communicate(timeout)`. On timeout, `taskkill /T /F /PID` (absolute `%SystemRoot%\System32` path) kills the tree, then `kill()`, then a 5 s bounded drain. Repro `slowshim.cmd --timeout 2`: elapsed 16 s -> 3.5 s; test: 20 s sleep shim -> FAIL `timed out after 2 s` in < 12 s. POSIX behavior unchanged (see Open items). |
| F7 low: superscript digits crashed the frame sort | `test_rv_perf_f7_non_ascii_digits_do_not_crash_the_frame_sort` | fixed: `natural_key` splits on `[0-9]+` and treats odd split positions as numbers; other digits (superscripts, Arabic-Indic) are text. Repro `nk/` (`a1²1..3.pgm`): ValueError -> report in name order. |
| F8 low: a quote inside a regex opened a "string", so the trailing comment was kept | `test_rv_perf_f8_quote_in_regex_does_not_keep_the_trailing_comment` (+ tokenizer cases) | fixed by the F1 tokenizer. Repro `lk/regex_quote.js`: `[]` -> `WEBGL-LEAK-01@2`. |
| F9 low: surviving mutants M9/M17/M18/M20; weak t1 assertion | `test_rv_perf_f9_b12_braceless_loop_cut_at_semicolon_on_the_same_line` (M9), `test_rv_perf_f9_b19_stale_frames_are_removed_before_t2_renders` (M17), `test_rv_perf_f9_b16_t3_dataset_comes_from_the_golden_generator` (M18), `test_rv_perf_f9_b17_no_node_fallback_reads_code_only` (M20); `test_ac_perf_b21_reset_refuses_when_a_task_is_missing_from_the_snapshot` now asserts the t1 edit is kept | tests added. Reviewer's `tools/mutate.py` on a git-free copy: M9, M17, M18 and M20 all **KILLED**. The first M17 test survived because the task's `render_pipeline.py` deletes old frames itself. The test now removes that cleanup from the edited pipeline (as an agent's edit could), so only the grader's `rmtree` is left. |
| F10 low: flaky `test_bench_guard_interleaved_and_speedup_ci_gate` in the run-1 ledger | none (locked test, unchanged) | recorded: in run 1, iteration 1 failed only `py315_test_probes` and iteration 2 passed with the same diff fingerprint. The likely cause is the timing-based `--min-speedup-ci 1.05` gate in the locked `test_probes.py`. Every `test_probes.py` run in run 2 passed (4 full runs on 3.15/3.10). Not changed: it is a locked baseline test and must not be weakened. |

### Existing tests changed (not weakened silently)

- `test_ac_perf_b7_non_cuda_event_does_not_hide_gpu_timing`: the case `proc.synchronize()` (added in run 1, not in the
  spec) moved from "keeps GPU-BENCH-01" to "counts as a sync". This is the direct result of the F4 decision ("accept any
  `.synchronize()` call"). Possible false negative: a non-CUDA object with a `synchronize()` method now clears the rule.
  The spec's AC-perf-B7 cases (threading/asyncio/multiprocessing `Event`) still keep the finding.
- `test_ac_perf_b17_comment_stripper_keeps_code_and_line_numbers` (skill) and
  `test_ac_perf_b17_grader_comment_stripper_keeps_code_and_line_numbers` (grader): `strip("/* open")` now returns
  `"/* open"` (kept) instead of blanks. This follows the "when unsure, keep the text" rule. It also means a misread
  `/*` can no longer blank a file to its end.
- `test_ac_perf_b21_reset_refuses_when_a_task_is_missing_from_the_snapshot`: strengthened (asserts the t1 edit survives).

## Other checks

- **Baseline scoreboard:** `grade_suite.py --all` on a scratch copy is unchanged, both after F1/F3-F10 and again after
  F2: 0/6 tasks, 3/28 checks, identical per-check results and non-timing metrics on all six tasks, no notes. The
  comparison was against a copy of the run-1 tree (the clean-room `work_perf` copy).
- **Real-world tokenizer check:** old and new stripper on the 1,134 `.js/.mjs/.cjs/.ts` files under
  `C:/Program Files/nodejs/node_modules`.
  - 39 files differ. The new stripper never changes length or line count.
  - Where the new one blanks more (5 files), it blanks real comments: comments inside `${...}`, and comments the old
    stripper missed after it got stuck in a template.
  - Where it keeps more (34 files), the cause is regex literals with `\/`. Example: npm's own `tar/dist/*/pack.js`
    line `p.replace(/\/*$/, '/')`. The old code blanked about 38,000 characters of `corepack.cjs` and the rest of
    `tar` and `glob` min.js after a regex like that.
- **Copies:** `skills/perf-debug-engineering/{SKILL.md,scripts,references}` == `.claude/skills/perf-debug-engineering/...`.
- **Line endings:** my first scripted edits went through `Path.write_text`, which wrote CRLF on Windows. All touched
  files are back to LF (index and worktree are LF; `git ls-files --eol` shows no `w/crlf`). The installed static gate's
  `crlf_shebang` check caught it.
- **F2 scope:** `run_module_snippet` and `grade_t1` changed for F2. Before F2 was decided, the grader diff touched only
  the tokenizer (checked by diffing against the run-1 copy).

## Gates

All commands run from `C:/Users/ckstn/gemini-skills/perf-debug-engineering`; `python` = Python 3.15, 3.10 =
`C:/Users/ckstn/AppData/Roaming/uv/python/cpython-3.10-windows-x86_64-none/python.exe`.

| Gate | Command | Result |
| :--- | :--- | :--- |
| Static gate | `python -X utf8 -B ~/.claude/skills/sandbox-build-verify-loop/scripts/run_static_gates.py --strict-security` on the 10 changed `.py` files (both skill copies of `leak_pattern_scan.py`, `bench_guard.py`, `visual_quality_probe.py`, `test_audit_regressions.py`; `grade_suite.py`; `tests/test_perf_debug_bench.py`) | `[PASS] Checked 10 file(s) across 10 target(s) with 0 errors.` (final run, after all edits) |
| CI: copy sync | `for p in SKILL.md scripts references; do git diff --no-index --exit-code ...; done` | rc 0 (3.15 and 3.10 runs) |
| CI: golden sync | `find` + `git diff --no-index` over `_golden_baseline` | rc 0 |
| CI: probe tests | `python -X utf8 -B skills/perf-debug-engineering/scripts/test_probes.py` | 7 OK (3.15), 7 OK (3.10) |
| CI: audit tests | `python -X utf8 -B skills/perf-debug-engineering/scripts/test_audit_regressions.py` | 27 OK (3.15), 27 OK (3.10) |
| CI: grader/reset tests | `python -X utf8 -B tests/test_perf_debug_bench.py` | 24 OK (3.15), 24 OK (3.10) |
| CI: self-scan | `python -X utf8 -B skills/perf-debug-engineering/scripts/leak_pattern_scan.py --fail-on-high skills/perf-debug-engineering/scripts` | files=5, findings=0, rc 0 (both versions) |
| loop_guard | installed `loop_guard.py`, `new-run` then `record` per full run | run 2 iter 1: VERIFIED_PASS (13/13 checks, 14 files); iter 2 (after F2 and the mutant-driven test cases): VERIFIED_PASS (13/13 checks, 15 files), no regressions, no tampered tests; warning: diff touches >= 7 files (two skill copies, grader, tests, docs) |

Mutant smoke: installed `mutant_smoke.py --root <git-free copy> --source <script> --extended-operators --max-mutants 30
--timeout 600|900 --json`, test command `python -X utf8 -B -m unittest discover -f -s <dir> -p test_*.py -k <filters>`
(stops at the first failure).

| Script | Sites | Tested | Killed | Survivors in code changed in run 2 | Reason / action |
| :--- | ---: | ---: | ---: | :--- | :--- |
| `leak_pattern_scan.py` | 270 | 30 | 14 (+1 TIMEOUT) | #9 template escape `i + 2` -> `i + 1`; #56 string close `j + 1` -> `j + 2`; #74 regex escape `j + 1` -> `j - 1`; #83 `in_class = True` -> False | test cases added to `test_rv_perf_f1_f8_tokenizer...` (escaped backtick in a template, comment right after a string, quote after `/` in a regex class, backslash before a line break); re-applied by hand: all 4 **KILLED** |
| | | | | #28 TIMEOUT (`end < 0` -> `< -1` for a `//` at end of file) | detected: the scan hangs and the test times out |
| | | | | #93 `end > 0` -> `>= 0`; #102 word scan `i + 1` -> `i + 0` | equivalent: `end` is -1 or >= i + 2, never 0; the word scan starting at `i` reads the same characters |
| `visual_quality_probe.py` | 316 | 30 | 16 | #79 natural-key text tag `1` -> `0` | equivalent: text and number parts sit at fixed even/odd positions, so the tag never decides the order |
| `bench_guard.py` | 189 | 30 | 7 | #52 `taskkill` timeout 10 -> 11 | tuning constant |
| | | | | #58 `elapsed_ms` `-` -> `+` | carried over unchanged from run 1; only the timing-flaky `test_bench_guard_interleaved_and_speedup_ci_gate` checks speedups, and it is excluded from the smoke as in run 1 |
| `grade_suite.py` (with F2) | 330 | 30 | 11 | #17 tokenizer `regex_ok = True` -> False | equivalent: `line_start` is True at the start of the text |
| | | | | #39, #95 (tokenizer) | killed by the scanner copy's tokenizer tests (applied by hand) |
| | | | | #106 (tokenizer) | hangs on any regex: detected |
| | | | | #84 regex scan `j < n` -> `<= n` | new case `"y = /ab"` (unclosed regex at end of file) added; then **KILLED** |
| | | | | #173 F2 "no JSON result line" rc `1` -> `2` | equivalent: callers only test `rc != 0`; 2 is not one of the note codes |

The grader's tokenizer copy is also pinned by `test_rv_perf_f1_grader_and_scanner_use_the_same_tokenizer`. That test is
left out of the grader smoke command: `mutant_smoke` rewrites the whole file (`ast.unparse`), so it "kills" every
mutant (a first run gave a misleading 30/30). The other grader survivors are in lines run 2 did not touch (T3/T5/T6
thresholds, scanner error defaults, the golden-missing exit code), as in run 1. The F2 code itself had no survivors
among the sampled sites.

## Open items

- **F2 residual (documented, by design):** code running inside the oracle process after the import can read the token
  from memory, monkeypatch the oracle or cache results. The grader is not a sandbox; README section 4 says to review
  the diff.
- **F4 trade-off:** any `.synchronize()` call clears GPU-BENCH-01, including non-CUDA objects (see the changed B7 case).
- **F6 on POSIX:** unchanged. A timeout kills only the direct child, so a shell script whose child holds the pipes can
  still hold `bench_guard` until it exits. Not fixed because the decision named Windows, and there is no POSIX host here
  to test a process-group kill. The docs say "On Windows `--timeout` kills the whole process tree". The F6 test is
  Windows-only.
- **F5 on POSIX:** unchanged (already `shlex` POSIX).
- Not run: the GitHub CI matrix (Linux/macOS); all CI steps were run locally on Windows with 3.15 and 3.10.
- Nothing committed, pushed or switched.
