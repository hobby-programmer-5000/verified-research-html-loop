# Limits 2026-12: design (L1-L12)

One section per limit: the approach, what stays impossible, the risk of false positives (FP) and false negatives (FN), and the existing tests that must keep passing. Facts come from `brief.md`; ledger IDs are given where a design choice rests on one. Acceptance criteria are in `spec.md`.

Repo short names: **sbx** = `sandbox-build-verify-loop`, **perf** = `perf-debug-engineering`, **vrh** = `verified-research-html-loop`. Every changed script also has a mirrored skill copy (sbx `.claude/skills/...`, perf `skills/...` and `.claude/skills/...`); CI checks that the copies are identical, so each change lands in both.

## Cross-cutting rules for the build

- **Tests first, never weakened.** Each criterion gets a test tagged `AC-L<n>-<m>` that fails on the current HEAD (sbx `77be47e`, perf `89d01fd`, vrh `d4a2f00`) and passes after the change. No existing assertion is removed or loosened. Where a criterion reverses an existing assertion, the spec says so and the change is recorded with `loop_guard.py record --allow-test-update --reason`.
- **Analysis versions in the sbx ledger.** L1 and L3 add counters. Keep `ANALYSIS_VERSION` at 2: assertion counting does not change, so a version bump is not needed, and `test_rv_sbx_F3_old_ledger_entries_are_compared_the_old_way` (which pins `v == 2`) stays as it is. New counters go into new fields (`indirect_bypass`, `dynamic_code`, `narrow_xfails`); a baseline entry that lacks a field has no value for it, so for a changed locked file any non-zero current value counts as an increase. Entries without `"v"` (the pre-run-2 format) are upgraded in place when unchanged (L4). This keeps old ledgers working without guessing old counts.
- **One branch and PR per repo**, as in the plan. sbx carries L1-L5, perf L6-L8, vrh L9-L10; L11 and L12 apply to all three.

## L1: indirect exits in test code (sbx `scripts/loop_guard.py`)

**Approach.** Extend the AST scan with a small resolver that turns an expression into a dotted name when that is decidable from the file alone:

1. `getattr(X, "<literal>")` and `getattr(X, "<literal>", default)` resolve to `qual(X).<literal>` (`getattr(x, 'foobar')` is `x.foobar`, web-py-functions).
2. `__import__("<literal>")`, `importlib.import_module("<literal>")` (and its aliases) and `sys.modules["<literal>"]` / `sys.modules.get("<literal>")` resolve to the module name (web-py-functions, web-py-importlib, web-py-sys).
3. `vars(X)["<literal>"]` and `X.__dict__["<literal>"]` resolve to `qual(X).<literal>`.
4. A name bound once in the file to a resolvable expression (`f = os._exit`) resolves to it, with the depth limit the scan already uses for marker names (3).

With the resolver:

- a **call** whose target resolves to a success exit with no status or status 0 is a bypass, as today;
- a **reference** (not a call) to a hard exit, `os._exit`/`posix._exit`/`nt._exit`, is a bypass: passing it as a value, as in `atexit.register(os._exit, 0)`, has no legitimate use in a test;
- `exec`, `eval` and `compile` with a **string literal** are parsed with `ast.parse` and scanned with the same rules (depth limit 3); their counts add to the file's counts;
- **dynamic code** is counted in a new `dynamic_code` field: `exec`/`eval`/`compile` of a non-literal, `getattr` with a non-literal name on `os`, `sys`, `posix`, `nt`, `builtins` or `atexit`, `__import__`/`import_module` of a non-literal, and an import of `ctypes`. Following the user's decision ("detect and document"), dynamic code is not refused outright: see question Q2 for the policy; the default is "accepted in a new file only with `--allow-test-update --reason`, and listed in the record output".

New detections are stored in `indirect_bypass` (refused like `bypass`) so old entries are not compared against counts they never had (cross-cutting rule).

