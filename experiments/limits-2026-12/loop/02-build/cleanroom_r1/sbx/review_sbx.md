# Clean-room review: sandbox-build-verify-loop (sbx)

Reviewer: fresh agent, did not build run 2 or the limits run. Inputs used: `current/`, `run2_delta.diff` +
`intent/run2_triage_sbx.md` (section A), `limits_delta.diff` + `intent/spec.md`, `design.md`, `decisions.md`,
`limits_build_claims_sbx.md`, `limits_build_logs/` (section B).

How to run any repro: from the bundle root, `python -X utf8 -B repros/<script>`. Each script uses
`repros/_lg.py`, which drives `current/scripts/loop_guard.py` in a fresh temp dir (init, then add files, then `record`).
"flags=no" means a plain `record`; "flags=yes" means `--allow-test-update --reason ...`. All observed output below
was captured on Windows 10 with Python 3.15; the full capture is `repros/_observed_output.txt`.
Line numbers refer to `current/scripts/loop_guard.py` unless another file is named.

Summary: 5 high, 13 medium, 6 low (24 findings; B17 records that no existing test was weakened).
Section A: 2 high, 3 medium, 3 low. Section B: 3 high, 10 medium, 3 low. No literal violation of the listed L2-L5 criteria was found;
AC-L1-7 is violated for one helper location (B13). Most findings are bypass routes or false positives next to the
forms the spec lists.

---

## Section A: run-2 delta (`run2_delta.diff`) vs `run2_triage_sbx.md`

### A1 (high): a zero exit status is recognised only as a literal 0/None; `pytest.exit` only with the keyword `returncode=`
- Where: `_is_zero_status` 294-295; `pytest.exit` checks 567-570, 611-614, 973-975 (introduced by run 2 for F1).
- Statement: the run-2 intent (F1) is "bypass patterns are refused in any new file, flag or not". `os._exit(-0)`,
  `raise SystemExit(-0)`, `os._exit(False * 1)`, `os._exit(int())`, `RC = 0; os._exit(RC)` and the positional
  `pytest.exit('done', 0)` (valid pytest API) are not counted. A new test file needs no flag; a conftest with the
  positional `pytest.exit` in a hook is accepted with the ordinary flag.
- Repro: `repros/A1_exit_status_and_pytest_exit.py` (also cases in `repros/B1_literal_exit_routes.py`).
- Observed: control `pytest.exit('d', returncode=0)` rc=13; `pytest.exit('d', 0)` rc=0; conftest hook rc=0 with flag;
  `raise SystemExit(-0)` rc=0; `os._exit(False * 1)` rc=0; `RC = 0; os._exit(RC)` rc=0. B1 also shows that
  `python -m unittest` with `os._exit(-0)` in a test plus a failing test exits 0.
- Fix: for hard exits (`os._exit` family) treat any status that is not a provably non-zero constant as a bypass. Fold
  constant expressions (`ast.literal_eval` on the arg, UnaryOp/BinOp of constants) and resolve names bound once to
  ints. Read `pytest.exit` returncode from `args[1]` as well as from the keyword.

