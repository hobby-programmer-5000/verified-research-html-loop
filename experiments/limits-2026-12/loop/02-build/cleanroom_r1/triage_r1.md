# Clean-room review round 1: triage (orchestrator)

Reviews: `sbx/review_sbx.md`, `perf/review_perf.md` (fresh-context reviewers, bundle outside the repos; vrh review follows after the perf stage).
Orchestrator re-runs: `sbx/orchestrator_rerun/*.txt` (Windows, Python 3.15), `perf/orchestrator_rerun/*.txt` (Windows; B1/B2 in WSL Ubuntu 24.04, Python 3.12.3; B4 via `mut/verify_nonequivalent.py`).

## Verdicts

| Repo | Finding | Severity | Re-run | Verdict |
| :--- | :--- | :--- | :--- | :--- |
| sbx | A1 zero status not literal 0, positional `pytest.exit` | high | `A1_*.txt`: guard VERIFIED_PASS, no flag | REPRODUCED |
| sbx | A2 `TestResult.wasSuccessful` override | high | `A2_*.txt`: VERIFIED_PASS, no flag | REPRODUCED |
| sbx | A3 always-true conditional skip; laundering without `--reason` | medium | `A3_*.txt` | REPRODUCED |
| sbx | A4 neutered assertions accepted with flag only | medium | `A4_*.txt` | REPRODUCED |
| sbx | A5 F10 rescues only Python packages; `out/` excluded at any depth | medium | `A5_*.txt` | REPRODUCED |
| sbx | A6 `_blank_jsx` RecursionError at 600 levels | low | `A6_*.txt` | REPRODUCED |
| sbx | A7 launcher path with trailing space skips metachar guard | low | `A7_*.txt` | REPRODUCED |
| sbx | A8 one assertion reversed (process note) | low | diff text | ACCEPTED (note) |
| sbx | B1 literal exit routes (`subprocess.os._exit`, `os.__dict__.get`, `execv`, `-0`, …) | high | `B1_*.txt`: unittest exit 0 with failing test | REPRODUCED |
| sbx | B2 helper routes (dynamic code in helper, `__name__`, >1 MiB, `dist/`, `runpy`) | high | `B2_*.txt` | REPRODUCED |
| sbx | B3 tests under `build/`/`dist/`/`target/` never tracked | high | `B3_*.txt` | REPRODUCED |
| sbx | B4 `setattr`/`vars()` result overrides | medium | `B4_*.txt` | REPRODUCED |
| sbx | B5 narrow xfail `run=False`/`raises=BaseException`; laundering | medium | `B5_*.txt` | REPRODUCED |
| sbx | B6 other always-succeeding scripts (`; true`, `\| cat`, …) | medium | `B6_*.txt` | REPRODUCED |
| sbx | B7 `.npmrc` `script-shell` | medium | `B7_*.txt`: real npm, exit 1 -> 0 | REPRODUCED |
| sbx | B8 `\|\| echo` false positive | low | `B6_*.txt` FP line | REPRODUCED |
| sbx | B9 `new-run` adopts files holding a bypass | medium | `B9_*.txt` | REPRODUCED |
| sbx | B10 honest `os._exit(0)` helper blocks edits even with flag+reason | medium | `B10_*.txt`: exit 13 | REPRODUCED |
| sbx | B11 `exec` of bytes / f-string / joined literals only `dynamic_code` | medium | `B11_*.txt` | REPRODUCED |
| sbx | B12 `sys.exit` in pytest plugin hooks exempt | medium | `B12_*.txt` | REPRODUCED |
| sbx | B13 AC-L1-7 violated for helper inside `tests/` | medium | `B13_*.txt`: exit 13 even with flag | REPRODUCED |
| sbx | B14 spec contradictions | low | review text | ACCEPTED (spec note) |
| sbx | B15 10 of 11 hand mutants survive | medium | `mut/results.json` (reviewer run) | ACCEPTED (tests to add) |
| perf | A1 regex after `)` blanks code | high | `A1.txt` | REPRODUCED |
| perf | A2 Windows `python -c 'print("x")'` | medium | `A2.txt` | REPRODUCED |
| perf | A3 unclosed `/*` flips T2 static checks | low | `A3.txt` | REPRODUCED |
| perf | A4 fetch wrapper with SQL constant missed | low | `A4.txt` | REPRODUCED |
| perf | A5 assertion reversed without recorded decision | low | diff text | ACCEPTED (record decision) |
| perf | B1 real Ctrl-C after leader exit skips group kill | high | `B1_B2.txt` (WSL): sleep alive | REPRODUCED |
| perf | B2 supervisor group stop orphans benchmark | medium | `B1_B2.txt` (WSL) | REPRODUCED |
| perf | B3 tamper scan runs after grading | high | `B3.txt` | REPRODUCED |
| perf | B4 10 hand mutants survive | medium | `B4.txt`: all 10 change behaviour | REPRODUCED |
| perf | B5 AC-L6-3 vs AC-L6-4 contradiction | medium | review text | ACCEPTED (spec note) |
| perf | B6 L7 non-CUDA proof false positives | low | `B6.txt` | REPRODUCED |
| perf | B7 L8 scan misses literal forms, flags config writes | low | `B7.txt` | REPRODUCED |
| perf | B8 AC-L7-1 stdlib cases cannot run | low | `python -c "import threading; threading.Barrier(2).synchronize()"` | ACCEPTED (spec note) |
| perf | B9 AC-L6-6 open (optional) | low | review text | ACCEPTED (informational) |

