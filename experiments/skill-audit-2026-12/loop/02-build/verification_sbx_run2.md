# Build verification, run 2: `sandbox-build-verify-loop` (sbx)

Repository: `C:/Users/ckstn/gemini-skills/sandbox-build-verify-loop` (working tree only; nothing committed, pushed or
branched). Skill copy `.claude/skills/sandbox-build-verify-loop/` kept identical (SKILL.md, LICENSE, scripts/,
references/). Input: `cleanroom_run1/triage_sbx.md` (F1-F15) and `cleanroom_run1/review_sbx.md`. Run 1 files
(`verification_sbx.md`) were not changed.

## Terminal status

**VERIFIED_PASS**: all 15 findings reproduced on the pre-run-2 tree and fixed, each with a test tagged
`RV-sbx-F<n>` (red on the pre-run-2 tree, green now). The user decisions for F1/F13, F2, F3, F4 and F12 are implemented
and documented in SKILL.md and references/anti-reward-hacking.md. One finding came out of the mutant gate itself: a
`.cmd` launcher whose own path holds `&` or `%` (mutant 122, fixed with F11). The suite is 58 tests (38 before) and
passes on Python 3.15 and on the installed Python 3.10. Read the open points at the end before relying on it.

loop_guard (installed copy): ledger `loop_guard_sbx.json`, `new-run --reason loop/02-build/cleanroom_run1/triage_sbx.md`
before the first change (run 2, 24 carried checks, 1 locked file). Iteration 1: exit 12 `REGRESSION_DETECTED` (the full suite failed on a renamed gate; fixed by
keeping the public gate name `node --check`). Iteration 2 (final tree): exit 0 `VERIFIED_PASS`, 40 checks passed
(the 24 carried ones plus `rv_sbx_f1`..`rv_sbx_f15` and `unittest_full_58`), 0 regressions, 0 tampered tests,
`--diff-files 11 --diff-loc 1669`, with the warning that 11 files exceed the scope cap (see open point 8). 2 of 5
iterations used.

## Finding table

Tests live in the new file `tests/test_cleanroom_2026_12.py`, so the locked `tests/test_gates.py` is unchanged. Each
test name and docstring carries its `RV-sbx-F<n>` tag. Red/green: the new file (as it stood after the first hand-mutant pass) run against the pre-run-2 tree
(`git archive HEAD` plus `cleanroom_run1/diffs/sandbox-build-verify-loop.diff`, byte-checked against a snapshot of
`scripts/` taken before the first edit) gave 36 failures and 17 errors, at least one in every F1-F14 test. The two
F15-only tests (`..._F15_hex_threshold_and_non_hex_values`, `..._F15_jsonc_escapes_and_relative_imports`) pass on
the old tree by design: they pin existing behavior and are red only under the mutants listed in the mutant section.

