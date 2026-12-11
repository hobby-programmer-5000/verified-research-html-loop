# Build verification: `sandbox-build-verify-loop` (sbx)

Repository: `C:/Users/ckstn/gemini-skills/sandbox-build-verify-loop` (working tree only; nothing committed, pushed or
branched). Skill copy `.claude/skills/sandbox-build-verify-loop/` kept identical (SKILL.md, LICENSE, scripts/,
references/).

## Terminal status

**VERIFIED_PASS**: all 19 bugs reproduced and fixed with a regression test each (red on HEAD, green after), all
15 doc corrections applied, every gate below passes. Read the caveats in the last section before relying on it. The
main one is that the installed Python 3.10 passed 38/38 on the final run, but one older test timed out on 2 of 3
3.10 runs. That test times out on unmodified HEAD as well.

loop_guard (installed copy): ledger `loop_guard_sbx.json`, `init` before the first change, iteration 1 and
iteration 2 both `VERIFIED_PASS` (exit 0), 0 tampered tests, 0 regressions. 2 of 5 iterations used.

## AC table

Tests live in the new file `tests/test_audit_2026_12.py`, so the locked `tests/test_gates.py` is unchanged. Each test
name carries its AC id. Red/green: the new file run against `git archive HEAD` failed 22 of 22 checks (19 tests plus
more B3 subtests): 23 failures, at least one in every one of the 19 AC tests. The same file passes on the fixed
tree.