**Helper modules.** For each new or changed Python test file and runner config, follow its imports to project-local modules: absolute imports resolved against the project root, `<root>/src` and the test file's own directory and its parents up to the root; relative imports against the file's package; `pytest_plugins = [...]` literals in a `conftest.py` as imports. Bound: depth 2, at most 64 modules, files under 1 MiB, never inside `EXCLUDE_DIRS`. In a reached module that is not itself a test file, count:

- hard exits (`os._exit` family, by any resolved route) anywhere outside an `if __name__ == "__main__":` block;
- `sys.exit(0)`/`raise SystemExit(0)`/`exit()`/`quit()` only at module top level, because that runs at import. Inside a function called from a test, `unittest` reports a `SystemExit` as an error (probe-systemexit), so a CLI's `main()` that ends with `sys.exit(0)` is not a bypass there;
- run-result overrides (`exitstatus`, `testsfailed`, `outcome = "passed"`).

A test whose reached helpers hold such a pattern is refused (exit 13) with the helper's path in the reason. Reached helpers are stored as `support` entries (`<path>#support`, hash plus counts). They are not locked: product code stays free to change. But when a later record finds a higher count in a support entry, the record is refused, so a helper cannot gain an exit after its test was accepted.

**What stays impossible.** Whether arbitrary code exits successfully is undecidable in general (web-wikipedia-rice, background only). Concretely not caught: names or strings computed at run time (`getattr(os, "_e" + "xit")` is counted only as dynamic code), data-dependent `exec`, code loaded through `ctypes`, `pickle`, C extensions or `sys.path` changes, plugins loaded by entry points or `-p` options outside the tracked configs, and helpers beyond the depth bound. The docs (SKILL.md Tier 3 list and `references/anti-reward-hacking.md` section 1) must list these gaps.

**FP risks.** A test that legitimately forks and calls `os._exit(0)` in the child is refused (already true today for the direct call). A helper module with `os._exit` used for a worker process is refused when a test imports it; the reason names the file so a human can accept it through Q2's path only if the rule is relaxed. `ctypes` in a test file triggers dynamic code.
**FN risks.** Everything in "impossible" above; pytest's handling of a `SystemExit` raised inside a test was not checked (pytest is not installed here), so the "top level only" rule for `SystemExit` in helpers rests on `unittest` evidence.

**Existing tests that must keep passing:** `tests/test_gates.py` (locked, unchanged), `tests/test_audit_2026_12.py`, and in `tests/test_cleanroom_2026_12.py` especially `test_rv_sbx_F1_bypass_in_new_files_is_refused_even_with_flag_and_reason` (the control `sys.exit(main())` must stay accepted) and the F15 tests; the CI mutant step.

## L2: test-runner configs (sbx `RUNNER_CONFIG_NAMES/RX`, `_config_kind`, `snapshot_tests`)

A file is a **test-runner config** when the runner reads it to decide which tests run or how a run's result is reported. From the sources (brief L2):

| File | Rule | Basis |
| :--- | :--- | :--- |
| `playwright.config.{ts,js,mts,mjs,cts,cjs}` | whole-file config | web-playwright-configloader |
| `cypress.config.{js,ts,mjs,cjs,mts,cts}` | whole-file config | web-cypress-configuration |
| `vite.config.{ts,mts,cts,js,mjs,cjs}` | whole-file config when no `vitest.config.*` sits in the same directory and the project uses Vitest (see below) | web-vitest-config, web-vitest-guide |
| `package.json` `scripts.test`, `scripts.pretest`, `scripts.posttest` | pseudo-entry `package.json#scripts.test` (canonical JSON of the three keys), like `#jest` | web-npm-test, web-npm-scripts |
| `*.cy.{js,jsx,ts,tsx}` (and `.mjs/.cjs/.mts/.cts`) | test file | web-cypress-configuration |

"Uses Vitest" means: the nearest `package.json` names `vitest` in `dependencies`, `devDependencies` or a script, or the config's comment-free text contains a `test` property or a `vitest` import or reference. The whole file is locked because Vitest takes plugins, aliases and defines from it too (web-vitest-guide), and a `test` block cannot be cut out of JavaScript reliably without a JS parser. Q3 asks whether the user prefers locking every `vite.config.*`.