| Finding | Test (`tests/test_cleanroom_2026_12.py`) | Result |
| :--- | :--- | :--- |
| F1 (user decision) | `test_rv_sbx_F1_bypass_in_new_files_is_refused_even_with_flag_and_reason`, `test_rv_sbx_F1_F13_new_runner_configs_need_flag_and_reason_and_are_locked_at_once` | fixed: new runner configs (conftest.py, pytest.ini, .pytest.ini, pytest sections of setup.cfg/tox.ini/pyproject.toml, jest/vitest/mocha/karma configs, `package.json` `"jest"`) need `--allow-test-update` plus `--reason`, and are locked at once. Bypass detection resolves import aliases on the AST: `import os as o; o._exit(0)`, `from os import _exit`, `raise SystemExit(0)`, `from pytest import exit as stop_run`, `sys.exit` aliases, `exitstatus`/`testsfailed` overrides, `outcome="passed"`, AlwaysEqual, JS `.only`/`fit`, `--collect-only` -> exit 13 even with flag and reason. Control `sys.exit(main())` stays accepted. New test files still need no flag. |
| F2 (user decision) | `test_rv_sbx_F2_retire_is_needed_per_check_and_per_deleted_file`; run-1 `test_sbx_B2_...` updated to `--retire api_list` | fixed: a missing earlier-passing check or a deleted locked test file is exit 12/13 unless named in `--retire` (repeatable). `--allow-test-update` alone no longer retires anything. Unknown `--retire` names -> exit 4 `UNKNOWN_RETIRE`, nothing written. Retired names are stored in the entry (`retired_checks`, `retired_test_files`). |
| F3 | `test_rv_sbx_F3_commented_out_assertion_counts_as_removed`, `test_rv_sbx_F3_old_ledger_entries_are_compared_the_old_way` | fixed: Python assertions counted on the AST, JS/TS with a comment/string/regex-aware stripper. Entries carry `"v": 2`; older entries are compared with the old regex count, so an existing ledger does not trip. |
| F4 (user decision) | `test_rv_sbx_F4_conditional_skips_need_no_flag_unconditional_need_flag_and_reason` | fixed: conditional skips in a new file (skipIf/skipUnless with a condition, `pytest.skip` inside if/else/except/IfExp/BoolOp, `importorskip`, JS skips under a condition or in an if/else/catch/case block) need no flag. Unconditional skip/xfail/`it.todo`/`test.todo` are accepted with `--allow-test-update` plus `--reason`. A `conftest.py` runslow hook is conditional; an unconditional `pytest.skip` in a conftest is a bypass. |
| F5 | `test_rv_sbx_F5_conda_prefix_env_is_excluded` | fixed: a directory with `conda-meta/` is excluded like a venv (`pyvenv.cfg`). |
| F6 | `test_rv_sbx_F6_jsx_text_and_markup_are_not_code` | fixed: `.jsx`/`.tsx` JSX text and attribute strings are blanked before the delimiter check (recursive element parser with rollback). Valid: apostrophes, parens, fragments, generics, attribute strings, block/return/spread, regex in `.ts`. Still caught: broken TSX, bad generic, unclosed element. Corpus check: 400 real `.tsx`/`.jsx` files under the user profile, 398 pass before and after, 2 former false positives now pass, 0 new failures. |
| F7 | `test_rv_sbx_F7_classic_script_uses_the_classic_grammar` | fixed: classic `<script>` is checked with `vm.Script` (script grammar, so `const module`/`const exports` pass, top-level `return`/`import` fail). Gate name stays `node --check`, which the locked `test_gates` html test expects. |
| F8 | `test_rv_sbx_F8_F15_lone_conflict_markers_are_reported` | fixed: a lone `<<<<<<<` or `>>>>>>>` line is reported; a lone `=======` stays a setext underline. |
| F9 | `test_rv_sbx_F9_latin1_env_is_scanned_and_oversized_file_is_reported` | fixed: unknown-type text falls back to Latin-1 and is scanned; UTF-32 by BOM; an unknown file over the size cap gives an `unscanned_large_file` warning instead of a silent skip. |
| F10 | `test_rv_sbx_F10_build_dirs_are_excluded_only_at_root_or_as_build_output` | fixed: `build`/`dist`/`target`/`out` excluded only at the target root, or deeper when they have no `__init__.py`. |
| F11 | `test_rv_sbx_F11_cmd_launcher_metacharacters_are_refused` (Windows only) | fixed: `& \| < > ^ %` and CR/LF in arguments to a `.cmd`/`.bat` launcher, or in the launcher's own path (found through mutant 122, see below), are refused (harness `run` exit 4 JSON; mutant_smoke exit 4). |
| F12 | `test_rv_sbx_F12_holdout_only_record_is_refused` | fixed: a record with only hold-out checks -> exit 4 `EMPTY_RECORD`. |
| F13 | `test_rv_sbx_F13_readme_documents_no_files_checked`, plus the F1_F13 config test | fixed: README lists exit 4 `NO_FILES_CHECKED`; runner configs locked (see F1). |
| F14 | `test_rv_sbx_F14_ci_mutant_timeout_is_justified` | kept `--timeout 180`, with a ci.yml comment: the step's test command took 17 s on 3.15 and 40 s on 3.10 locally (default 20 s), and a TIMEOUT never counts as a kill. |
| F15 | `test_rv_sbx_F15_retired_check_is_rearmed_and_new_run_drops_it`, `..._F15_hex_threshold_and_non_hex_values`, `..._F15_jsonc_escapes_and_relative_imports`, the F8_F15 test | fixed: tests for the reviewer's surviving mutants; see the mutant section. |

Docs for changed behavior: SKILL.md (map rows, Tier 1 gate notes, Tier 3 rules for EMPTY_RECORD, exit 13, new test
files, runner configs, bypass patterns, `--retire`), references/anti-reward-hacking.md (section 1: config list,
AST/comment-aware counting, deletion needs `--retire`, "Files added after init" decisions; section 4: `--retire`,
EMPTY_RECORD), references/cross-platform-sandbox.md (BatBadBut bullet, incl. the launcher path), README.md (exit 4 `NO_FILES_CHECKED`,
exit 12 `--retire`, diff-scope wording, new test file in the tree). Script docstrings and `--help` updated.

## Repro re-runs (reviewer's `repro_sbx/` scripts, scripts folder as argv[1])

All findings reproduced on the pre-run-2 tree. After the fix:

- `r_loopguard.py`: the 4 B1-gap cases exit 13. False-positive cases: `skipUnless` 0, `importorskip` 0, per-param
  xfail 13 without a reason and 0 with flag plus reason (user decision), hold-out only 4.