| AC | Test | Result |
| :--- | :--- | :--- |
| AC-sbx-B1 | `test_sbx_B1_new_test_files_are_bypass_checked_then_locked` | fixed: new test files/runner configs must pass the bypass checks (exit 13 otherwise); clean ones need no flag and are locked from the next record (user decision sbx-B1) |
| AC-sbx-B2 | `test_sbx_B2_missing_passed_check_is_regression_and_empty_record_refused` | fixed: earlier-passing check missing from a record -> exit 12 (`missing_checks`); empty record -> exit 4 `EMPTY_RECORD`, not written; `--allow-test-update` retires a removed check (user decision sbx-B2) |
| AC-sbx-B3 | `test_sbx_B3_skipif_pytestmark_and_assertion_drop_are_weakening` | fixed: skipif, `pytestmark`, `pytest.skip()`, `skipTest()`, assertion drop -> exit 13 even under `--allow-test-update` |
| AC-sbx-B4 | `test_sbx_B4_explicit_iteration_cannot_reset_the_cap` | fixed: `iteration = max(--iteration, ledger count + 1)` |
| AC-sbx-B5 | `test_sbx_B5_yaml_loader_positional_and_unsafe_variants` | fixed |
| AC-sbx-B6 | `test_sbx_B6_aliased_sinks_are_flagged` | fixed (import alias map) |
| AC-sbx-B7 | `test_sbx_B7_jsonc_config_files_pass_and_plain_json_stays_strict` | fixed (JSONC for tsconfig*, jsconfig, .vscode/*, .devcontainer/*, devcontainer.json, .eslintrc.json, *.jsonc) |
| AC-sbx-B8 | `test_sbx_B8_dotfiles_keys_and_jsx_are_checked_and_empty_run_is_not_pass` | fixed: secret/hygiene scan on every text file, `.jsx` delimiter check, 0 checked files -> exit 4 `NO_FILES_CHECKED` |
| AC-sbx-B9 | `test_sbx_B9_bin_and_env_source_dirs_are_checked` | fixed: `bin`/`obj` excluded only next to a .NET project, venvs by `pyvenv.cfg`; `excluded_dirs` in JSON |
| AC-sbx-B10 | `test_sbx_B10_classic_script_with_import_fails` | fixed: classic scripts checked as `.cjs` |
| AC-sbx-B11 | `test_sbx_B11_hex_secret_is_flagged` | fixed: hex threshold 3.0 bits/char |
| AC-sbx-B12 | `test_sbx_B12_setext_heading_is_not_a_conflict_marker` | fixed: only complete `<<<<<<<`/`=======`/`>>>>>>>` blocks |
| AC-sbx-B13 | `test_sbx_B13_regex_literals_and_verbatim_strings_balance` | fixed: JS/TS regex literals, C# `@"..."`/`@$"..."`/`$@"..."` |
| AC-sbx-B14 | `test_sbx_B14_utf16_powershell_and_pep263_python_decode` | fixed: BOM (UTF-8/16/32) and PEP 263 decoding |
| AC-sbx-B15 | `test_sbx_B15_absolute_source_never_writes_the_workspace` | fixed: absolute `--source` mapped into the sandbox, outside `--root` -> exit 4; writes are byte-exact |
| AC-sbx-B16 | `test_sbx_B16_dropped_not_mutant_survives_assertion_free_suite` | fixed: `not x` -> `not not x` |
| AC-sbx-B17 | `test_sbx_B17_bom_source_and_missing_runner` | fixed: utf-8-sig read; parse/launch failure -> exit 4 JSON |
| AC-sbx-B18 | `test_sbx_B18_run_and_mutant_smoke_resolve_path_launchers` | fixed: PATH/PATHEXT resolution of cmd[0] on Windows (`run` and mutant_smoke `--test-cmd`) |
| AC-sbx-B19 | `test_sbx_B19_browser_flags_keep_the_loopback_bypass` | fixed: emits `--proxy-bypass-list=127.0.0.1;localhost`. The repro's E2E part (headless Chrome + logging proxy) now shows `page served DIRECT; proxy saw []` |
| AC-sbx-P-2 | (doc) | doc changed: lit:11 and lit:21 (2-repeat threshold marked as this skill's choice) |
| AC-sbx-P-3 | (doc) | doc changed: lit:12 (gold-fix scope, OpenHands + Claude 3.7 Sonnet, SWE-bench-Live) and lit:22 (G2 = skill heuristic) |
| AC-sbx-P-12 | (doc) | doc changed: lit:15 (over-report race conditions, CWE-367 false positives) |
| AC-sbx-P-14 | (doc) | doc changed: lit:26 (1-refinement limit = skill's choice; 2604.13463 dropped from G6) |
| AC-sbx-P-15 | (doc) | doc changed: lit:27 (2610.33756 replaced by 2602.05868 and 2606.21397, both already cited in the file) |
| AC-sbx-P-17 | (doc) | doc changed: lit:13 and lit:28 (rationale from 2605.20744; reset untested) |
| AC-sbx-P-20 | (doc) | doc changed: lit:31 (2-round halt = skill heuristic; 2607.03223 dropped) |
| AC-sbx-P-21 | (doc) | doc changed: lit:32 (SWE-bench+, manual review against gold patch) |
| AC-sbx-P-22 | (doc) | doc changed: lit:38 (Bouzenia and Pradel (2025), "summarized in" 2602.04449; no new arXiv id added because the ledger has none for them) |
| AC-sbx-P-24 | (doc) | doc changed: lit:40 (exploit validation = future work; CPCV = skill's term) |
| AC-sbx-P-25 | (doc) | doc changed: lit:41 (raised for game environments) |
| AC-sbx-S-3 | (doc) | doc changed: cross-platform-sandbox.md:22 (Node 17, verbatim dns.lookup) |
| AC-sbx-S-4 | (doc) | doc changed: cross-platform-sandbox.md:27 and :36; code fixed as B19 |
| AC-sbx-C-7 | (doc) | doc changed: anti-reward-hacking.md section 4 lists the seven halts (13, 12, 16, 15, 11, 10, 14) |
| AC-sbx-C-8 | (doc) | doc changed: SKILL.md:5 (shellcheck removed, go/gofmt) |
| C-1 (UNVERIFIED) | none | left as is (literature_frontiers_2026.md:3, README, CONTRIBUTORS): goes into the report |
| M-1 (UNVERIFIED) | none | left as is (README.md:11 `~1.59x`): goes into the report |

Docs for changed behavior: SKILL.md (Tier 1 gate description, exit 4 `NO_FILES_CHECKED`, Tier 3 rules for new test
files (B1), missing checks and empty records (B2), assertion drop (B3), and the `--iteration` cap (B4)),
references/anti-reward-hacking.md (sections 1 and 4), and the README (`exit 12` line, plus the new test file in the
tree listing). The docstrings and `--help` of loop_guard.py, run_static_gates.py and mutant_smoke.py are updated too.

## Repro re-runs (copies of `probes/bugs_sbx/*.py` run from the scratchpad, so `probes/.../work/` was not touched)

All 19 reproduced on HEAD and show the expected behavior after the fix. For example:

- B1: before, exit 0 VERIFIED_PASS. After, exit 13 for `conftest.py` and `tests/test_000_bypass.py`.
- B2: before, exit 0 and exit 0. After, exit 12 (`api_auth`, `api_list`) and exit 4.
- B4: before, cycles 1 to 8 all exit 0. After, exit 14 from cycle 3.
- B8: before, explicit list exit 0 with checked_files 0. After, exit 3 with 5 files flagged.
- B15: before, FAIL with the workspace rewritten in CRLF. After, PASS with the workspace unchanged.
- B18: before, npm exit 4. After, exit 0 (11.19.1).
- B19: before, VIA-PROXY. After, DIRECT.

`B17_repro.py` itself crashes after the fix because it indexes an empty stderr. A copy with only that print made
tolerant shows BOM -> exit 0 PASS and missing runner -> exit 4 JSON.

## Gates (commands and observed results)

| Gate | Command | Result |
| :--- | :--- | :--- |
| Installed static gate | `python -X utf8 -B ~/.claude/skills/sandbox-build-verify-loop/scripts/run_static_gates.py --strict-security README.md SKILL.md .github/workflows/ci.yml references scripts tests .claude/skills/sandbox-build-verify-loop` | PASS, 24 files, 0 errors |
| CI: copy check | `git diff --no-index --exit-code` for SKILL.md, LICENSE, scripts, references | identical |
| CI: repo static gate | `python -X utf8 -B scripts/run_static_gates.py --strict-security .` | PASS, 29 files |
| CI: unit suite (3.15) | `python -X utf8 -B -m unittest discover -s tests -v` | 38 tests OK (was 19 before) |
| CI: mutant step | `python -X utf8 -B scripts/mutant_smoke.py --root . --source scripts/loop_guard.py --test-cmd "python -m unittest tests.test_gates.TestLoopGuard tests.test_audit_2026_12.TestLoopGuardAudit" --max-mutants 3 --min-killed 1 --timeout 180` | PASS 3/3 killed (see the ci.yml note) |
| Suite on Python 3.10 | installed `cpython-3.10-windows-x86_64-none/python.exe -X utf8 -B -m unittest discover -s tests` | Final run: 38 tests OK (211 s). Two earlier runs: 37/38. The one failure is `test_gates.TestV21Hardening.test_mutant_smoke_extended_operators_catch_off_by_one_and_dropped_not`, a `TimeoutExpired` from the 30 s `_py` budget. Unmodified HEAD fails the same way under this 3.10 (47 s). Cause: this 3.10 install has no bytecode for parts of its stdlib (`import unittest` takes 0.87 s under `-B`, about 2.2 s per mutant run). |
| Suite on Python 3.10, bytecode-cached copy | same command with a scratch copy of that 3.10.21 runtime after `compileall` of its Lib (the installed runtime was not modified) | 38 tests OK |
| Mutant smoke, extended | installed `mutant_smoke.py --extended-operators --max-mutants 30 --timeout 400 --json`, test commands `python -m unittest -f <tests for that script>` | see below |

Mutant smoke (30 of the pool each; all verdicts PASS):

| Script | Sites | Killed / tested | Survivors in changed code | Handling |
| :--- | :-: | :-: | :--- | :--- |
| loop_guard.py | 328 | 12/30 and 22/30 (two overlapping runs, see caveats) | id 11 (`skipTest` -> `return False`), id 124 (EMPTY_RECORD JSON `exit_code` 4 -> 3); id 169 (`.get("weak_patterns", 0)` 0 -> -1) | tests added (B3 `skip_test` variant, B2 asserts `exit_code`); both now killed when applied by hand. id 169 is on an unchanged line and is equivalent: snapshot entries always carry `weak_patterns`. |
| sandbox_harness_probe.py | 85 | 10/30 | ids 41, 43 (`cmd[0]` -> `cmd[-1]` in the new PATH resolution) | B18 test now passes a trailing `sub/arg` / `-v` argument; both killed when applied by hand |
| run_static_gates.py | 555 | 12/30 | ids 25, 44 (JSONC comment scanner), 82 (conflict line numbers), 119 (regex keyword slice), 176/214 (C# `$@` bounds), 554 (text-mode `NO_FILES_CHECKED`) | tests added for 25, 44, 82, 119, 554, each killed when applied by hand. The dead `$@"` branch (214) was removed and the `@"` test rewritten with `startswith` (176), and the C# test now covers `$@"` and `@$"`. |
| mutant_smoke.py | 230 | 11/30 | none | Every survivor is on an unchanged line (main guards, CLI defaults, `_run_test_cmd` timeout code, Windows quote stripping) |

The survivors on unchanged lines are pre-existing coverage gaps. They are out of scope for this change.

## Changed files

- `scripts/loop_guard.py`, `scripts/run_static_gates.py`, `scripts/mutant_smoke.py` and
  `scripts/sandbox_harness_probe.py`, each with the same change in its `.claude/skills/...` copy.
- `SKILL.md`, `references/anti-reward-hacking.md`, `references/cross-platform-sandbox.md` and
  `references/literature_frontiers_2026.md`, each with the same change in its copy.
- `README.md`.
- `.github/workflows/ci.yml`.
- New: `tests/test_audit_2026_12.py`.

## Open points and caveats

1. **ci.yml changed.** The CI mutant step samples 3 evenly spread sites. After the fixes, those sites fell on new
   code that `TestLoopGuard` alone does not exercise, so the step failed locally (0/3 killed, where HEAD had 1/3). The
   step's test command now also runs `tests.test_audit_2026_12.TestLoopGuardAudit`, which adds tests and removes
   none. It also gets `--timeout 180`, because the combined baseline is longer than the default 20 s. With both
   changes the step passes 3/3.
2. **Python 3.10 on this host.** See the gates table. The final run on the installed 3.10 passed 38/38, but the same
   test timed out in 2 of 3 runs, depending on machine load. This is an environment problem, not a code problem:
   unmodified HEAD fails identically. The locked test's 30 s budget was not raised, because that would need
   `--allow-test-update` on a locked file. GitHub's 3.10 runners ship a compiled stdlib, so CI is unlikely to hit it,
   but that is not verified here.
3. **Mutant counts are noisy.** By mistake, two copies of my mutant script ran at the same time, and other agents'
   mutant runs shared the machine. The loop_guard run therefore has two results, 22/30 and 12/30, for the same 30
   sites. Survivors are reliable, because a test failing under load can only produce false kills, so the table uses
   the union of survivors. The duplicate copy was stopped.
4. **Diff scope.** The loop_guard record warns that 5 files and about 600 LOC exceed the recommended per-cycle cap
   of 2 files and 100 LOC. That size is what the brief asks for: 19 bugs across 4 scripts. Each hunk maps to one AC.
5. **Loophole left by design.** Under `--allow-test-update`, deleting a whole locked test file is still accepted, as
   it was before. Only edits that drop assertions or add bypass patterns are refused. A deleted file's checks
   disappearing from the record is still caught by B2 unless `--allow-test-update` retires them.
6. **B19 choice.** The flag list now emits the explicit `--proxy-bypass-list=127.0.0.1;localhost` that the verdict
   suggests, rather than `--no-proxy-server`, so a proxy the user configured for external hosts keeps working.