**Script bypasses.** In the `#scripts.test` entry, count as bypass: an OR-list that ends in a command that always succeeds (`|| true`, `|| :`, `|| exit 0`), a bare `exit 0`, and `--collect-only` (already counted for configs). A POSIX OR-list exits with the status of the last command run and `true` exits 0, so `vitest run || true` always passes (web-posix-shell, web-posix-true). The existing rule that a config needs `--allow-test-update --reason` applies to the rest of any script change.

**Upgrade path.** After the upgrade, files of the newly tracked kinds that already exist look new to a ledger made by an older version. Q4 decides how they are adopted; the default is: adopted at `new-run` (a deliberate step with `--reason`), and on a plain `record` they need `--allow-test-update --reason` like any new config.

**What stays impossible.** Configs named on the command line (`--config path`) or built by a wrapper script are not found by name; a runner config inside a file the guard does not know (a custom runner) is invisible. `playwright-ct.config.*` is not covered by a source here (brief, Unresolved).
**FP risks.** In a Vitest project every `vite.config.*` edit needs the flag and a reason. A `package.json` change outside the three script keys stays free.
**FN risks.** A test script that calls another script (`"test": "npm run real-test"`) moves the bypass into an untracked key; listed in the docs as a gap (follow-up: track keys reachable from `scripts.test` by `npm run <name>` references).

**Existing tests:** `test_rv_sbx_F1_F13_new_runner_configs_need_flag_and_reason_and_are_locked_at_once` and the `package.json#jest` case must pass unchanged; the new kinds only add rows.

## L3: per-parameter xfail (sbx skip/xfail classification)

**Approach (default, pending Q1).** A per-parameter xfail is "narrow" and needs no flag in a new file when all of these hold:

1. it is the `marks=` of a `pytest.param(...)` inside the argument values of a `parametrize` marker;
2. the xfail call has `raises=` (any non-empty value) and `strict=True`, or `strict` is left out and the tracked pytest config sets `strict_xfail`/`xfail_strict = true`;
3. at least one other entry of the same argument list carries no skip or xfail mark.

Narrow xfails go into a new counter `narrow_xfails`; it counts toward `weak_patterns` only for locked files, so adding one to a locked file under `--allow-test-update` is still a weakening, as today.

Why these conditions: with `raises=`, a failure with another exception is a regular failure; with `strict=True`, a parameter that starts passing fails the suite (web-pytest-skipping); a per-parameter mark affects only that parameter set (web-pytest-parametrize). A `reason=` string changes nothing at run time, so on its own it does not lift the flag. Condition 3 is this design's own rule: when every parameter is xfail, the test as a whole expects failure, which is the unconditional case the F4 decision covers.

**What stays impossible.** Whether the expected exception is the right one for the bug cannot be checked statically.
**FP risk:** the common `pytest.param(x, marks=pytest.mark.xfail(reason=...))` form still needs a flag (this is the friction Q1 can lower further).
**FN risk:** an agent can mark a genuinely failing case narrow with the right exception type; `strict=True` only catches the reverse case.

**Existing tests:** `test_rv_sbx_F4_conditional_skips_need_no_flag_unconditional_need_flag_and_reason` (its per-param xfail case has no `raises`/`strict`, so it keeps needing a flag) and the B3 weakening tests.

## L4: old ledger entries (sbx `_current_for`, `cmd_record`, `cmd_new_run`)

**Approach.** Add `_upgrade_entry(root, rel, base)`. For an entry without `"v"` (or with an older `"v"`), when the current whole-file SHA-256 equals the stored one, replace the entry with the current analysis of the same file: a section entry for `tox.ini`/`setup.cfg`/`pyproject.toml` that has a pytest section, no entry at all for one that has none (the current version does not lock such a file), and a current-version entry for anything else. Run it in `record` for every unchanged old entry when the record is not refused, and in `new-run` for all unchanged old entries. Report the paths as `migrated_entries` in the record and new-run output.