- `v2/r_lg2.py`: 1c (deleted file) 13; 2 (commented-out assert) 13; 3 (rename) 13 until `--retire`; 4 (`it.todo`
  without reason) 13; 5 (`jest.config.mjs`, `vitest.config.mts`) 13.
- `r_gates.py`: conda PASS; `Paren.jsx` PASS; stray `<<<<<<<` exit 2; Latin-1 `.env` exit 3 (aws_access_key);
  `src/mypkg/build` exit 1 (checked); classic top-level `return` exit 1; other cases unchanged.
- `tsx/` and `v2/jsx/` fixtures: all PASS.
- `r_launch.py`: both injection arguments exit 4.

## Gates (commands and observed results)

| Gate | Command | Result |
| :--- | :--- | :--- |
| Installed static gate | `python -X utf8 -B ~/.claude/skills/sandbox-build-verify-loop/scripts/run_static_gates.py --strict-security README.md SKILL.md .github/workflows/ci.yml references scripts tests .claude/skills/sandbox-build-verify-loop` | PASS, 25 files, 0 errors |
| CI: copy check | `git diff --no-index --exit-code` for SKILL.md, LICENSE, scripts, references | identical |
| CI: repo static gate | `python -X utf8 -B scripts/run_static_gates.py --strict-security .` | PASS, 30 files |
| CI: unit suite (3.15) | `python -X utf8 -B -m unittest discover -s tests -v` | 58 tests OK (151 s); 38 before run 2 |
| CI: mutant step | `python -X utf8 -B scripts/mutant_smoke.py --root . --source scripts/loop_guard.py --test-cmd "python -m unittest tests.test_gates.TestLoopGuard tests.test_audit_2026_12.TestLoopGuardAudit" --max-mutants 3 --min-killed 1 --timeout 180` | PASS, 1/3 killed (minimum 1); see the mutant section |
| Suite on Python 3.10 | `cpython-3.10-windows-x86_64-none/python.exe -X utf8 -B -m unittest discover -s tests` | 58 tests OK (323 s). The run-1 timeout flake in `test_mutant_smoke_extended_operators...` did not occur in the two full 3.10 runs of run 2 (57/57 before the last tests were added, then 58/58). |
| Mutant smoke, extended | installed `mutant_smoke.py --extended-operators --max-mutants 30 --timeout 600 --json`, test commands `python -m unittest -f <tests for that script>` | see below |

## Mutants

Installed `mutant_smoke.py --extended-operators --max-mutants 30 --timeout 600 --json`, one script at a time (no
overlapping runs), test command `python -m unittest -f <test classes for that script>` from `test_gates.py`,
`test_audit_2026_12.py` and `test_cleanroom_2026_12.py`. All four verdicts PASS. The runs used the tree before the
last tests below were added; each survivor on a changed line was then applied by hand against the final tests.

| Script | Sites | Killed / tested | Survivors on changed lines | Handling |
| :--- | :-: | :-: | :--- | :--- |
| loop_guard.py | 508 | 16/30 | 19 (`//` vs `/*` swapped in the JS stripper), 72 (`j < n` -> `j <= n` at EOF), 89 (`rsplit(".", 1)` -> `0` in `_terminal`), 211 (`conditional_skips` 0 -> 1 in the unparsable-file fallback), 333 (`.get("weak_patterns", 0)` -> 1) | tests added: F3 `js_legit_comment` and `js_regex_at_eof` cases, F4 `aliased_skip` case, `test_rv_sbx_F3_unparsable_python_test_falls_back_to_text_count`; 19, 72, 89, 211 killed by hand. 333 is a moved, unchanged line and equivalent: every version of loop_guard writes `weak_patterns` into each entry. |
| run_static_gates.py | 774 | 15/30 | 323 (`k >= 0` -> `k > 0` in the JSX keyword check), 350 (`nl == -1` -> `-2` for a `//` comment at EOF), 376 (escape skip `k += 1` -> 2), 456 (`return -1` -> `-2` in `parse_element`) | F6 cases `TopAwait.jsx`, `Tail.jsx`, `Esc.jsx` added; 323, 350, 376 killed by hand. 456 is equivalent: every caller tests only the sign (`end < 0`, `end > 0`). |
| sandbox_harness_probe.py | 101 | 14/30 | 55 (JSON `exit_code` 4 -> 5), 59 (`ensure_ascii` False -> True) | F11 test now asserts `status` and `exit_code` in the JSON. 59 is equivalent: both encodings decode to the same JSON value. |
| mutant_smoke.py | 237 | 10/30 | 122 (`cmd[1:]` -> `cmd[0:]` in the metacharacter check) | Not equivalent, and it showed a gap: a launcher in a folder named `a&b` is split by cmd.exe (checked by hand: Windows reports that `...\a` is not a command). Fixed in both scripts: the launcher path is checked too. F11 test adds an `R&D` folder case for `run` and mutant_smoke; the old `cmd[1:]` form is killed by hand in both scripts. |