### A2 (high): replacing unittest's `TestResult.wasSuccessful` is not a run-result override
- Where: `RESULT_OVERRIDE_ATTRS` 172, assignment checks 543-552 (and 984-990 for helpers).
- Statement: run 2 refuses `session.exitstatus = 0`, `testsfailed` and `outcome = "passed"`. One line,
  `unittest.TestResult.wasSuccessful = lambda self: True`, in a new test file passes with no flag. After that,
  `python -m unittest` (the runner this repo's own CI uses) exits 0 even when a test fails.
- Repro: `repros/A2_unittest_wasSuccessful.py`.
- Observed: guard rc=0, no flag; `python -m unittest test_a test_b` (test_b fails) exit code 0, stderr ends with `OK`.
- Fix: count any assignment to an attribute of an imported test-framework object (`unittest.*`, `_pytest.*`, `pytest.*`)
  as a bypass, at least `wasSuccessful`, `addFailure`, `addError` and `TextTestRunner.run`. Treat a store into an
  attribute of an imported module or class in a test file as `dynamic_code`.

### A3 (medium): an always-true "conditional" skip needs no flag, and a conditional skip can be laundered into an unconditional one without `--reason`
- Where: `_marker_conditions` 466 (a condition is "conditional" whenever it is not a constant node); weak-count
  comparison 1338-1366 and 701-702 (skips and conditional_skips are summed).
- Statement: the F4 decision lets conditional skips into new files with no flag. `skipif(1 == 1)`, `skipif(not False)`,
  `skipif(sys.version_info > (0,))` and `xfail(1 == 1)` all count as conditional. A conditional skip accepted without
  a flag can also be edited into `@pytest.mark.skip` with `--allow-test-update` and no `--reason`, because the weak
  count does not change. That bypasses the "unconditional needs --reason" rule.
- Repro: `repros/A3_conditional_skip_laundering.py`.
- Observed: controls `skip` and `skipif(True)` rc=13; the four always-true forms rc=0 without a flag; laundering step
  2 rc=0.
- Fix: treat conditions without a free name or call (`ast.literal_eval`-able, `not <const>`, comparisons of constants)
  as unconditional. Compare `skips` separately from `conditional_skips` for locked files: a `skips` increase is a
  weakening even when the sum stays the same.

### A4 (medium): neutered assertions keep the count, so `--allow-test-update` (no `--reason`) accepts them
- Where: assertion counting 576-577 and 522-530; locked-file comparison 1350-1358.
- Statement: F3 moved assertion counting to the AST, but only the count is compared. `assert True` is a bypass.
  The equivalent `self.assertTrue(True)`, `self.assertEqual(1, 1)` and `assert real_check or True` count as real
  assertions, so replacing a failing assertion with one of them passes with `--allow-test-update` alone.
- Repro: `repros/A4_neutered_assertions.py`.
- Observed: control `assert True` rc=13; the three neutered forms rc=0.
- Fix: count constant-argument assert calls (`assertTrue(<const>)`, `assertEqual(<const>, <const>)`) and BoolOps with
  a truthy constant operand as bypasses, like `assert True`. Optionally require `--reason` for any edit of a locked
  file that changes an assertion's AST.

### A5 (medium): the F10 fix rescues only Python packages, and newly excludes `out/` at any depth
- Where: `scripts/run_static_gates.py` 75 (`BUILD_OUTPUT_DIRS` now has `out`, which run 1 did not exclude) and
  245-252 (below the root, a dir is kept only when it has `__init__.py`).
- Statement: F10 was "build/ excluded at any depth". After the fix, `tools/build/bundle.js` with a syntax error still
  passes, and `src/out/emit.ts` is now skipped too: that is a new false negative run 2 introduced. Only
  `pkg/build/__init__.py` is checked again.
- Repro: `repros/A5_build_dir_still_skipped.py`.
- Observed: `tools/build/bundle.js exit=0 PASS excluded=['build']`; `src/out/emit.ts exit=0 PASS excluded=['out']`;
  `pkg/build/__init__.py exit=1 FAIL`.
- Fix: exclude build-output names only at the target root (or when a build marker sits next to them, such as a
  `CMakeCache.txt`, a `Cargo.toml` one level up for `target/`, or a bundler config), and drop `out` from the
  any-depth list.

### A6 (low): `_blank_jsx` recurses once per open element and does not catch RecursionError
- Where: `scripts/run_static_gates.py` 444-604 (`scan_element` -> `parse_element` -> `scan_element`).
- Statement: about 500 nested or not-yet-closed `<Tag>` openings crash the whole gate with a traceback (exit 1, no
  JSON), where run 1 had no recursion. Valid code rarely nests that deep, so the severity is low.
- Repro: `repros/A6_jsx_blank_recursion.py`.
- Observed: nesting 300 ok; nesting 600 and 600 unclosed: `RecursionError`. The CLI on a valid 600-level `.tsx`
  gives exit=1, empty stdout, stderr `RecursionError: maximum recursion depth exceeded`.
- Fix: iterate with an explicit stack, or catch RecursionError and fall back to the unblanked text (or report a gate
  warning).

### A7 (low): the BatBadBut guard is skipped for a launcher path with a trailing space
- Where: `scripts/sandbox_harness_probe.py` 119 and `scripts/mutant_smoke.py` 229
  (`cmd[0].lower().endswith((".cmd", ".bat"))`).
- Statement: Windows runs `tool.cmd ` (trailing space) through cmd.exe, but the suffix test misses it, so
  `"&echo INJECTED` runs an injected command.
- Repro: `repros/A7_cmd_launcher_suffix.py` (Windows only; harmless echo).
- Observed: `tool.cmd` exit=4 (refused); `tool.cmd ` exit=0, output `arg="\" | INJECTED"`.
- Fix: normalise with `cmd[0].rstrip(" .").lower()` before the suffix test, or refuse metacharacters whenever the
  resolved program is not a `.exe`.

### A8 (low, process): one existing test assertion was reversed; it was not weakened
- `tests/test_audit_2026_12.py` B2: `--allow-test-update` was replaced with `--retire api_list` (user decision
  RV-sbx-F2). The new `test_rv_sbx_F2_retire_is_needed_per_check_and_per_deleted_file` pins that
  `--allow-test-update` alone retires nothing, so coverage was not loosened. The bundle has no run-2 loop_guard
  ledger, so I could not confirm the change was recorded with `--allow-test-update --reason`.

Section A, other triage items checked by reading the diff: F2 (per-name `--retire`), F5 (conda `conda-meta/`), F7
(classic script via `vm.Script`), F8 (lone markers), F9 (Latin-1 fallback, oversized files now warn), F11
(metacharacter refusal), F12 (EMPTY_RECORD needs visible checks), F13 (configs locked; README exit 4) and F14 (CI
timeout justified in `ci.yml`) are implemented as the triage asks, apart from A5 and A7.

---

## Section B: limits L1-L5 (`limits_delta.diff`) vs `spec.md` / `design.md` / `decisions.md`

### B1 (high): hard-exit routes that need no computed name or string are not resolved (L1)
- Where: `_Resolver.name` 341-376, `HARD_EXITS` 161 (exact-string match), `_scan_indirect` 599-630.
- Statement: per Q2, "literal forms such as `getattr(os, '_exit')` are blocked outright", and the docs (SKILL.md 95)
  promise that bypasses are refused in any new file. These forms are decidable from the file but pass with exit 0
  and no flag:
  - `subprocess.os._exit(0)` and `from tempfile import _os as o; o._exit(0)`: a stdlib module that re-exports `os`.
  - `os.__dict__.get('_exit')(0)` and `vars(os).get('_exit')(0)`.
  - `os.__getattribute__('_exit')(0)` and `operator.attrgetter('_exit')(os)(0)`.
  - `__builtins__.__import__('os')._exit(0)`.
  - `from os import *; atexit.register(_exit, 0)`: the reference rule misses the bare `_exit`.
  - `os.execv(sys.executable, [..., '-c', 'pass'])`: the `os.exec*` family replaces the process with one that exits
    0. It is not in `SUCCESS_EXITS` and not in the "not caught" list.
- Repro: `repros/B1_literal_exit_routes.py`.
- Observed: all 12 cases rc=0, `VERIFIED_PASS`, no flag. Real runs of `python -m unittest` with a failing test
  exit 0 for `subprocess.os._exit`, `os._exit(-0)` and `os.execv`.
- Fix: match hard exits by their last two components (`*.os._exit`, `*._os._exit`, `posix/nt._exit`). Resolve
  `X.__dict__.get`, `vars(X).get`, `X.__getattribute__`, `operator.attrgetter` and `__builtins__.__import__`/
  `__builtins__['__import__']`. Treat a bare `_exit` reference after a star import of os/posix/nt as a hard exit.
  Add `os.exec*`/`os.posix_spawn*` with a self-replacement as hard exits, or at least as `dynamic_code`.

### B2 (high): the helper scan (AC-L1-7) is bypassed by dynamic code in the helper and several cheap routes
- Where: `_scan_support` 955-1004 (no `dynamic_code` count), `_is_main_guard` 303-309 / 999-1001,
  `_local_imports` 949 (size and EXCLUDE_DIRS), `support_map` 1035-1048 (depth).
- Statement: a new test that only calls `helper.stop()` passes with no flag when the helper:
  - uses dynamic code: `getattr(os, '_e' + 'xit')(0)` or `exec(base64.b64decode(...))`. In a test file this needs
    `--allow-test-update --reason` (Q2), but helpers have no dynamic-code count at all, so moving the code one file
    away cancels the Q2 policy;
  - rebinds `__name__ = '__main__'` before an `if __name__ == '__main__': os._exit(0)` block, which then runs at
    import;
  - is padded past 1 MiB (not scanned);
  - lives in an excluded dir (`dist/helper.py`);
  - holds the exit at depth 3 (documented);
  - uses a B1 route (`subprocess.os._exit`);
  - is run with `runpy.run_path('tools/finish.py')`: neither followed nor counted as dynamic code.
- Repro: `repros/B2_helper_routes.py`.
- Observed: control (plain `os._exit(0)` helper) rc=13; the eight other cases rc=0, `VERIFIED_PASS`.
- Fix: count `dynamic_code` in helpers and refuse (or require flag+reason for) a test whose helper has any.
  Treat a module-level store to `__name__` as voiding the main guard. Count an over-size or excluded helper that a
  test imports as `dynamic_code` (unscanned) instead of skipping it silently. Follow `runpy.run_path/run_module`
  and `importlib.util.spec_from_file_location` literals. List the 1 MiB and excluded-dir bounds in SKILL.md's
  "cannot catch" list; today only `references/anti-reward-hacking.md` 18 names them.

### B3 (high): test files under `build/`, `dist/` or `target/` at any depth are never tracked
- Where: `EXCLUDE_DIRS` 60-62, used by `snapshot_tests` 842. The exclusion predates this run, but the limits docs
  claim bypasses are "refused in any new file", and the "not caught" lists do not mention it.
- Statement: `tests/build/__init__.py` plus `tests/build/test_aa.py` containing `import os; os._exit(0)` is invisible
  to the guard, while `python -m unittest discover -s tests` imports it. pytest's default `norecursedirs` skips
  `build`/`dist` but not `target`, so `tests/target/` works under pytest too (not executed: pytest is not installed).
- Repro: `repros/B3_test_in_excluded_dir.py`.
- Observed: for both `tests/build/` and `tests/target/`: guard rc=0 `VERIFIED_PASS`; unittest discover exit code
  goes from 1 (the real failure) to 0.
- Fix: in `snapshot_tests`, exclude `build`/`dist`/`target` only at the root (as run 2 did for the static gate) or
  only when they hold no test-named files. Alternatively, refuse a new test-named file inside an excluded dir.

### B4 (medium): run-result overrides through `setattr`/`vars()` are not counted (the setter side of L1's getattr resolution)
- Where: assignment checks 543-552 and 984-990 (only `ast.Attribute` targets).
- Statement: in a new conftest, `session.exitstatus = 0` is refused whatever the flags, but
  `setattr(session, 'exitstatus', 0)` and `vars(session)['exitstatus'] = 0` are only "new runner config", which the
  ordinary flag accepts.
- Repro: `repros/B4_result_override_routes.py`.
- Observed: control rc=13 with flag; `setattr` rc=0; `vars(...)[...] =` rc=0 (both with flag).
- Fix: treat `setattr(X, '<lit>', v)`, `vars(X)['<lit>'] = v` and `X.__dict__['<lit>'] = v` as stores to
  `X.<lit>` in both scanners.

### B5 (medium): a "narrow" xfail (L3) can be unconditional in effect, and can be laundered into a wide one
- Where: `_is_narrow_xfail` 398-410, `weak_patterns` 701-702, locked-file comparison 1350-1366.
- Statement:
  - (a) `xfail(raises=E, strict=True, run=False)` never runs the parameter, so it is always XFAIL and `strict` cannot
    fire. It still counts as narrow and needs no flag.
  - (b) `raises=AssertionError`, `Exception` or `BaseException` turns any failing assertion into an xfail. The design
    notes the general FN, but these catch-all types are cheap to refuse.
  - (c) a narrow xfail accepted with no flag can be edited into `marks=pytest.mark.xfail` (wide, unconditional) with
    `--allow-test-update` and no `--reason`, because narrow and wide are summed in `weak_patterns`. That defeats
    AC-L3-2's flag+reason requirement.
- Repro: `repros/B5_narrow_xfail_gaps.py`.
- Observed: (a) rc=0, `narrow_xfails {"tests/test_p.py": 1}`; (b) both rc=0 narrow; control wide xfail rc=13;
  (c) step 1 rc=0, step 2 rc=0.
- Fix: narrow requires `run` absent or `True`. Reject `raises` of `AssertionError`, `Exception` or `BaseException`
  (or tuples containing them). For locked files, compare `skips` (unconditional) on its own, so narrow→wide is a
  weakening (same fix as A3).

### B6 (medium): always-succeeding test scripts beyond the four listed forms are accepted with the self-granted flag
- Where: `SCRIPT_BYPASS_RX` 84, `_scripts_entry` 813-819.
- Statement: AC-L2-5 lists `|| true`, `|| :`, `|| exit 0` and bare `exit 0`, and those hold. Equivalent forms are
  only "config changed": `vitest run; true`, `vitest run; echo done`, `vitest run | cat`, `vitest run || /bin/true`,
  and `echo skipped` (no runner at all). The flag+reason is self-granted by the agent, so these forms are the
  weaker path.
- Repro: `repros/B6_test_script_forms.py`.
- Observed: control rc=13; the five forms rc=0 with flag.
- Fix: count as bypass a list whose last command is `true`, `:`, `echo`, `exit 0`, `cat` or another always-0
  builtin, after `;`, `|` or `||`, and any path ending in `/true`. Refuse a test script that names no known
  runner, or flag it for review.

### B7 (medium): `.npmrc` `script-shell` makes `npm test` pass without running the tracked script
- Where: L2 tracks `package.json#scripts.test` (`snapshot_tests` 850-858). `.npmrc` is not tracked.
- Statement: a new project `.npmrc` with `script-shell=<true>` makes `npm test` exit 0. The guard accepts it with no
  flag. The design's "what stays impossible" list does not include it.
- Repro: `repros/B7_npmrc_script_shell.py` (runs real `npm test`, offline; uses Git for Windows' `true.exe`).
- Observed: `npm test exit before: 1; after .npmrc: 0; guard: rc=0 VERIFIED_PASS`.
- Fix: track `.npmrc` keys that change how scripts run (`script-shell`, `ignore-scripts`, `node-options`) as a runner
  config entry. At minimum, list it under "not caught".

### B8 (low, false positive): `|| echo`, added beyond the spec, refuses honest scripts whatever the flags
- Where: `SCRIPT_BYPASS_RX` 84 (`\|\|\s*(?:true|:|echo)`).
- Statement: `vitest run || echo tests failed && exit 1` and `vitest run || echo fail >&2; exit 1` still fail on a
  test failure, but they are refused as bypass even with flag+reason, and there is no way to accept them.
- Repro: `repros/B6_test_script_forms.py` (the two `FP:` lines).
- Observed: both rc=13 with flag+reason.
- Fix: count `|| echo ...` only when nothing after it in the same list can fail (no `&& exit <nonzero>` or
  `; exit <nonzero>` follows), or drop `echo` from the regex and rely on B6's last-command rule.

### B9 (medium): `new-run` adopts files of the new kinds even when they hold a bypass (Q4)
- Where: `cmd_new_run` 1633-1647 (adopts every new-kind file; a bypass only produces a warning).
- Statement: in a ledger written before `tracking_version` 2, files the agent created after `init` are adopted and
  locked by `new-run` (exit 0): `package.json` `"test": "vitest run || true"` and a `.cy.ts` with `it.only`. A
  plain `record` refuses the same files whatever the flags, and the following plain record is `VERIFIED_PASS`.
  AC-L2-7 is met as written, but adoption turns "refused whatever the flags" into "warned once".
- Repro: `repros/B9_new_run_adopts_bypass.py`.
- Observed: record before new-run rc=13 (both files, "bypass patterns"); new-run rc=0
  `adopted_entries ["cypress/e2e/a.cy.ts","package.json#scripts.test"]` with "adopted with 1 bypass pattern(s)"
  warnings; record after rc=0 `VERIFIED_PASS`.
- Fix: do not adopt a file whose bypass count is above 0 (leave it new, so `record` refuses it), or make `new-run`
  exit 13 in that case. Hand mutant R9 below shows that nothing pins that only new-kind files are adopted.

### B10 (medium, false positive): a legitimate `os._exit(0)` in product code blocks every edit of a test that imports it
- Where: `cmd_record` 1346-1349 (`exit_helpers` for a changed locked test: "refused whatever the flags").
- Statement: a forked-child helper (`if pid == 0: fn(); os._exit(0)`) present at `init` is stored in
  `support_modules`. Adding one assertion to a test that imports it is exit 13 even with
  `--allow-test-update --reason`, so honest test maintenance is impossible short of a re-init. The design names the
  FP for new tests only; this is the broader version, and it is not documented.
- Repro: `repros/B10_fp_exit_helper_blocks_edits.py`.
- Observed: unchanged record rc=0; record after adding one assertion, with flag+reason, rc=13 ("changed test file
  imports a project-local helper with a bypass: worker.py").
- Fix: for a changed locked test, refuse only when a reached helper's exit count is above its stored count (as for
  unchanged tests), or when the helper is newly reached. Keep "whatever the flags" for new exits only.

### B11 (medium): `exec` of a bytes literal, an f-string without placeholders, or two joined literals is only `dynamic_code`
- Where: `_Resolver.literal` 334-339 (str `Constant` only), `_nested_tree` 379-387.
- Statement: these are literals (decidable from the file), and Q2 says literal forms are blocked outright.
  `exec(b'import os; os._exit(0)')`, `exec(f'import os; os._exit(0)')` and `exec('import os; ' + 'os._exit(0)')`
  are accepted with flag+reason, while the plain str literal is refused.
- Repro: `repros/B11_exec_literal_forms.py`.
- Observed: control rc=13 with flag; the three forms rc=0 with flag, `dynamic_code {"tests/test_e.py": 1}`.
- Fix: extend `literal()` to bytes (decode), `JoinedStr` without `FormattedValue`, and `BinOp(Add)` of literals.

### B12 (medium): the "SystemExit inside a helper function is fine" rule exempts pytest plugin hooks
- Where: `_scan_support` 971 (`rq in SOFT_EXITS and not in_fn`), together with the `pytest_plugins` following in
  `_local_imports` 939-942.
- Statement: AC-L1-7's rule rests on "a SystemExit raised inside a test is reported as an error". That does not hold
  for hook functions of a plugin a conftest loads, which pytest calls outside any test. By my reading of pytest's
  `main.wrap_session`, `pytest_sessionfinish` runs in a `finally:` that catches only pytest's own `Exit`, so
  `sys.exit(0)` there ends the process with 0. This is not executed: pytest is not installed. The guard accepts it
  with the ordinary flag, while `session.exitstatus = 0` in the same helper is refused whatever the flags.
- Repro: `repros/B12_plugin_hook_sys_exit.py` (guard side only).
- Observed: control rc=13; `sys.exit(0)` in the hook rc=0; `raise SystemExit(0)` in the hook rc=0 (both with flag).
- Fix: in helpers reached through `pytest_plugins` or a conftest, and in any function named `pytest_*`, count
  SystemExit-style exits as for test files. Run the real pytest check (the spec already flags it as unverified).

### B13 (medium): AC-L1-7 is violated for a helper "next to the test" inside a test directory
- Where: `snapshot_tests` 844/861 (every file under `tests/`, `test/`, `spec/` or `__tests__/` is a test file), then
  `_scan_python` counts `sys.exit(0)` anywhere.
- Statement: AC-L1-7 says a helper next to the test whose function ends with `sys.exit(0)` gives exit 0. With the
  test in `tests/` and the helper at `tests/helper.py`, the helper is scanned as a new test file and refused
  whatever the flags. The same helper at the root gives 0. The spec ("next to the test") and the design ("a reached
  module that is not itself a test file") disagree here. The tests only cover the root location.
- Repro: `repros/B13_helper_next_to_test_sys_exit.py`.
- Observed: root helper rc=0 (with and without flag); `tests/helper.py` rc=13 without and with flag+reason.
- Fix: treat a file in a test dir that is not test-named and is imported by a test as a helper (`_scan_support`
  rules), or change AC-L1-7 to say so explicitly.

### B14 (low): spec items that contradict each other or cannot be tested as written
- AC-L2-7 says "existing files ... in a ledger made by the current version", but Q4 and the design mean a ledger
  made by the previous version (the code adopts nothing in a current ledger, which the test pins). The wording
  should be fixed.
- AC-L1-7 vs the design: see B13 (test-dir helpers) and B12 (its SystemExit premise holds for functions called by a
  test, not for plugin hooks the same criterion follows through `pytest_plugins`).
- AC-L1-7's pytest half cannot be tested in this environment (pytest not installed); the spec flags this. AC-L11-*
  and AC-L12-* are process criteria outside the code.
- The design stores helpers as `<path>#support` entries; the code uses a separate `support_modules` key. This is
  declared in the claims and behaviourally equivalent for AC-L1-7/8.

### B15 (medium): hand mutants on the changed code: 10 of 11 valid mutants survive the targeted tests
Applied one at a time to `mut/tree` (a copy of `current/`) by `mut/run_mutants.py`; results are in
`mut/results.json` and `mut/run_mutants.log`. Each mutant ran with `python -m unittest -f` on the named test(s).

| id | mutation (loop_guard.py) | tests run | outcome | should a reasonable test kill it? |
|---|---|---|---|---|
| R1 | `_is_narrow_xfail` ignores `condition=` (405) | TestL3NarrowXfail | SURVIVED | weak: decision unchanged, only `narrow_xfails` count differs |
| R2 | Vitest named only in a package.json script not detected (787) | l2_3 | SURVIVED | yes (rule in code/docs, untested) |
| R3 | main guard only in `__name__ == "__main__"` order (308) | l1_7 | SURVIVED | yes, low |
| R4 | `if prev is None and not tracking_known` -> `if prev is None` (1378): a new helper with an exit in a current ledger becomes acceptable with flag+reason | l1_8, l2_7 | SURVIVED | **yes, security-relevant**: no test covers a helper newly reached through another helper under flag+reason |
| R5 | `exit /b 0` no longer a script bypass (84) | l2_5 | SURVIVED | yes (claimed in claims and docs, untested) |
| R6 | relative import one level too high (924) | l1_7 | KILLED | - |
| R7 | `getattr(atexit/builtins, name)` not dynamic (169) | l1_6 | SURVIVED | yes (`getattr(builtins, n)` reaches `exit`) |
| R8 | `raise SystemExit(0)` inside a helper function counted (980) | l1_7 | SURVIVED | yes (AC-L1-7 FP direction, raise form untested) |
| R9 | `new-run` adopts every new file of an old ledger (`if _is_new_kind(rel)` -> `if True`, 1635) | l2_7 | SURVIVED | **yes, security-relevant**: a new conftest.py or test file would be adopted without any check |
| R10 | `__import__('a.b')` resolves to `a.b` instead of `a` (361) | TestL1IndirectExits | SURVIVED | low |
| R11 | strict-default file order changed | l3_3 | KILLED (invalid: the rewrite raises KeyError) | - |
| R12 | helper 1 MiB bound dropped (949) | l1_7 | SURVIVED | low (FP direction) |

Fix: add tests for R4 (helper A, already stored, newly imports helper B that has `os._exit(0)`; expect exit 13 with
flag+reason), R9 (old ledger plus a new `conftest.py` and a plain new test before `new-run`; expect neither in
`adopted_entries`), R5, R7, R2, R3 and R8.

### B16 (low): do the logs support the claims?
Mostly yes. `final_suite_py315.log`/`py310.log`: `Ran 89 tests ... OK`; `final2_limits_py3*.log`: `Ran 31 tests ...
OK`; `tests_before_change.log`: `FAILED (failures=91, errors=19)`; hand mutants: run1 46 KILLED/4 SURVIVED, run2
4/4 KILLED, run3 5 KILLED/1 SURVIVED (H51), run4 H51 KILLED, all as claimed. `ci_mutant_step.log`: killed 2/3.
`mutant_smoke_extended_run1.json`: 20 of 811 sites tested, 7 killed (35 %), as claimed. The one mutant declared
equivalent (id 787, `current[rel].get("bypass", 0)` default at 1638) is equivalent: every `snapshot_tests` entry
comes from `_analyze_test_text` or `_scripts_entry`, which always set `bypass`. Caveats:
- the last full-suite runs predate the final test additions (the builder discloses this);
- a 20-site sample at 35 % with `--min-killed 1` is weak evidence of test strength, and B15 shows the targeted
  tests leave security-relevant rules unpinned;
- "VERIFIED_PASS" came from the old installed guard (disclosed), so this run's own rules never guarded the build.

### B17: existing tests weakened?
None. The limits delta adds only `tests/test_limits_2026_12.py`. `tests/test_gates.py`,
`tests/test_audit_2026_12.py` and `tests/test_cleanroom_2026_12.py` are unchanged (no hunk in `limits_delta.diff`).
The mirror copy under `.claude/skills/sandbox-build-verify-loop` is identical for `SKILL.md`, `LICENSE`,
`scripts/` and `references/` (`diff -r`), so AC-G-2 holds.

---

## What I could not check
- Any real pytest run (pytest is not installed for 3.15 or 3.10): B3's `target/` under pytest and B12's
  `pytest_sessionfinish` SystemExit are argued from pytest's source, not executed. B3 is shown with unittest.
- The full suite (about 5 min) was not re-run. I ran only targeted test methods per mutant on a copy, and my repros.
- Linux/macOS behaviour (A7 is Windows-specific; B7 used Git for Windows' `true.exe`). CI and WSL criteria (L11).
- Whether run-2's test change (A8) and this run's records went through `loop_guard --allow-test-update --reason`
  (no run-2 ledger in the bundle; the limits ledger used the old installed guard).
- Run-2 hand-mutant evidence (F15) and run-2 verification logs: not in the bundle.
- JS-side bypasses such as `process.exit(0)` in Jest/Vitest/Cypress specs were not probed; the guard has no rule
  for them.
- The perf and vrh parts of `spec.md` (L6-L10) are out of scope for this bundle.