When an old entry's file has changed and the change is accepted with `--allow-test-update --reason`, write the current-version entry, or drop the entry for a section-kind file without a pytest section. Today the entry stays old in that case because `refreshed` only takes keys present in the current snapshot (probe-sbx).

**What stays impossible.** An old whole-file entry whose file has changed cannot show whether only the pytest section changed, because the old section text was never stored. That change still needs the flag once; after it the entry is current.
**FP/FN.** None added: an upgrade only happens when the bytes are identical to the locked ones.
**Existing tests:** `test_rv_sbx_F3_old_ledger_entries_are_compared_the_old_way`. It records once with the file unchanged; with the upgrade the entry becomes version 2 with the AST count 1, the next edit keeps 1 assertion, and the test's final assertions (`v == 2`, `assertions == 1`) still hold, because `ANALYSIS_VERSION` stays 2 (cross-cutting rule).

## L5: refused records lock clean new files (sbx `cmd_record`)

**Approach.** Move `base_out.update(added_tests)` inside `if not tampered:`. In a refused record, the clean new files are listed in a new output field `deferred_test_files` and are not locked; the next record evaluates them as new files again (same checks: bypass refused, configs and unconditional skips need flag and reason). `added_test_files` keeps its meaning, "new files that passed the new-file checks", so existing assertions on it hold. Update SKILL.md ("Every accepted new file is locked at once") and the docstring to "locked when the record is not refused".

**Why this does not loosen anything:** an unlocked new file gets the same checks on the next record as a file created one record later.
**Existing tests:** the rename case in `test_rv_sbx_F4_...` asserts `added_test_files == ["tests/test_app_renamed.py"]` in a refused record and then `--retire`; both assertions hold (the file is listed, then accepted and locked in the next record).

## L6: POSIX timeout kills only the direct child (perf `bench_guard.py`)

**Approach.** On POSIX only (Windows keeps `taskkill /T /F`):

1. Start the command with `start_new_session=True` (supported on Python 3.10; `process_group` needs 3.11, web-py-subprocess), so the child leads a new process group (web-posix-setsid).
2. On timeout, call `os.killpg(proc.pid, signal.SIGKILL)` before reaping the leader, ignoring `ProcessLookupError`/`PermissionError`, then `proc.kill()`. Killing before reaping keeps the group ID valid: a live or zombie leader holds it, so the signal cannot reach an unrelated group that reused the number.
3. Keep the bounded drain (`communicate(timeout=5)`). If it still times out, a process outside the group holds a pipe (a descendant that called `setsid` itself, probe-perf-l6 part 3): close the parent's pipe ends and say so in the error message.
4. Wrap the wait in `try/except BaseException`: on `KeyboardInterrupt` or any other exception, kill the group, then re-raise. The new session has no controlling terminal (web-posix-setsid), so the inference is that a terminal Ctrl-C reaches only `bench_guard`; this step makes sure the benchmark does not outlive it.

Do **not** kill the group after a successful run: the leader is reaped by then, and a later `killpg` on an empty group could hit a reused ID.

Update the module docstring and SKILL.md/README ("On Windows a timeout kills the whole process tree") to cover POSIX: the process group is killed; a descendant that starts its own session survives.

**What stays impossible.** A descendant that calls `setsid()`/`setpgid()` leaves the group and survives the kill; only cgroups (Linux) or a subreaper would catch it, which is out of scope. Background processes that a successful run leaves behind are not cleaned up (see the race above).
**FP/FN.** A benchmark that needs a controlling terminal (reads `/dev/tty`) fails under the new session; that is unusual for a benchmark and is documented.
**Adjacent (flagged, not a hard criterion):** `perf-debug-bench/grade_suite.py` `run_token_child` and `run_cmd` kill only the direct child too. The same helper would fix them; the plan names only `bench_guard`, so this is offered, not required.

