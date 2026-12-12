# Breaking the known limits (2026-12, draft plan)

Status: draft. Nothing has been built yet. The answers to the questions below can change this plan.

## The limits (source: the open items in loop/02-build/verification_*_run2.md of skill-audit-2026-12)

| ID | Repo | Limit | Code location |
|---|---|---|---|
| L1 | sbx | Bypass detection resolves aliases only within one file; `getattr(os, "_exit")`, a helper in another module and `exec` of a string are not caught | `scripts/loop_guard.py` (bypass AST scan) |
| L2 | sbx | `package.json` `scripts.test`, `vite.config.*` (vitest `test` block), `playwright.config.*` and `cypress.config.*` are not runner configs | `loop_guard.py:59-60` `RUNNER_CONFIG_NAMES/RX`, `:479` |
| L3 | sbx | A per-param `pytest.param(..., marks=xfail)` in a new file needs a flag and a reason (friction) | `loop_guard.py` skip/xfail classification |
| L4 | sbx | Old ledgers compare pyproject/setup.cfg/tox.ini by whole-file hash | `loop_guard.py` ledger migration |
| L5 | sbx | A record refused for tampering still locks clean new files | `loop_guard.py` record |
| L6 | perf | On POSIX a timeout kills only the direct child (no process group) | `bench_guard.py:137` `_kill_tree` |
| L7 | perf | Any `.synchronize()` clears GPU-BENCH-01, even on non-CUDA objects (false negative) | `leak_pattern_scan.py:407-460` |
| L8 | perf | Code running inside the grader's oracle process can read the token | `perf-debug-bench/grade_suite.py` (documented, by design) |
| L9 | vrh | An SVG presentation attribute outranks author CSS (in a browser, any CSS rule wins) | `verify_html_gates.py:1365-1399` |
| L10 | vrh | Breakout end tags (`</p>`, `</br>`) in foreign content are not modelled | `verify_html_gates.py:709`, `handle_endtag` |
| L11 | all | Only Windows was tested locally (CI covers Linux/macOS for the tests that exist) | - |
| L12 | all | The run-2 fixes did not get a second clean-room review | - |

## Pipeline (loop-engineering, a new run under experiments/limits-2026-12/)

1. **Research.** Use repomix to pack the code and docs for each limit, plus the specs that settle the right behaviour:
   - the WHATWG HTML parsing rules (L10), CSS/SVG presentation-attribute precedence (L9);
   - POSIX process groups (L6);
   - the CUDA/PyTorch sync APIs (L7);
   - config discovery in vitest, playwright and cypress (L2).

   Output: `spec.md`, where each limit becomes AC-n tests and every fact has a source.
2. **Design.** One design note per limit: approach, what stays unsolvable (e.g. L1 against arbitrary `exec`, L8 without a real sandbox), and how it is tested.
3. **Build.** Write the tests first, run them under loop_guard, then implement. Each repo gets its own branch and PR.
4. **Hardening.** A clean-room review covers the new code and also the run-2 fixes (L12). Reproduce every finding, fix it in a new run, and run CI on all 3 operating systems.
5. **Perf.** Skipped unless a fix slows a gate down (the vrh HTML gate is the one to watch).

## Assumptions (defaults until answered)

- repomix runs through `npx` from a temp folder after a security check, outputs stay outside the repos, and its packs are never committed.
- All of L1–L12 are in scope. L8 and the `exec` part of L1 get "detect and document" rather than a full fix.
- POSIX fixes (L6) are verified by CI on Linux/macOS, because there is no POSIX host here.
- Each repo gets its own branch, commit and PR. Merging happens after CI passes, as before.
