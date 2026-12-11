# Build verification: `perf-debug-engineering` (repo-short `perf`)

Repo: `C:/Users/ckstn/gemini-skills/perf-debug-engineering` (working tree only; nothing committed, pushed or switched).
Ledger: `loop/02-build/loop_guard_perf.json` (installed `loop_guard.py`, `init` before the first change).

## Terminal status

**VERIFIED_PASS** (loop_guard iteration 2 decision `VERIFIED_PASS`, exit 0; iteration 1 was `CONTINUE` because of one
timing-flaky pre-existing test, see Open items).

- Bugs: 21 of 21 reproduced and fixed, 0 NOT_REPRODUCED.
- Doc claims: 20 corrected; 6 UNVERIFIED claims left as they are (C-4, M-3..M-7).
- Tests: 7 before (`test_probes.py`), 41 after (7 + 18 in `test_audit_regressions.py` + 16 in
  `tests/test_perf_debug_bench.py`). All pass on Python 3.15 and 3.10.

## Bugs (21): all reproduced on the unmodified code, all fixed

Each repro under `loop/01-research/probes/bugs_perf/` was re-run first against a copy of the current repo (all 21
showed the defect; outputs kept in the scratch run), then again after the fix. Every regression test below was run
before the fix and failed (the first 16 skill tests: 16/16 failed; the first 11 grader/reset tests: 10 failed plus
1 error), then passed after it. Seven more tests were added after the fixes to kill mutant-smoke survivors in the
changed code (marked *mutant* below); they pin the fixed behavior and were not run against the old code.
Skill tests: `skills/perf-debug-engineering/scripts/test_audit_regressions.py` (copy in `.claude/skills/...`).
Grader/reset tests: `tests/test_perf_debug_bench.py` (new CI step). Test names carry the AC id.

