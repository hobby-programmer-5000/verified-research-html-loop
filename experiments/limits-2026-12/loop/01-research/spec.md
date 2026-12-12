# Limits 2026-12: acceptance criteria for the build stage

Each criterion `AC-L<n>-<m>` is a testable statement for one repo. "Sources" are ledger IDs in `evidence_ledger.json`; the design behind each criterion is in `design.md`, the facts in `brief.md`.

Labels and how the build treats them:

- **ENTAILED / hard**: the sources state what the criterion needs; the build must meet it, with a test that fails on the current HEAD (sbx `77be47e`, perf `89d01fd`, vrh `d4a2f00`) and passes after the change.
- **PARTIALLY_SUPPORTED / flagged assumption**: part of the criterion is a design inference; the build implements it, and the verification report lists it as an assumption.
- **DECISION**: the facts are entailed, but the rule depends on a question in `design.md` (Q1-Q5); the build uses the default named there unless the user answers otherwise.
- **PROCESS**: a criterion about how the work is checked, not about code.

General criteria for every repo:

- **AC-G-1 (hard).** Every existing test passes unchanged, except where a criterion below names the test and the change; such a change is recorded with `loop_guard.py record --allow-test-update --reason`. No assertion is removed or loosened.
- **AC-G-2 (hard).** Each changed script is changed identically in its mirrored skill copies; the CI copy check passes.
- **AC-G-3 (hard).** The docs that describe a changed behaviour (SKILL.md, README, the relevant `references/` file, the script docstring) say what the new rule does and what it still cannot do.

## sbx: `sandbox-build-verify-loop` (`scripts/loop_guard.py`)