The other survivors are on unchanged lines (timing rounding, CLI defaults, error-message constants, Windows quote
stripping, the sampling step). They are pre-existing coverage gaps and out of scope.

CI mutant step: 1/3 killed (minimum 1), survivors id 0 and 83 of the standard pool. That step's test command
(`TestLoopGuard` plus `TestLoopGuardAudit`) does not include the new `TestLoopGuardReview` class; the step passes as
specified, and the extended run above covers loop_guard with all three test classes.

Hand mutants on the changed lines (`$S/hand_mutants.py`, one mutant at a time, script restored after each; the
targeted test classes run with `-f`): 59 in the first pass plus 4 harness mutants. All killed except the ones below.

| Mutant | Change | Handling |
| :--- | :--- | :--- |
| L2 | `from pytest import exit` alias not resolved | survived first pass; `from pytest import exit as stop_run` case added; killed |
| L19 | config edit accepted without `--reason` | survived; flagged-edit-without-reason case added; killed |
| L30, L31 | BoolOp / IfExp not treated as conditional | survived; `skip_in_or`, `skip_in_ifexp` cases added; killed |
| L37 | JS `{` block tracking disabled | survived; `js_if_block` case now has a statement between `if {` and `it.skip`, so only block tracking makes it conditional; killed |
| G12, G16 | JSX attribute string / block body not blanked | survived; `AttrStr.jsx`, `Block.jsx` added; killed |
| N6 | JSONC string scanner ignores `\"` | survived; fixture changed to `"say \" // not a comment"`, so the mutant ends the string early and reads `//` as a comment; killed |
| L39 | `_qualname` returns `"x"` instead of `""` for an unresolvable node | equivalent: the result is only compared against fixed dotted-name sets, and `"x"` is in none of them |
| G13 | classic-script temp file suffix `.js` -> `.cjs` | equivalent: `vm.Script` reads the text; the suffix is never used for module detection |
| M11 | `if sep >= 0 and end >= 0` -> `if end >= 0` in `_conflict_blocks` | equivalent: `end` is only assigned in the `elif sep >= 0` branch, so `end >= 0` implies `sep >= 0` |
| M26 (reviewer) | restore step in mutant_smoke | equivalent: the restored bytes are never executed; the next mutant overwrites them before the test runs |

## Changed files

Compared with the pre-run-2 tree (changed lines, `git diff --numstat --ignore-cr-at-eol`):

- `scripts/loop_guard.py` 710, `scripts/run_static_gates.py` 253, `scripts/sandbox_harness_probe.py` 25,
  `scripts/mutant_smoke.py` 22, each with the same change in its `.claude/skills/...` copy.
- `SKILL.md` 18, `references/anti-reward-hacking.md` 15, `references/cross-platform-sandbox.md` 1, each with the same
  change in its copy.
- `README.md` 9, `.github/workflows/ci.yml` 3, `tests/test_audit_2026_12.py` 5 (B2 test uses `--retire`).
- New: `tests/test_cleanroom_2026_12.py` (608 lines).

Total: 11 files and about 1,670 lines, not counting the 7 mirrored copies.

## Open points and caveats

1. **Per-param xfail needs a reason.** `pytest.param(..., marks=pytest.mark.xfail)` in a new file is unconditional,
   so it is accepted only with `--allow-test-update` plus `--reason` (user decision F4). That is friction for a
   common, legitimate pattern.
2. **Configs not tracked.** `package.json` `"scripts.test"`, `vite.config.*` (an inline vitest `test` block),
   `playwright.config.*` and `cypress.config.*` are not runner configs in loop_guard's list. A new one is accepted
   without a flag.
3. **Legacy pyproject entries.** Ledgers written before run 2 hold `pyproject.toml`/`setup.cfg`/`tox.ini` as
   whole-file entries; those are compared by whole-file sha (any edit needs `--allow-test-update`), not by pytest
   section, until the next new-run snapshot.
4. **Tampered record still locks clean new files.** When a record is refused for tampering, clean new test files in
   the same record are still locked. That is stricter, not looser, but it means a follow-up edit to such a file needs
   `--allow-test-update`.
5. **Bypass detection is pattern-based.** Aliases are resolved for imports in the same file only. Indirect calls
   (`getattr(os, "_exit")`, a helper in another module, `exec` of a string) are not caught.
6. **CI timeout.** `--timeout 180` stays, with the reason in a ci.yml comment (F14).
7. **Platforms.** Everything ran on Windows 10 only. F11 is Windows-only by nature; the rest is untested on Linux and
   macOS.
8. **Diff size.** loop_guard.py alone is about 710 changed lines; the loop_guard record warns about the diff-scope
   cap. Each hunk maps to one finding, but a reviewer should read loop_guard.py as a rewrite of the test-integrity
   part.