| AC | Test | Result | After-fix repro |
| :--- | :--- | :--- | :--- |
| AC-perf-B1 | `test_ac_perf_b1_failing_or_hanging_command_gives_fail_report` | fixed: failing/hanging/unstartable before or after command -> status FAIL, JSON emitted, exit 1 (`after command failed: Command failed (exit=3)`, `timed out after 1 s`) | JSON on stdout, no traceback |
| AC-perf-B2 | `test_ac_perf_b2_path_shim_runs_like_from_a_shell` | fixed: on Windows the first token is resolved with `shutil.which` (PATHEXT), so `.cmd`/`.bat` shims start | `npm --version` -> rc 0 |
| AC-perf-B3 | `test_ac_perf_b3_child_receives_shell_argv`, `..._program_token_split_and_posix_argv` (*mutant*) | fixed: Windows passes the command line unchanged to CreateProcess (only the program token is replaced/resolved); POSIX keeps `shlex` POSIX rules | child argv `['--label=two words']`, `['say "hi"']`, same as the shell (repro's internal `_parse_cmd_argv` hook no longer exists; checked through the CLI) |
| AC-perf-B4 | `test_ac_perf_b4_project_under_skip_named_ancestor_is_scanned` | fixed: SKIP_DIRS tested on the path relative to the target | build/ and target/ projects: files_scanned=1 |
| AC-perf-B5 | `test_ac_perf_b5_query_as_loop_iterable_and_nested_loops` | fixed: loop iterable / else-branch not per-row; only the innermost loop reported | single_query: 0, nested: 1 (@3) |
| AC-perf-B6 | `test_ac_perf_b6_comprehensions_and_while_loops` | fixed: while bodies and list/set/dict/generator comprehensions are loop scopes | comp.py and while_loop.py reported |
| AC-perf-B7 | `test_ac_perf_b7_non_cuda_event_does_not_hide_gpu_timing` | fixed: Event/synchronize count only on a `cuda` attribute/call chain or names imported from `torch.cuda` | thread-Event file keeps GPU-BENCH-01 |
| AC-perf-B8 | `test_ac_perf_b8_rust_audio_callback_hazards` | fixed: `println!`/`format!`/`vec!`, `Vec::with_capacity`, `Box::new`, `String::from`, `.lock()` added (`Vec::new` left out: it does not allocate) | dsp.rs -> AUDIO-RT-01 |
| AC-perf-B9 | `test_ac_perf_b9_named_three_imports_are_counted` | fixed: `THREE.` prefix optional when the file imports from `'three'` (ESM, `require`, dynamic import) | named.js -> WEBGL-LEAK-01 |
| AC-perf-B10 | `test_ac_perf_b10_nul_bytes_and_utf16_files_do_not_abort_the_scan` | fixed: `ValueError` caught, UTF-16 BOM decoded, unparsed files listed in `unparsed_files` / `[SKIP]` line | py3.10 rc 0 with JSON |
| AC-perf-B11 | `test_ac_perf_b11_cjs_files_get_the_js_rules` | fixed: one `JS_EXTS` set incl. `.cjs` | layout.cjs -> WEB-FSL-01 |
| AC-perf-B12 | `test_ac_perf_b12_braceless_loop_window_is_the_loop_body_only` | fixed: loop window = header + braced body, or the single statement of a brace-less loop; `forEach` = the call's parentheses | after_loop.js -> no finding |
| AC-perf-B13 | `test_ac_perf_b13_unpadded_frame_numbers_sort_numerically` | fixed: natural sort key | unpadded: d2 0.0 PASS |
| AC-perf-B14 | `test_ac_perf_b14_unmeasurable_d2_fails_when_threshold_set` | fixed: `--crop-size < 3` -> exit 2; threshold set but d2 not measurable -> FAIL with reason | crop 0 -> exit 2; 2 frames -> FAIL |
| AC-perf-B15 | `test_ac_perf_b15_out_dir_saves_pnm_crops_or_warns` | fixed: with Pillow, PGM/PPM opened for crops (9 saved); without Pillow a `warnings` entry | 9 crops saved (Pillow 13) |
| AC-perf-B16 | `test_ac_perf_b16_edited_t1_oracle_is_not_trusted`, `..._genuine_t1_fix_still_passes`, `..._t4_printed_sql_lines_are_not_trusted`, `..._t5_t6_oracles_come_from_the_golden_copy`, `..._missing_golden_baseline_stops_the_grader` | fixed: oracles run from `_golden_baseline/` (T1 golden `repro_check.py` next to a copy of the task code; T4 SQL hashed/timed/explained by the grader with golden `build_db`/`explain_plan`; T5 golden `verify_harness`; T6 golden `check_media_pipeline`; T3/T5 datasets from golden generators); `compare_digest` checked on the AST; grader exits 2 without `_golden_baseline/`. Positive controls: a genuine T1 ledger fix and a genuine T4 covering-index fix still PASS. Trust boundary written in `perf-debug-bench/README.md` section 4 | t1 fake oracle: FAIL 0/5; t4 fake print: both SQL checks False |
| AC-perf-B17 | `test_ac_perf_b17_comment_only_edit_changes_no_t2_check`, `..._t6_check` (grader), `test_ac_perf_b17_js_comments_do_not_change_findings` (scanner), `test_ac_perf_b17_comment_stripper_keeps_code_and_line_numbers` and `test_ac_perf_b17_grader_comment_stripper_keeps_code_and_line_numbers` (*mutant*) | fixed: `//` and `/* */` comments blanked (strings kept) before T2/T6/T4-fallback checks and in the scanner's JS rules | all 5 T2 checks unchanged, leak 1/2 unchanged |
| AC-perf-B18 | `test_ac_perf_b18_hanging_fixtures_fail_their_check_with_a_note`, `..._scanner_findings_and_noisy_modules_are_read`, `..._dashboard_probe_reads_a_finished_run` (*mutant*) | fixed: timeouts/start failures become a failed check plus a `notes` entry; timeouts are module constants | report produced, `dashboard.js runtime probe: timed out after 20 s` |
| AC-perf-B19 | `test_ac_perf_b19_unmeasurable_d2_fails_the_visual_check_only` | fixed: null d2 -> 999.0 | report produced, visual check False |
| AC-perf-B20 | `test_ac_perf_b20_non_ascii_folder_without_utf8_mode` | fixed: all children decoded as UTF-8 (`errors=replace`), `PYTHONIOENCODING=utf-8` for children | cp949 + `한글_폴더`: same scoreboard as ASCII dir |
| AC-perf-B21 | `test_ac_perf_b21_reset_refuses_without_golden_snapshot`, `..._reset_refuses_when_a_task_is_missing_from_the_snapshot`, `..._init_keeps_an_existing_snapshot_unless_forced` (*mutant*) | fixed: reset exits 2 and points to git / `--init`; `--init` unchanged | edit kept in task folder, no golden created |

Other code changes made with these fixes:
- `leak_pattern_scan.py` normalizes `\r\n` after decoding bytes (found by the Python 3.10 run of the existing
  `test_probes.py`: without it, CRLF files written on Windows stopped dedenting on 3.10). Covered by
  `test_leak_pattern_scan_detects_all_domains` on 3.10.
- GPU-PREC-01 message used the same `21.2%` claim as AC-perf-P-6; reworded to the corrected figure (23.6%, arXiv:2607.16241).
- T2 grading deletes stale `frames/` before running `render_pipeline.py`.
- Clean baseline scoreboard unchanged: `--all` before and after = 0/6 tasks, 3/28 checks, identical per-check results
  and non-timing metrics on all 6 tasks.

## Doc claims (20 corrected; 6 UNVERIFIED left as is)

| AC | File | Change |
| :--- | :--- | :--- |
| AC-perf-P-5 | `references/literature_frontiers_2026.md` | numbers attributed to AI CUDA Engineer's kernels re-tested in the EvoEngineer paper |
| AC-perf-P-6 | same | `23.6%` (21.2% only TF32) / `14.0%` (11.6% only hidden), "changes results" instead of "invalidate" |
| AC-perf-P-8 | same | "can bias LLM repair toward overly specific fixes" |
| AC-perf-P-15 | same | "Reported kernel speedups can come from benchmark loopholes and weak (FP32) baselines"; arXiv:2606.08590 dropped |
| AC-perf-P-16 | same | TF32 advice cited to arXiv:2607.16241; rest uncited |
| AC-perf-P-17 | same | functional equivalence not soft metrics (2605.17613); CBMC can accept incorrect optimizations (2608.14953) |
| AC-perf-P-18 | same | "response time per repair request" |
| AC-perf-P-20 | `references/03-systems-cpu-native.md` | `+8%` over profile-guided function reordering + LTO (BOLT, arXiv:1807.06735) |
| AC-perf-P-21 | `references/05-ai-ml-agentic.md` | FP8 "close to `1.2 PFLOPs/s`" |
| AC-perf-P-23 | same | AWQ `1.45x` / `1.85x` removed |
| AC-perf-P-24 | same | outliers ~100x larger than typical values |
| AC-perf-P-25 | same | `36.9x` throughput vs NVIDIA FasterTransformer at equal latency, GPT-3 175B |
| AC-perf-P-26 | same | `~60–80%` waste, `< 4%` dropped |
| AC-perf-P-30 | same | agents ~4x chat tokens, multi-agent ~15x (Anthropic) |
| AC-perf-S-6 | `references/02-graphics-3d-gpu.md` | Chrome quantizes to 100 us unless WebGPU Developer Features flag; `2^16 ns` dropped |
| AC-perf-S-10 | `references/04-web-db-distributed.md` | clamp `>= 4 ms` once nesting exceeds 5 levels |
| AC-perf-S-19 | `references/05-ai-ml-agentic.md` | 72 MB on RTX 4090, 96 MB on full AD102 |
| AC-perf-S-21 | `SKILL.md` guardrail 8 and `05-ai-ml-agentic.md` (TTL rule) | "prefix-cache TTL expiry (5 min default on Anthropic)" |
| AC-perf-S-25 | `references/02-graphics-3d-gpu.md` | `~-92%` vs vec3 position+normal float buffers |
| AC-perf-C-8 | `README.md` | "small (~30–90 line per file) synthetic fixtures" |

Left as is (UNVERIFIED, for the report): C-4 (59/60 papers), M-3 (24/24 routing), M-4 (Arm B 28/28), M-5 (T3 speedups),
M-6 (T4 SQL/p99), M-7 (T4 layout/listeners).

Docs updated because behavior changed: `perf-debug-bench/README.md` (reset refusal; new section 4 "What the Grader
Trusts"), `README.md` (bench_guard Windows shim note, new test files in the tree and test commands),
`reset_suite.py` / `grade_suite.py` / probe docstrings, `.github/workflows/ci.yml` (two new test steps).
`.claude/skills/perf-debug-engineering/` synced (SKILL.md, scripts/, references/ identical).

## Gates

All commands run from `C:/Users/ckstn/gemini-skills/perf-debug-engineering` with `python` = Python 3.15.

| Gate | Command | Result |
| :--- | :--- | :--- |
| Static gate | `python -X utf8 -B ~/.claude/skills/sandbox-build-verify-loop/scripts/run_static_gates.py --strict-security <12 changed .py/.yml files>` (both skill copies, grader, reset, both test files, ci.yml); re-run on the 3 test files after the last test edits | `[PASS] Checked 12 file(s) across 12 target(s) with 0 errors`; `[PASS] Checked 3 file(s) ... 0 errors` |
| CI: copy sync | `for p in SKILL.md scripts references; do git diff --no-index --exit-code ...; done` | rc 0 |
| CI: golden sync | `find` + `git diff --no-index` over `_golden_baseline` | rc 0 |
| CI: probe tests | `python -X utf8 -B skills/perf-debug-engineering/scripts/test_probes.py` | 7 OK (3.15), 7 OK (3.10) |
| CI: audit tests (new step) | `python -X utf8 -B skills/perf-debug-engineering/scripts/test_audit_regressions.py` | 18 OK (3.15), 18 OK (3.10) |
| CI: grader/reset tests (new step) | `python -X utf8 -B tests/test_perf_debug_bench.py` | 16 OK (3.15), 16 OK (3.10) |
| CI: self-scan | `python -X utf8 -B skills/perf-debug-engineering/scripts/leak_pattern_scan.py --fail-on-high skills/perf-debug-engineering/scripts` | files=5, findings=0, rc 0 (both versions) |
| Python 3.10 | the same five steps with `C:/Users/ckstn/AppData/Roaming/uv/python/cpython-3.10-windows-x86_64-none/python.exe` | all pass |
| loop_guard | installed `loop_guard.py`, ledger `loop/02-build/loop_guard_perf.json` (`init` before the first change) | iter 1: CONTINUE (flaky `test_bench_guard_interleaved_and_speedup_ci_gate`); iter 2: VERIFIED_PASS, no regressions, no tampered tests; warning: diff touches 16 files |

Mutant smoke: installed `mutant_smoke.py --root <repo> --source <script> --extended-operators --max-mutants 30 --json`,
test command `python -X utf8 -B -m unittest discover -f -s <dir> -p test_*.py -k <filters>` (stops at the first failure).
Final run after the added tests:

| Script | Sites | Tested | Killed | Survivors in changed code | Reason |
| :--- | ---: | ---: | ---: | :--- | :--- |
| `bench_guard.py` | 178 | 30 | 6 | #31 `s.split(None, 1)[0]` -> `split(None, 2)[0]` | equivalent: the first field is the same for any maxsplit >= 1 |
| `leak_pattern_scan.py` | 184 | 30 | 15 (was 12) | #6 `i + 1 < n` -> `i + 2 < n` | equivalent: only differs when a backslash is the second-to-last char; both paths copy the remaining chars unchanged |
| | | | | #50 `max_lines=40` -> 39 | window cap carried over from the old code (`i + 40`); a tuning limit, not new behavior |
| | | | | #57 `head_close < 0` -> `< 1` | equivalent: a found `)` is always after `for (`/`while (`, so `head_close >= 4` |
| | | | | #63 `head_close + 1` -> `+ 0` (forEach window) | equivalent: drops only the call's final `)`; no rule regex needs it |
| | | | | #76 `body_close + 1` -> `+ 2` | equivalent: adds one char after the closing `}`; no rule regex contains `}` or can match one char |
| `visual_quality_probe.py` | 310 | 30 | 16 (was 15) | #79 natural-key tag `0` -> `-1` | equivalent: digit parts still sort before text parts (tag 1) |
| `reset_suite.py` | 15 | 15 | 11 (was 8) | #0 `force=False` default -> True | equivalent: `main()` always passes `force=args.force` |
| | | | | #2 `mkdir(parents=True)` -> False | equivalent: the parent (`perf-debug-bench/`) always exists |
| `grade_suite.py` | 226 | 30 | 14 (was 7) | #58 `rc in (0, 1)` -> `(0, 2)` | equivalent here: the grader never passes `--fail-on-high`, so the scanner exits 0 or 2 (2 = usage error, empty stdout -> same error dict) |
| | | | | #151 error text `[:200]` -> `[:201]` | length of a diagnostic string only |

All other survivors sit in lines this change did not touch (statistics/rounding in `bench_guard.py`; ONNX/listener rules
in `leak_pattern_scan.py`; PNM decoding and Laplacian math in `visual_quality_probe.py`; T2/T3/T4/T5/T6 thresholds and
hash constants in `grade_suite.py`; reset's no-args exit code). The bench_guard run excludes
`test_bench_guard_interleaved_and_speedup_ci_gate` because it fails on this host's baseline without any mutant (see
Open items), which is why its kill rate is low: most of the statistics code is only exercised by that test.

## Open items

- `test_probes.py::test_bench_guard_interleaved_and_speedup_ci_gate` (pre-existing) is timing-flaky on this host:
  6 runs each, new code failed 1/6, original HEAD code failed 5/6. It passed in the final 3.15 and 3.10 runs. Not
  changed (no test weakening); it limits the bench_guard mutant run as described above.
- Some repro scripts no longer run cleanly after the fix because they relied on the old behavior: perf-B3 calls the
  removed `_parse_cmd_argv` (checked through the CLI instead), perf-B14 reads a `status` key that the new exit-2 usage
  error does not print, and perf-B18/B19/B21 now see refusals or notes instead of tracebacks.
- The grader's trust boundary has limits that are written down in `perf-debug-bench/README.md` section 4: task code is
  still run inside the oracle's process (code written to subvert the oracle, e.g. monkeypatching it, is not detected;
  review the diff), and the grader, reset script, probes and `_golden_baseline/` themselves are trusted (keep them out
  of the agent's reach; check `git status` before grading).
- `.claude/skills/perf-debug-engineering/LICENSE` exists but `skills/perf-debug-engineering/` has no LICENSE
  (pre-existing; the root LICENSE is identical). CI does not compare LICENSE for this repo; left unchanged.
- loop_guard warns that the diff touches 16 files (two skill copies, grader, reset, docs, CI); the scope is what the
  brief asked for, so it was not split.
- Nothing committed, pushed or switched; the working tree in `perf-debug-engineering` holds all changes.