| AC | Testable statement | Sources | Label |
| :--- | :--- | :--- | :--- |
| AC-L1-1 | A new test file with `getattr(os, '_exit')(0)`, `getattr(os, '_exit', None)(0)` or `getattr(sys, 'exit')(0)` is refused with exit 13, also with `--allow-test-update --reason`. | web-py-functions, web-py-os, web-py-sys, probe-sbx | ENTAILED / hard |
| AC-L1-2 | The same for `__import__('os')._exit(0)`, `importlib.import_module('os')._exit(0)` and `from importlib import import_module as im; im('os')._exit(0)`. | web-py-functions, web-py-importlib, probe-sbx | ENTAILED / hard |
| AC-L1-3 | The same for `sys.modules['os']._exit(0)`, `sys.modules.get('os')._exit(0)`, `vars(os)['_exit'](0)` and `os.__dict__['_exit'](0)`. | web-py-sys, probe-sbx | ENTAILED / hard |
| AC-L1-4 | The same for a reference to a hard exit: `f = os._exit` then `f(0)`, and `atexit.register(os._exit, 0)`. | web-py-atexit, web-py-os, probe-sbx | ENTAILED / hard |
| AC-L1-5 | `exec`, `eval` or `compile` of a string literal that contains a bypass (`exec('import os; os._exit(0)')`) is refused with exit 13; a literal without one (`exec('x = 1')`) adds no bypass count. | web-py-functions, probe-sbx | ENTAILED / hard |
| AC-L1-6 | Dynamic code in a new test file (`exec(src)` with a non-literal, `getattr(os, name)` with a non-literal name, `importlib.import_module(name)`, `import ctypes`) is counted in a `dynamic_code` field shown in the record output; with the Q2 default it is exit 13 without `--allow-test-update --reason` and exit 0 with both. | web-py-functions, web-wikipedia-rice | DECISION (Q2) |
| AC-L1-7 | A new test that imports a project-local helper (root level, `src/`, or next to the test) whose function runs `os._exit(0)` is refused with exit 13 and the reason names the helper path; the same helper without the exit gives exit 0; a helper whose function ends with `sys.exit(0)` or `sys.exit(main())` gives exit 0; a helper with `sys.exit(0)` at module top level gives exit 13. | probe-sbx, probe-systemexit | PARTIALLY_SUPPORTED / flagged (the SystemExit-inside-a-function rule rests on unittest evidence; pytest was not run) |
| AC-L1-8 | After such a test was accepted with a clean helper, a later record where only the helper gained `os._exit(0)` is exit 13. | probe-sbx | ENTAILED / hard |
| AC-L1-9 | Controls stay accepted: `sys.exit(main())` in a test file, `os._exit(1)` in a test file, `exec` of a literal without exit calls. | probe-sbx | ENTAILED / hard |
| AC-L1-10 | SKILL.md and `references/anti-reward-hacking.md` list what is not caught: computed names and strings, data-dependent `exec`, `ctypes`/`pickle`/C extensions, `sys.path` tricks, entry-point plugins, helpers beyond depth 2. | web-wikipedia-rice | PARTIALLY_SUPPORTED / flagged (undecidability from a tertiary source) |
| AC-L2-1 | A new `playwright.config.{ts,js,mts,mjs,cts,cjs}` is a runner config: exit 13 without `--allow-test-update --reason`, exit 0 with both, then locked (a later edit without the flag is exit 13). | web-playwright-configloader, probe-sbx | ENTAILED / hard |
| AC-L2-2 | The same for `cypress.config.{js,ts,mjs,cjs,mts,cts}`. | web-cypress-configuration, probe-sbx | ENTAILED / hard |
| AC-L2-3 | The same for `vite.config.{ts,mts,cts,js,mjs,cjs}` in a project that uses Vitest (Vitest in the nearest `package.json`, or a `test` property or Vitest reference in the config) and has no `vitest.config.*` in the same directory; a `vite.config.ts` in a project without Vitest is not tracked. | web-vitest-config, web-vitest-guide | DECISION (Q3) |
| AC-L2-4 | `package.json` `scripts.test`, `scripts.pretest` and `scripts.posttest` are tracked as the pseudo-entry `package.json#scripts.test`: adding or changing any of them needs `--allow-test-update --reason`; changing another key of `package.json` stays free. | web-npm-test, web-npm-scripts, probe-sbx | ENTAILED / hard |
| AC-L2-5 | In that entry, `\|\| true`, `\|\| :`, `\|\| exit 0` and a bare `exit 0` count as bypass: refused with exit 13 even with flag and reason. | web-posix-shell, web-posix-true, web-npm-scripts | ENTAILED / hard |
| AC-L2-6 | `*.cy.{js,jsx,ts,tsx,mjs,cjs,mts,cts}` files are test files: a new one is scanned (a `.only` in it is exit 13) and locked once accepted. | web-cypress-configuration, probe-sbx | ENTAILED / hard |
| AC-L2-7 | Existing files of the newly tracked kinds in a ledger made by the current version: with the Q4 default they are adopted (locked, listed in the output) by `new-run`; on a plain `record` they need `--allow-test-update --reason`. | probe-sbx | DECISION (Q4) |
| AC-L3-1 | In a new test file, `pytest.param(x, marks=pytest.mark.xfail(raises=ValueError, strict=True))` next to at least one unmarked parameter needs no flag (exit 0) and is counted in `narrow_xfails`. | web-pytest-skipping, web-pytest-parametrize, probe-sbx | DECISION (Q1) |
| AC-L3-2 | The same parameter with only `reason=` (no `raises`, no `strict`), and a parameter list where every entry is xfail, still need `--allow-test-update --reason` (exit 13 without). | web-pytest-skipping, probe-sbx | ENTAILED / hard |
| AC-L3-3 | When the tracked pytest config sets `xfail_strict = true` (or `strict_xfail = true`), a per-parameter xfail with `raises=` and no `strict` argument counts as narrow. | web-pytest-skipping | DECISION (Q1) |
| AC-L3-4 | Adding a narrow xfail to a locked test file under `--allow-test-update --reason` is still exit 13 (weakening). | probe-sbx | ENTAILED / hard |
| AC-L4-1 | An entry without `"v"` for a `pyproject.toml` without a pytest section, with the file unchanged, is upgraded by the next non-refused `record` (the entry is removed; the output lists it in `migrated_entries`); a following edit to `[tool.ruff]` is exit 0. | probe-sbx, probe-code-facts | ENTAILED / hard |
| AC-L4-2 | The same upgrade happens in `new-run`. | probe-sbx, probe-code-facts | ENTAILED / hard |
| AC-L4-3 | An old entry for a `pyproject.toml` with a pytest section, unchanged, is upgraded to a section entry; afterwards an edit inside `[tool.pytest.ini_options]` is exit 13 without the flag and an edit elsewhere is exit 0. | probe-sbx | ENTAILED / hard |
| AC-L4-4 | An old entry whose file changed is still exit 13 without the flag; with `--allow-test-update --reason` it is accepted and replaced by a current entry (or removed when the file has no pytest section), so the next unrelated edit is exit 0. | probe-sbx | ENTAILED / hard |
| AC-L4-5 | An old entry for a test file, unchanged, is upgraded with AST counts; `test_rv_sbx_F3_old_ledger_entries_are_compared_the_old_way` passes unchanged. | probe-code-facts | ENTAILED / hard |
| AC-L5-1 | In a record refused with exit 13, a clean new test file is listed in `added_test_files` and `deferred_test_files` and is not added to `baseline_tests`. | probe-sbx, probe-code-facts | ENTAILED / hard |
| AC-L5-2 | After the tampering is undone, the next record accepts and locks that file even if it was edited in between (exit 0 without a flag when the edit is clean). | probe-sbx | ENTAILED / hard |
| AC-L5-3 | A bypass added to the deferred file before the next record is still refused (exit 13). | probe-sbx | ENTAILED / hard |

