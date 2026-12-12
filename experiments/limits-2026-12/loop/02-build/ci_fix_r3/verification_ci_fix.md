# Build run 3: CI fix for the raw-text list (vrh)

**Status: VERIFIED_PASS.** Back-edge perf → build, taken on 2026-12-13 after CI on vrh PR #6. This used the second and last back-edge of the run's budget.

## What CI showed

| Job | CPython | Result |
| :--- | :--- | :--- |
| ubuntu-latest | 3.12.16, 3.10 | pass |
| windows-latest | 3.12.10, 3.10.11 | fail |
| macos-latest | 3.12.10, 3.10 | fail |

On Windows and macOS, `test_cr1_b7_selfclosing_raw_text_elements_start_raw_text` failed for `<xmp/>`, `<noembed/>` and `<noframes/>` (3 failures, 188 tests). setup-python installs the python.org builds there (`Successfully set up CPython (3.12.10)` in the job log). Their `html.parser.HTMLParser.CDATA_CONTENT_ELEMENTS` is `('script', 'style')`. Newer patch releases add `xmp`, `iframe`, `noembed` and `noframes`; that covers ubuntu 3.12.16, local 3.15.0 and local uv 3.10.21. The gate built its list from the stdlib (`tuple(html.parser.HTMLParser.CDATA_CONTENT_ELEMENTS) + ("noscript",)`).

## Cause, measured

`old_parser_run.py` runs unittest with that attribute set to `('script', 'style')`. It reproduces the CI failure on Python 3.15: `fail_before_old_parser.txt` shows the same 3 failures.

The gap is wider than the failing test. A gate that imports the list from an old parser reads markup inside `<xmp>`, `<iframe>`, `<noembed>` and `<noframes>` as elements, in both the plain and the self-closing form. So `<xmp><a title="</xmp><img src=x onerror=...>">` passes the gate, while a browser ends the raw text at `</xmp>` and runs the handler. The probe hit 8 of 12 such cases before the fix and 0 after. The same old parser also flags inert text inside those elements.

## Fix

`_ReportHTMLParser.CDATA_CONTENT_ELEMENTS` is now the fixed tuple `("script", "style", "xmp", "iframe", "noembed", "noframes", "noscript")` in both copies of `verify_html_gates.py`. That is the browser's list with scripting enabled, and the same set the new stdlib list gives plus `noscript`. On a current Python the gate's behavior is unchanged: 1505 HTML files on disk, 0 verdicts differ.

## Test

New file `tests/test_ci_parser_versions.py` (3 tests). Each test loads a fresh copy of the gate while `html.parser` lists only `script` and `style`, so the old-release case is checked on any Python:

- the raw-text list does not come from the stdlib;
- a handler after `</tag>` inside an attribute is found, for `xmp`, `iframe`, `noembed`, `noframes`, `noscript` and `style`, plain and self-closing;
- markup inside `xmp`, `noembed` and `noframes` stays inert.

Against the gate before the fix (`gate_before_ci_fix.py`): 12 failures (`newtests_before_fix.txt`). After: 3 tests OK (`newtests_after_fix.txt`). No existing test changed.

## Gates (`../../03-perf/regression_run3.log`, `OVERALL_FAIL_FLAG=0`)

| Gate | Result |
| :--- | :--- |
| Static gate `--strict-security` | 6 files, 0 errors |
| Full suite, Python 3.15 / 3.10 | 191 OK / 191 OK |
| Full suite, Python 3.15, old-parser raw-text list | 191 OK |
| Copies, docs gate | 4 of 4 identical; docs gate exit 0 |
| Verdicts, before vs after the fix | tracked 7 files, 0 differ; disk 1505 files, 0 differ |
| Chrome parity | 28, 67 and 5 cases, 0 mismatches each |

## loop_guard (`../loop_guard_vrh.json`, run 4)

- First attempt at iteration 3: exit 4 (`UNKNOWN_RETIRE`, nothing written; `loop_guard_iter3_rejected_exit4.log`). I had named the two A/B checks both as passed and as retired.
- Iteration 3 (`loop_guard_iter3.log`): VERIFIED_PASS. No regressions, no missing checks, no tampered tests. Added test file: `tests/test_ci_parser_versions.py`. The A/B checks are retired here because the build stage does not run them; the perf stage records them again on this code.
- Warning: diff scope 3 files / 96 lines, against the recommended cap of 2 files / 100 lines. The third file is the identical `.claude` copy of the gate.