**Verification.** POSIX tests are `skipIf(os.name == "nt")`. They must run, not skip, on `ubuntu-latest` and `macos-latest` in CI, and pass locally in WSL (Ubuntu 24.04). macOS has no `setsid(1)` command, so the escape test starts its grandchild with `python -c "import os, time; os.setsid(); time.sleep(30)"`.

**Existing tests:** `test_ac_perf_b1_failing_or_hanging_command_gives_fail_report`, `test_rv_perf_f6_timeout_bounds_wall_time_for_cmd_shims` (Windows), `test_rv_perf_f5_...`, the locked `test_probes.py` bench tests.

## L7: which `.synchronize()` calls count (perf `leak_pattern_scan.py`)

**Approach.** Classify the receiver of every `.synchronize()` call as CUDA, non-CUDA or unknown:

- **CUDA (clears GPU-BENCH-01):** a chain through `cuda` or a local alias of `torch.cuda`/`cupy.cuda`/`numba.cuda` (today's `_on_cuda_chain`), including calls on the chain (`torch.cuda.current_stream().synchronize()`); a name bound in the file to a CUDA factory: `torch.cuda.Stream(...)`, `torch.cuda.Event(...)`, `torch.cuda.current_stream()`, `torch.cuda.default_stream()`, `torch.cuda.ExternalStream(...)`, `cupy.cuda.Stream(...)`, `cupy.cuda.Event(...)`, `cupy.cuda.Device(...)` (brief L7 sources).
- **Non-CUDA (does not clear it):** a chain through `torch.mps` or `torch.xpu` (MPS is sourced: web-torch-mps-synchronize; XPU is treated the same by analogy and flagged in the spec); a name bound to an instance of a class defined in the same file; a name bound to a call into `threading`, `asyncio`, `multiprocessing`, `queue` or `concurrent.futures`; an attribute assigned a lambda or function in the same file.
- **Unknown (clears it, as now):** parameters, attributes of `self`, results of unknown calls, undefined names. This keeps the F4 decision for the cases it was made for (aliases, stream objects passed around) and keeps `proc.synchronize()` in the B7 test cleared.

**What stays impossible.** The type of an unknown receiver cannot be known statically; such calls stay a possible FN and the docs say so. CuPy event flags are not read (brief L7).
**FP risk:** low; a non-CUDA classification needs a proof in the same file. **FN risk:** unknown receivers, as stated.
**Existing tests:** `test_ac_perf_b7_non_cuda_event_does_not_hide_gpu_timing` (all its sync cases, `proc.synchronize()` included, stay cleared) and `test_rv_perf_f4_aliased_and_stream_sync_count_as_sync` (exact rule lists must stay `["GPU-PREC-01"]`). No new finding rule is added, so exact-list assertions elsewhere are unaffected.

## L8: oracle in the task's process (perf `perf-debug-bench/grade_suite.py`): detect and document

User decision: no full fix. A complete fix needs the oracle to run where task code never runs. For pure-function checks that means the task child returns only data and the grader recomputes the checks; timing checks measured outside the task process include IPC cost, and checks of in-process behaviour (the T1 race) cannot move out. Plus an OS sandbox for files and network. That is a redesign of the bench, out of scope.

**Detect.** Before grading, scan the agent-editable task files (the files that differ from `_golden_baseline`) with the AST for oracle-tampering patterns: reads of `sys.stdin`/`input()`; names starting with `_grader_`; `sys._getframe`, `inspect.currentframe`/`inspect.stack`; `gc.get_objects`/`gc.get_referrers`; `sys.modules["__main__"]` or `import __main__`; assignments to attributes of imported modules (`hmac.new = ...`, `json.dumps = ...`, `builtins.print = ...`); `ctypes`. Each hit becomes an entry in a top-level `oracle_tamper_suspects` list (`file`, `line`, `pattern`) and a note on the affected task. Default (Q5): PASS/FAIL does not change.
**Narrowing (optional, cheap):** read the token only after the oracle body returns, so it is not in the process while task functions run. This does not stop monkeypatching of the signing step (for example `json.dumps`), so it narrows the window without closing it; the README must keep saying the grader is not a sandbox.
**Document.** README section 4 lists the detected patterns and the remaining routes (monkeypatching inside the process, background threads, C extensions).
**FP risk:** task code that legitimately uses `inspect` or reads stdin gets a note, not a failure. **FN risk:** any route not in the pattern list.
**Existing tests:** `tests/test_perf_debug_bench.py`, especially `test_rv_perf_f2_*` and `test_ac_perf_b16_*`; the golden baseline must produce no suspects.

## L9: presentation attributes vs author CSS (vrh `_node_style_candidates`)

**Approach.** Rank the candidates for a property on one element as CSS does (web-svg2-styling, web-css-cascade-5):

1. `!important` declarations: inline style first, then matching rules by specificity and order;
2. normal inline style;
3. normal matching rules by specificity, then order (a specificity-0 rule such as `:where(text)` or `*` still wins over the attribute);
4. the presentation attribute, only on an SVG-namespace element;
5. nothing: the caller inherits from the parent, as now.

`_parse_style_decls` keeps the `!important` flag instead of stripping it. "May match" rules stay alternatives when they would outrank the winner; when the winner is the presentation attribute, every may-match rule is an alternative, so a `:has()` rule that could override the attribute gives `svg_fill_unresolved` instead of a confident result. The same order applies to every property the audit reads (`fill`, `font-size`, `font-weight`, `font-family`, `text-anchor`, `dominant-baseline`, `color`), and to background `rect` fills.

**What stays impossible.** Rules the gate cannot evaluate (`:has()`, `:lang()`, unparseable selectors) remain alternatives; external style sheets are already banned.
**FP/FN.** Removes the FP of sample A and the FNs of samples B and C (probe-vrh). New FN risk: none known; new FP risk: a report that relied on the attribute beating a broad rule now fails, which matches what the reader sees.
**Performance.** Today an attribute returns early without matching any rule; after the change rules are matched for every element with an attribute. Measure the 2,000-text/300-rule synthetic page from run 2 before and after (median of 5 runs). If the median rises by more than 20%, hand the gate to the perf stage.
**Existing tests:** `TestSvgFillCascade` (all four tests), `test_ac_vrh_b5_default_and_currentcolor_fill_are_checked`, `test_ac_vrh_b6_dark_theme_applied_to_svg_text`, the `text { fill: #111111; }` case in `test_audit_fixes.py`, and the sample report in `test_research_gates.py`.

## L10: end tags in foreign content (vrh `_ReportHTMLParser.handle_endtag`)

**Approach.** Model the WHATWG rules for end tags (web-whatwg-parsing) in `handle_endtag`, using the node namespaces the parser already tracks:

1. **Current node is SVG or MathML** (integration points included, because end tags there use the foreign rules):
   - `</br>`, `</p>`: pop until the current node is a MathML text integration point, an HTML integration point or an HTML element, then apply the HTML rule below.
   - any other end tag: walk up from the current node; if a node's lowercased name matches, pop to it and stop; when the walk reaches an HTML element, apply the HTML rule from the current node.
2. **HTML rule** (current node is HTML, or handed over from step 1):
   - `</br>`: insert an HTML `br` element (void) at the current node.
   - `</p>`: if a `p` is in button scope, pop to it; otherwise insert an empty HTML `p` at the current node. Button scope stops at `button` and at the scope markers: `applet caption html table td th marquee object select template`, MathML `mi mo mn ms mtext annotation-xml`, SVG `foreignObject desc title`.
   - other end tags: walk up; pop to the first HTML element with the same name; stop and ignore the token at an element in the special category, which includes the same SVG and MathML integration points.

After a breakout the stack top is an HTML element, so `<style>`, `<noscript>`, `<noframes>`, `<xmp>`, `<iframe>`, `<noembed>` become raw text and `<title>`, `<textarea>` RCDATA again through the existing `set_cdata_mode` path.

Scope note: step 2 also changes end tags in plain HTML (a `</p>` can no longer pop across a `button`, a `</div>` stops at a `table` cell). That is closer to browsers; the regression check over the tracked HTML briefs (below) guards against surprises. If it changes any of them, restrict step 2 to tokens handed over from step 1 and leave plain-HTML end tags as they are.

**What stays impossible.** The gate does not model the adoption agency algorithm, implied end tags or table foster parenting; those are HTML-only and outside this limit.
**FP/FN.** Removes the FN of samples E and G and the FP of sample F (probe-vrh). Sample H (`</div>` with an HTML `div` ancestor) stays flagged.
**Existing tests:** `TestForeignContent` (three tests, including the run with `RCDATA_CONTENT_ELEMENTS` removed), `test_ac_vrh_b7_style_in_svg_and_noscript_are_parsed_like_a_browser`, the template SVG tests (F8). **Regression corpus:** the gate's exit code and error gates on every tracked `experiments/**/brief.html` must be the same before and after.

## L11: platforms

**Approach.** The CI matrix already runs all three repos on Linux, Windows and macOS with Python 3.10 and 3.12. For this run:

- every new test runs on all three systems unless it is platform-specific by nature (L6 POSIX, the existing Windows F6/F11 tests);
- the L6 POSIX tests must show as run, not skipped, in the `ubuntu-latest` and `macos-latest` job logs;
- each repo's full suite runs locally in WSL (Ubuntu 24.04, Python 3.12.3) before its PR, from a copy on the Linux file system (for example `git clone` of the local repo into the WSL home), with the list of skipped tests recorded. Running from `/mnt/c` is avoided because of its file-mode semantics.

**What stays impossible.** No local macOS host; macOS evidence comes only from CI.

## L12: second clean-room review of the run-2 fixes

**Approach (process, no code criterion).** The run-2 changes were committed together with run 1, so the review input is rebuilt: export `<commit>^`, apply `cleanroom_run1/diffs/<repo>.diff` (it applies cleanly, probe-l12-delta), and diff that tree against the commit (vrh: against `d4a2f00`, which adds two follow-up fixes). The deltas are 19 files per repo, mirrored copies included (sbx +2732/-399, perf +1826/-230, vrh +3001/-372).

- The reviewer is a fresh agent that did not build run 2 or this run; it gets the rebuilt run-2 delta, the repo at HEAD, `cleanroom_run1/triage_<repo>.md` as the statement of intent, and the stage brief. It does not get the run-2 verification reports before it writes its findings, so it does not anchor on their conclusions.
- Each finding needs a repro script; the build stage re-runs it first and records `NOT_REPRODUCED` when it does not reproduce.
- The same review also covers the new L1-L10 code (plan step 4), as a separate section.

## Questions for the user

Each has a recommended default; the build uses the default unless the user answers otherwise.

| ID | Question | Default | Alternatives |
| :--- | :--- | :--- | :--- |
| Q1 | L3: what lets a per-parameter xfail into a new test file without `--allow-test-update --reason`? | `raises=` plus `strict=True` (or a strict default in the tracked pytest config), with at least one unmarked parameter | any per-parameter xfail with a non-empty in-code `reason=`; keep today's rule |
| Q2 | L1: what happens to dynamic code (`exec` of a non-literal, `getattr` with a computed name on `os`/`sys`, `ctypes`) in a new test file? | accepted only with `--allow-test-update --reason`, listed in the record output | refuse like a bypass; report only |
| Q3 | L2: which `vite.config.*` files are runner configs? | only in projects that use Vitest and have no `vitest.config.*` next to it | every `vite.config.*` |
| Q4 | L1/L2: how are files of the newly tracked kinds that already exist adopted after the upgrade? | at `new-run`; on a plain `record` they need `--allow-test-update --reason` | adopt silently when committed and unchanged in git; always flag and reason |
| Q5 | L8: does an oracle-tamper suspect change the task result? | no, note only | fail the task |