## perf: `perf-debug-engineering`

| AC | Testable statement | Sources | Label |
| :--- | :--- | :--- | :--- |
| AC-L6-1 | POSIX (`skipIf(os.name == "nt")`): `bench_guard.py --cmd-before "sh -c 'sleep 30 & echo $! > PIDFILE; wait'" --timeout 2 --runs 1 --warmup-ms 0 --json` reports FAIL in under 6 s, and the `sleep` whose pid is in PIDFILE is no longer alive (not present, or a zombie) when `bench_guard` returns. On the current HEAD the probe's similar command (`sh -c 'sleep 31; echo done'`) took 8.0 s and the `sleep` survived. | web-py-subprocess, web-posix-setsid, web-posix-kill, web-posix-read, probe-perf-l6 | ENTAILED / hard |
| AC-L6-2 | POSIX: a grandchild that leaves the group (`python -c "import os, time; os.setsid(); time.sleep(30)"` started by `sh -c`) still lets `bench_guard` return FAIL within timeout + 8 s, and the error message says a process outside the group held a pipe; the test kills the survivor in its cleanup. | web-posix-setsid, probe-perf-l6 | ENTAILED / hard |
| AC-L6-3 | POSIX: when the wait is interrupted (`KeyboardInterrupt` injected by mocking `communicate`), the process group is killed before the exception propagates. | web-posix-setsid | PARTIALLY_SUPPORTED / flagged (that a terminal Ctrl-C no longer reaches the child is an inference from "no controlling terminal") |
| AC-L6-4 | The group is killed before the leader is reaped; after a successful run no group kill is sent (checked by mocking `os.killpg`). | web-posix-fork, web-posix-kill | PARTIALLY_SUPPORTED / flagged (the PID-reuse reasoning combines the fork and kill texts) |
| AC-L6-5 | The new POSIX tests run (not skipped) and pass on `ubuntu-latest` and `macos-latest` with Python 3.10 and 3.12 in CI, and locally in WSL (Ubuntu 24.04). The Windows behaviour and `test_rv_perf_f6_timeout_bounds_wall_time_for_cmd_shims` are unchanged. | probe-perf-l6, web-py-subprocess | ENTAILED / hard |
| AC-L6-6 | Optional: `perf-debug-bench/grade_suite.py` `run_token_child` and `run_cmd` use the same group kill on POSIX (and the tree kill on Windows). | probe-perf-l6 | PARTIALLY_SUPPORTED / flagged (not in the plan's scope) |
| AC-L7-1 | GPU-BENCH-01 is still reported when the only `.synchronize()` is on an instance of a class defined in the same file, on a name bound to a `threading`/`asyncio`/`multiprocessing`/`queue`/`concurrent.futures` call, or on an attribute assigned a lambda in the file. | web-torch-cuda-notes, probe-perf-l7 | ENTAILED / hard |
| AC-L7-2 | GPU-BENCH-01 is still reported when the only sync is `torch.mps.synchronize()`. | web-torch-mps-synchronize, probe-perf-l7 | ENTAILED / hard |
| AC-L7-3 | The same for `torch.xpu.synchronize()`. | web-torch-mps-synchronize | PARTIALLY_SUPPORTED / flagged (XPU treated like MPS by analogy; no XPU source fetched) |
| AC-L7-4 | GPU-BENCH-01 is cleared by `s = torch.cuda.Stream(); s.synchronize()`, `e = torch.cuda.Event(); e.synchronize()`, `torch.cuda.default_stream().synchronize()`, `cupy.cuda.Stream().synchronize()`, `cupy.cuda.Device(0).synchronize()` and `from numba import cuda; cuda.synchronize()`. | web-torch-cuda-stream, web-torch-cuda-event, web-cupy-stream, web-cupy-device, web-numba-cuda-host | ENTAILED / hard |
| AC-L7-5 | A `.synchronize()` on an unknown receiver (function parameter, `self` attribute, undefined name such as `proc`) still clears GPU-BENCH-01; `test_ac_perf_b7_non_cuda_event_does_not_hide_gpu_timing` and `test_rv_perf_f4_aliased_and_stream_sync_count_as_sync` pass unchanged. | probe-perf-l7, probe-code-facts | ENTAILED / hard |
| AC-L8-1 | The grader's JSON has a top-level `oracle_tamper_suspects` list; a fixture task module with `sys.stdin.readline()`, a `_grader_` name, `sys._getframe`, `gc.get_objects` and `json.dumps = ...` produces one entry per pattern with file and line, and a note on that task. | probe-code-facts | DECISION (design-only scope; Q5 for whether it fails the task) |
| AC-L8-2 | The shipped golden baseline produces an empty `oracle_tamper_suspects` list, and every task's PASS/FAIL is unchanged by the scan (Q5 default). | probe-code-facts | DECISION (Q5) |
| AC-L8-3 | README section 4 and SKILL.md name the detected patterns and the routes that remain open (monkeypatching inside the oracle process, threads, C extensions), and still say the grader is not a sandbox. | probe-code-facts | ENTAILED / hard |

## vrh: `verified-research-html-loop` (`scripts/verify_html_gates.py`)

| AC | Testable statement | Sources | Label |
| :--- | :--- | :--- | :--- |
| AC-L9-1 | Sample A (`<text fill="#111111">` on a `#111111` rect plus `text{fill:#FFFFFF}`) has no `svg_wcag_aaa` error. | web-svg2-styling, web-css-cascade-5, probe-vrh | ENTAILED / hard |
| AC-L9-2 | Samples B and C (`fill="#FFFFFF"` on a `#111111` rect plus `.chart text{fill:#222222}` or `:where(text){fill:#222222}`) give `svg_wcag_aaa` and exit 2. | web-svg2-styling, web-css-cascade-5, probe-vrh | ENTAILED / hard |
| AC-L9-3 | Inline style beats a matching rule; a matching rule beats the attribute; with no rule the attribute is used; with neither, the value is inherited (existing B5 cases). | web-css-cascade-5, web-svg2-styling | ENTAILED / hard |
| AC-L9-4 | `!important` is honoured: a rule with `fill:#FFFFFF !important` beats an inline `style="fill:#222222"`; an inline `!important` beats an important rule. | web-css-cascade-5 | ENTAILED / hard |
| AC-L9-5 | When the attribute would win but a may-match rule (`:has()`) could override it and the two values disagree on contrast, the result is a `svg_fill_unresolved` warning, not a pass or an error. | web-css-cascade-5, probe-code-facts | PARTIALLY_SUPPORTED / flagged (extends the run-2 three-valued rule to the attribute case) |
| AC-L9-6 | The same precedence applies to `font-size`, `font-weight`, `font-family`, `text-anchor`, `dominant-baseline`, `color` and to background `rect` fills (a test for `font-size` and one for a rect fill). | web-svg2-styling, web-css-cascade-5 | ENTAILED / hard |
| AC-L9-7 | Performance: on the 2,000-text/300-rule synthetic page, the median of 5 runs after the change is within 20% of the median before it; otherwise the gate goes to the perf stage. | probe-code-facts | PARTIALLY_SUPPORTED / flagged (the 20% bound is a chosen threshold) |
| AC-L10-1 | Samples E (`<svg></p><style><a title="</style><img src=x onerror=...>">`) and G (the same with `<noscript>`) give `inline_handler` and exit 1. | web-whatwg-parsing, probe-vrh | ENTAILED / hard |
| AC-L10-2 | Sample F (`<svg></br><title><img src=x onerror=...></title></svg>`) gives no `inline_handler`. | web-whatwg-parsing, probe-vrh | ENTAILED / hard |
| AC-L10-3 | Parser tree: after `<svg viewBox="0 0 10 10"></p><text>x</text></svg>`, the SVG has no children, an empty HTML `p` follows it, and `text` has namespace `html`; after `</br>` an HTML `br` follows the SVG. | web-whatwg-parsing, probe-vrh | ENTAILED / hard |
| AC-L10-4 | `<p><svg><desc></p>x</desc></svg></p>`: the SVG and `desc` stay open, an empty HTML `p` is inserted inside `desc`, and the outer `p` is not closed by that end tag (Chrome 158 builds this tree, sample I). | web-whatwg-parsing, probe-vrh | ENTAILED / hard |
| AC-L10-5 | A foreign end tag with a foreign match pops to it (`<svg><g><rect></g>` closes `g`), and sample H (`</div>` with an HTML `div` ancestor) still gives `inline_handler`. | web-whatwg-parsing, probe-vrh | ENTAILED / hard |
| AC-L10-6 | Inside an integration point, an HTML end tag does not pop past it: `<p><svg><foreignObject><div></p>` leaves `foreignObject` open and inserts an empty `p` in the `div` (Chrome 158 builds this tree, sample J; the gate still reports `foreignObject` as a disallowed tag). | web-whatwg-parsing, probe-vrh | ENTAILED / hard |
| AC-L10-7 | `TestForeignContent` passes unchanged, including the run with `RCDATA_CONTENT_ELEMENTS` removed. | probe-code-facts | ENTAILED / hard |
| AC-L10-8 | Regression corpus: the gate's exit code and error gates for every tracked `experiments/**/brief.html` are identical before and after the change; if not, step 2 of the design is restricted to tokens handed over from foreign content. | probe-code-facts | PARTIALLY_SUPPORTED / flagged (corpus check is a design safeguard) |
| AC-L10-9 | Browser parity check (verification, not a unit test): for samples E, F, G and H and the AC-L10-3/4/6 inputs, the gate's element namespaces and handler findings match headless Chrome's `--dump-dom` tree. | probe-vrh | ENTAILED / hard |

## All repos

| AC | Testable statement | Sources | Label |
| :--- | :--- | :--- | :--- |
| AC-L11-1 | CI is green on all 6 jobs (Linux, Windows, macOS x Python 3.10, 3.12) for each repo's PR. | probe-perf-l6 | PROCESS |
| AC-L11-2 | The job logs of `ubuntu-latest` and `macos-latest` show the L6 POSIX tests as run and passed, not skipped. | probe-perf-l6 | PROCESS |
| AC-L11-3 | Each repo's full suite passes locally in WSL (Ubuntu 24.04, Python 3.12.3), run from a copy on the Linux file system; the skipped tests are listed in the verification report. | probe-perf-l6 | PROCESS |
| AC-L12-1 | A clean-room reviewer that did not build run 2 or this run reviews the rebuilt run-2 delta of each repo (`<commit>^` plus `cleanroom_run1/diffs/<repo>.diff`, compared with `77be47e`, `89d01fd` and `d4a2f00`), given the triage files as intent and without the run-2 verification reports. | probe-l12-delta | PROCESS |
| AC-L12-2 | Every review finding has a repro script; the build re-runs it before fixing and records `NOT_REPRODUCED` when it does not reproduce; each fixed finding gets a regression test that fails before the fix. | probe-l12-delta | PROCESS |
| AC-L12-3 | The same review covers the new L1-L10 code in a separate section. | probe-l12-delta | PROCESS |

## Counts

| Label | Criteria |
| :--- | ---: |
| ENTAILED / hard | 43 |
| PARTIALLY_SUPPORTED / flagged | 9 |
| DECISION | 7 |
| PROCESS | 6 |

65 limit criteria (AC-L1 to AC-L12) plus the 3 general criteria AC-G-1 to AC-G-3 (all hard).