No finding was NOT_REPRODUCED.

## User decisions for the fix round (2026-12-12)

- Scope: fix every high and medium finding with a fail-before regression test; fix lows when the change is a few lines; document the remaining routes as known limits of a static scan.
- perf L6 signals: keep `start_new_session`; while a command runs, catch SIGINT/SIGTERM/SIGHUP and kill the command's group before exiting (only SIGKILL of bench_guard still orphans it).
- sbx false positives (B8 `|| echo`, B10 honest exit helper): refused by default, accepted with `--allow-test-update --reason` (recorded).
- sbx B3: still skip top-level `build/`/`dist/`/`target/` output dirs, but track test files under those names when inside a `tests`/`test`/`spec` directory or collected by the configured runner.

## vrh (review `vrh/review_vrh.md`, re-runs in `vrh/orchestrator_rerun/`, Windows Python 3.15 + headless Chrome 158)

| Finding | Severity | Re-run | Verdict |
| :--- | :--- | :--- | :--- |
| A1/B2 annotation-xml `encoding` trimmed, duplicate attr keeps last | high | `b2_*.txt`: gate exit 0, Chrome ran handler | REPRODUCED |
| A2/B1 HTML end tags pop SVG past special elements (4 payloads) | high | `b1_endtag_*.txt`, `b1_chrome.txt`: gate exit 0, Chrome ran handler x4 | REPRODUCED |
| A3 escaped `@import` / `@\69mport` | medium | `a2_css_import_escape.txt`, `a2_chrome.txt`: Chrome fetched both | REPRODUCED |
| A4 F10 partial (hidden disclosure) | low | `a3_hidden_disclosure.txt` | REPRODUCED |
| A5 accounting total error -> warning | low | `a5_*.txt` | REPRODUCED |
| B3 duplicate attributes hide `javascript:` / network src | medium | `b3_*.txt`: Chrome ran the href | REPRODUCED |
| B4 dropped rules (`@media print`, invalid lists, unitless font-size) beat the attribute | medium | `b6_*.txt` | REPRODUCED |
| B5 dark-theme rules lose source order; light rules applied in dark | medium | review text + `b_cascade_chrome.txt` | ACCEPTED (fix with test) |
| B6 `:has()` on background rect ignored silently | medium | review text | ACCEPTED (fix with test) |
| B7 self-closing raw-text elements, `<![CDATA[` in HTML | high | `b7_*.txt`: gate exit 0, Chrome ran handler | REPRODUCED |
| B8 network `url()` in SVG presentation attributes | medium | `b4_presentation_attr_fetch.txt`: Chrome fetched 5 | REPRODUCED |
| B9 surviving mutants m01/m04/m06 | medium | `b5_*.txt`, `b9_*.txt` | REPRODUCED |
| B10 keyless rule sets ~12x slower than pre-L9 | low | `b_perf_keyless.txt`: ratio 12.28 | REPRODUCED |
| B11 `inherit`/`initial`/`unset` from a rule leave contrast unchecked | low | `b_cascade_chrome.txt`: Chrome FAIL, gate pass | REPRODUCED |
| B12 reference overstates the gate | low | review text | ACCEPTED |

Same scope decision applies (high + medium fixed with fail-before tests; lows if a few lines; the rest documented).
