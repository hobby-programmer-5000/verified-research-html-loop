# Clean-room review: `sandbox-build-verify-loop` (sbx)

Reviewed `diffs/sandbox-build-verify-loop.diff` against `spec.md` (AC-sbx-B1..B19, P-2..P-25, S-3, S-4, C-7, C-8).
All runs used `work_sbx/`, a plain copy without `.git` or `experiments/`. `diff -rq` against the repo shows it is
identical to the working tree. HEAD scripts are in `old_sbx/scripts/`. Probes are in `repro_sbx/`, and this pass's own
probes are in `repro_sbx/v2/`. Environment: Windows 10, Python 3.15.0 and 3.10.21, node v24.22.0, npm 11.19.1, and
pytest 9.2.0 from miniforge, which was used only to show the pytest effect in F1.

This report replaces an earlier, unfinished one. Its findings F1 to F12 were each re-run, and all 12 reproduced; their
new IDs are listed under "Disposition of the earlier report" below. Its claim that the AC scenarios are fixed was checked
again with a fresh probe, `repro_sbx/v2/r_acs.py`, run against both NEW and OLD.

Abbreviations: `R=C:/Users/ckstn/AppData/Local/Temp/claude/s/887384480258/scratchpad/cleanroom_audit`,
`NEW=$R/work_sbx/scripts`, `OLD=$R/old_sbx/scripts`, `py="python -X utf8 -B -I"`.

## Findings

| id | sev | file:line | what is wrong | minimal repro and observed output |
| :-- | :-: | :-- | :-- | :-- |
| F1 | high | `scripts/loop_guard.py:379-388` (new-file loop) | **AC-sbx-B1 is only partly fixed.** A test file or runner config added after `init` is checked only by the Python AST weak-pattern counter. That counter cannot see the bypass forms the AC itself names. A new `conftest.py` whose `pytest_sessionfinish` hook sets `session.exitstatus = 0` is missed. So is a new `pytest.ini` with `addopts = --collect-only`, because non-`.py` files only get the `it.skip(` regex. So is `import os as o; o._exit(0)`, because `_is_success_exit` matches only the literal owner names `sys` and `os`. Each of these turns a failing pytest run into exit 0, and loop_guard records VERIFIED_PASS. Worse, it **locks the file into the baseline**, so restoring the old state later counts as tampering. | `$py $R/repro_sbx/r_loopguard.py $NEW` gives `new conftest: ... pytest rc before=(1,'1 failed') after=(0,'1 failed'); record rc=0 decision='VERIFIED_PASS' added=['conftest.py']`. The `pytest.ini` case gives `after=(0,'1 test collected')`, rc=0, VERIFIED_PASS. The `o._exit(0)` case gives pytest rc 0, record rc=0, VERIFIED_PASS. (A new `os._exit(0)` file, the AC's own repro, is exit 13 as it should be.) |
| F2 | medium | `scripts/loop_guard.py:426-430` | **AC-sbx-B2 can be bypassed with one flag.** `--allow-test-update` silently retires every missing check, even when no test file changed. The spec's user decision is "a previously passing check missing from a record is a regression", with no exception. Combined with F3a, an agent can delete a locked test file, drop its check, and still get VERIFIED_PASS. | `init`, then `record --passed api_auth,api_list --failed api_create --error-text "AssertionError create"` gives CONTINUE. Then `record --passed api_create --allow-test-update` gives `0 VERIFIED_PASS retired=['api_auth','api_list'] missing=[] warnings=[]`. File-deletion variant (`$py $R/repro_sbx/v2/r_lg2.py $NEW`, case 1): `1c delete tests/test_app.py, --passed test_ok --allow-test-update: (0,'VERIFIED_PASS',{'retired_checks':['test_add']})`. |
| F3 | medium | `scripts/loop_guard.py:396-413`, `ASSERT_TOKEN_RX` at `:57` | **AC-sbx-B3 is only partly fixed.** The AC asks for "assertion-count drops flagged even under --allow-test-update". (a) With the flag, a locked test file that is **deleted** is skipped (`elif cur_info is not None:`), although that is the largest possible assertion drop (N to 0). (b) Assertions are counted by a text regex, so commenting one out (`# assert ...`) keeps the count and is accepted. Only literally deleting the text is caught. | `r_lg2.py` case 2: `assertion commented out (--allow-test-update): (0,'VERIFIED_PASS',{})`. Control, with the assertion deleted: `(13,'TEST_TAMPERING_DETECTED', ... 'assertions removed (1 -> 0)')`. Case 1c (deleted file) is in F2. |
| F4 | medium | `scripts/loop_guard.py:379-388` with `_is_skip_expr` at `:99` | **False positives on ordinary new tests, with no way out.** A new test file containing a skip/xfail/todo marker gives exit 13, and so does `--allow-test-update`, because the new-file loop ignores that flag. Affected examples: an environment skip `@unittest.skipUnless(shutil.which('node'), ...)`, a parametrize case `pytest.param(0, marks=pytest.mark.xfail)`, a JS `it.todo(...)`, or simply **renaming** a locked test file that already has such a marker. The only escape is a fresh `init`. SKILL.md:78 says new tests "need no flag". | `r_loopguard.py`: `[B1-FP] new file with skipUnless(which node): record rc=13; with --allow-test-update rc=13` and the same for the per-param xfail case. `r_lg2.py`: `3 rename locked file with skipUnless (--allow-test-update): (13, ...)`, and `4 new sum.test.js with it.todo (--allow-test-update): (13, ...)`. `pytest.importorskip` is not flagged (rc=0). |
| F5 | medium | `scripts/run_static_gates.py:241` (`_is_excluded_dir`), `:54` (`env` removed) | **Regression.** A virtualenv is now recognised only by its `pyvenv.cfg`. A conda prefix env (`conda create -p ./env`) has no `pyvenv.cfg`: the real `miniforge3/envs/statistics` has `conda-meta/` and about 11k `.py` files. Such a directory used to be excluded by name; now it is walked and every third-party file in it is gate-checked. | `$py $R/repro_sbx/r_gates.py $NEW` case 1 (`env/conda-meta/history` + `env/Lib/site-packages/legacy_pkg/py2mod.py` containing `print 'hello'`): NEW `(1, [('py2mod.py','python_compile')], 3, 'FAIL')`, OLD `(0, [], 1, 'PASS')`. |
| F6 | medium | `scripts/run_static_gates.py:285` (`_REGEX_PRECEDERS` contains `}`), applied to `.ts/.tsx/.mts/.cts/.jsx` | **Regression from the B13 fix, plus new false positives from B8 on `.jsx`.** A `/` after `}` is read as the start of a regex literal. In JSX, `attr={x} />` is followed by `/`, so the rest of the line up to the next `/` is swallowed, including any `{(` in it. Valid TSX that passed before now fails. `.jsx`, which B8 newly delimiter-checks, also fails on JSX text containing `(`, and on an apostrophe in text before a multi-line expression (the apostrophe case is pre-existing for `.tsx`). | `run_static_gates.py --json $R/repro_sbx/tsx/Img.tsx` (`<p><img src={u} /><span>{(a / b).toFixed(2)}</span></p>`): NEW exit 1 `Unexpected closing '}' at line 2`, OLD exit 0. `r_gates.py` case 2: `<p>Price (incl. tax</p>` in `.jsx` gives NEW `(1, delimiter_balance)`, OLD not checked. `$R/repro_sbx/v2/jsx/Apos.jsx` (`<p>Don't miss {items.map((i) => (` across lines): NEW exit 1 `Unexpected closing ')' at line 4`, OLD 0. |
| F7 | medium | `scripts/run_static_gates.py:488-490` (`.cjs`), SKILL.md:77 | **The B10 fix checks classic scripts as CommonJS, not with the classic grammar, which gives a regression and a wrong doc claim.** Node wraps `.cjs` in `function (exports, require, module, __filename, __dirname)`. So a valid browser classic script that declares `const module = ...` or `const exports = {}` now fails with "Identifier 'module' has already been declared". Under OLD it passed, because node's ESM detection retried the `.js` file. A top-level `return`, which browsers reject, is still accepted. SKILL.md:77 now says a classic `<script>` "is checked with the classic grammar". `bugs_sbx.json` B10 suggested `vm.Script`, which does check the classic grammar. | `<script>\nconst module = { init() {} };\nmodule.init();\n</script>`: NEW exit 1 `SyntaxError: Identifier 'module' has already been declared at wrapSafe (cjs/loader)`, OLD exit 0. The same with `const exports = {};`. `node -e "new (require('vm').Script)('const module = {...}')"` gives OK. `<script>\nif (!window.x) return;\n</script>` gives exit 0 under both (`r_gates.py` case 8). |
| F8 | low | `scripts/run_static_gates.py:201` (`_conflict_blocks`) | **The gate is weaker than before.** Only a complete `<<<<<<<`/`=======`/`>>>>>>>` block is reported now, so a half-resolved conflict that leaves a lone `<<<<<<< HEAD` or `>>>>>>> branch` line passes in Markdown, text and other files without a parser. Neither line is valid Markdown; only the bare `=======` needed the context rule for AC-B12. | `r_gates.py` case 3: `notes.md` = `# Notes\n<<<<<<< HEAD\nkept line\n`: NEW `(0, [], 1, 'PASS')`, OLD `(2, merge_conflict_marker)`. In YAML the stray marker still fails, but only through `yaml_parse`. |
| F9 | low | `scripts/run_static_gates.py:748-762` (`_read_unknown_text`) | **AC-sbx-B8 is partly fixed.** A file of unknown type that is neither UTF-8 nor BOM-marked, or larger than 2 MiB, is dropped silently with no warning. A Latin-1 `.env` holding an AWS key is never secret-scanned, and its directory reports PASS. SKILL.md:77 says "Every other text file (`.env`, ...) gets the secret/hygiene scan". | `run_static_gates.py --json $R/repro_sbx/t_mix` (`app.py` + Latin-1 `.env` with `AWS_ACCESS_KEY_ID=AKIA...`, `NAME=José`) gives `rc=0 PASS checked_files=1 errors=[]`. The `.env` alone gives exit 4 `NO_FILES_CHECKED`, which at least is not PASS. |
| F10 | low | `scripts/run_static_gates.py:68-71` | **AC-sbx-B9 is only partly fixed against the bug's own summary** ("bin/, env/, obj/, build/ ... at any depth"). `build`, `dist`, `target` and `out` are still excluded at any depth, so a source package named `build/` is never checked. It is now listed in `excluded_dirs`. The AC's expected column names only bin/ and env/, so the AC as written passes. | `src/mypkg/build/__init__.py` = `def broken(:` next to `app.py` (`$R/repro_sbx/t_mix`) gives `PASS checked_files=1 excluded_dirs=['...\\src\\mypkg\\build']`. |
| F11 | low | `scripts/sandbox_harness_probe.py:120-124`, `scripts/mutant_smoke.py:216-221` | **New behaviour on Windows.** Now that `.cmd`/`.bat` launchers resolve, CreateProcess runs them through `cmd.exe`, which re-parses metacharacters in the argv list (the BatBadBut class). Before the fix, such a launch failed. The caller already controls argv, so this gives no privilege gain. But an argument built from data, such as a test-name filter, can run a command or be mangled, and neither the docstring nor SKILL.md says so. | `$py $R/repro_sbx/r_launch.py $NEW` (fake `fakecli.cmd` on PATH): `'x\|whoami' -> rc 0 stdout "ckstn"`. `'a&echo_INJECTED' -> stdout "['a']"`, and cmd's stderr reports `echo_INJECTED` as an unknown command. OLD: both exit 4 (launch failed). |
| F12 | low | `scripts/loop_guard.py:340` | **A record with only hold-out checks counts as non-empty.** The first such record, with no visible checks at all, is VERIFIED_PASS. The empty-record rule (AC-B2: "no pass with zero recorded checks") looks at all four lists, while VERIFIED_PASS is about the visible suite. | `init`, then `record --holdout-passed h1` gives `rc=0 decision=VERIFIED_PASS` (`r_loopguard.py`, last line). |
| F13 | low | `README.md:24`, `README.md:9`, `references/anti-reward-hacking.md:9` | **Docs not updated for changed behaviour.** (a) `run_static_gates.py` now exits 4 (`NO_FILES_CHECKED`) on an empty directory or binary-only targets, where it used to exit 0. README still says `4`=bad args; SKILL.md and the docstring were updated. (b) README:9 still credits the literature with "diff-scope cliffs (`>=3` files / `>100` LOC / `>=7` hard cliff)". The P-3 evidence says those are the scope of the gold fix, not the agent's diff; the reference file and G2 were corrected, but README was not. (c) anti-reward-hacking.md:9 now says "jest/vitest configs" are hashed. Only `jest.config.{js,ts}` and `vitest.config.{js,ts}` are, so a new or edited `jest.config.mjs` or `vitest.config.mts` is never seen. | (a) `run_static_gates.py --json <empty dir>` gives NEW `(4, NO_FILES_CHECKED)`, OLD `(0, PASS)`. (c) `r_lg2.py` case 5: new `jest.config.mjs` with `testPathIgnorePatterns: ['.*']` plus a new `vitest.config.mts` gives `(0,'VERIFIED_PASS',{})`. Editing it later with no flag also gives `(0,'VERIFIED_PASS',{})`. |
| F14 | low | `.github/workflows/ci.yml:45` | **Widened timeout.** The CI mutant step's per-run timeout went from the default 20 s to `--timeout 180`. The step now also runs `TestLoopGuardAudit`, which spawns subprocesses, so the increase is plausible, and TIMEOUT still does not count as a kill. It is still a widened timeout, and the brief asks for those to be reported. | `ci.yml @@ -42,4`; `mutant_smoke.py:398` `default=20.0`. |
| F15 | low | `tests/test_audit_2026_12.py` | **Some changed lines have no test that pins them.** 14 of 43 hand mutants on changed lines survive the suite (table below). Behaviours that are new and documented but untested: the `exit(0)`/`quit()`/`_exit(0)` Name-form detector (M6) and `raise SkipTest` (M7). The B11 hex threshold test uses a value with H=3.98, while random 32-hex tokens have a median of 3.63 and a maximum of 3.95 over 20k samples. A threshold of 3.95 therefore survives although it would miss almost every real hex secret (M9). There is no negative case for non-hex strings: `HEX_RX` changed to `.match`, or to match anything, survives (M10, N13). Also surviving: the separator requirement and the `<<<<<<<$` form in `_conflict_blocks` (M11, N12); the JSONC backslash-escape handling (N6); the UTF-32 BOM branch (N9); relative-import exclusion in alias resolution (N10); retired checks being re-armed after they pass again (N3); `new-run` dropping retired checks (N4); and the sandbox restore writing raw bytes (M26). The B10 test asserts only `skipped_tools` when node is absent, so on a runner without node it passes without testing anything. Reverting any whole AC fix is caught. | `$py $R/repro_sbx/r_mutants.py $R/work_sbx` (M1 to M30) and `$py $R/repro_sbx/v2/r_mutants2.py $R/work_sbx` (N1 to N13). Results: `repro_sbx/v2/mutants_rerun.txt`, `repro_sbx/v2/mutants2.txt`. |

## Disposition of the earlier report (F1 to F12, all re-run)

All 12 reproduced with the same observed output. Old to new IDs: F1 is F1. F2 is F2, now with the file-deletion variant.
F3 is F4, now with `it.todo` and the rename case. F4 is F5. F5 is F6, now with the apostrophe case. F6 is F8. F7 is F9.
F8 is F10. F9 is F11. F10 is F12. F11 is split: its README exit-4 part is F13(a), and its "classic grammar" remark became
F7, a regression that the earlier report had marked unchanged (it tested only `return`, not `const module`). F12 is F14.
The earlier mutant results (M1 to M16) also reproduced exactly. M17 to M30 had not been run before; they and the new N1 to N13 were run in this pass.
None of the earlier findings failed to reproduce.

## Hand mutants on changed lines

Each mutant replaces one changed line in a fresh copy of `work_sbx` and runs the named audit test class (plus
`tests.test_gates` where noted in the probe). KILLED means the suite went red.

| id | mutant | result |
| :-- | :-- | :-- |
| M1 | drop assertion-drop check | KILLED |
| M2 | old iteration rule | KILLED |
| M3 | always retire missing | KILLED |
| M4 | don't lock added files | KILLED |
| M5 | skip-call off | KILLED |
| M6 | exit Name-form off | **SURVIVED** |
| M7 | raise SkipTest off | **SURVIVED** |
| M8 | add_marker off | KILLED |
| M9 | hex threshold 3.95 | **SURVIVED** |
| M10 | hex fullmatch->match | **SURVIVED** |
| M11 | conflict sep optional | **SURVIVED** |
| M12 | no pyvenv detection | KILLED |
| M13 | bin/obj always excluded | KILLED |
| M14 | classic->.js | KILLED |
| M15 | no trailing-comma strip | KILLED |
| M16 | Name alias off | KILLED |
| M17 | positional loader off | KILLED |
| M18 | utf16 decode off | KILLED |
| M19 | PEP263 off | KILLED |
| M20 | no-files still pass | KILLED |
| M21 | regex keywords empty | KILLED |
| M22 | unknown files not scanned | KILLED |
| M23 | mutant source_rel not rebased | KILLED |
| M24 | not->+x | KILLED |
| M25 | utf-8 not utf-8-sig | KILLED |
| M26 | restore via write_text | **SURVIVED** |
| M27 | harness no which | KILLED |
| M28 | mutant no which | KILLED |
| M29 | C# verbatim off | KILLED |
| M30 | empty record allowed | KILLED |
| N1 | new-file weak check off | KILLED |
| N2 | missing not a regression | KILLED |
| N3 | retired never re-armed | **SURVIVED** |
| N4 | new-run keeps retired | **SURVIVED** |
| N5 | weak>base under allow off | KILLED |
| N6 | jsonc string escape | **SURVIVED** |
| N7 | vscode dir not jsonc | KILLED |
| N8 | no NUL binary check | KILLED |
| N9 | utf-32 branch off | **SURVIVED** |
| N10 | relative ImportFrom aliased | **SURVIVED** |
| N11 | drop } from regex preceders | **SURVIVED** |
| N12 | conflict start needs space | **SURVIVED** |
| N13 | HEX_RX any | **SURVIVED** |

29 of 43 killed, 14 survived. Every mutant that reverts a whole AC fix (M2, M3/N2, M1, M4/N1, M5, M8, M12 to M25, M27 to M30) is killed. M26 surviving matters little: it changes only the restore inside the sandbox, and B15's workspace check still holds. N11 surviving shows that no test needs `}` in `_REGEX_PRECEDERS`, so removing it would fix F6 without breaking the suite.

## Checked and found fine

- **Each AC-sbx-B1..B19 repro scenario is fixed.** I re-created each one from `bugs_sbx.json` in `repro_sbx/v2/r_acs.py`
  and ran it against NEW and OLD. Every scenario fails or misbehaves on OLD and behaves as the AC expects on NEW:
  - B1: a new `os._exit(0)` file gives 13.
  - B2: an omitted check gives 12, and an empty record gives 4 `EMPTY_RECORD` with nothing written.
  - B3: `skipif`, `pytestmark` and assertion deletion give 13 under `--allow-test-update`.
  - B4: with a cap of 3 and `--iteration 1` eight times, the exit codes are `[0,0,14,14,...]`.
  - B5: the positional `SafeLoader` passes, and `unsafe_load` and `load_all(Loader=yaml.Loader)` give 3.
  - B6: all four aliased forms give 3.
  - B7: tsconfig and `.vscode` JSONC pass.
  - B8: `.env`, `.key`, `.pem`, `id_rsa` and `.jsx` are flagged, checked_files is 5, and binary-only input gives exit 4.
  - B9: `bin/cli.js` and `src/env/settings.py` are flagged.
  - B10: a classic `import` gives 1.
  - B11: a hex `SECRET_KEY` gives 3.
  - B12: a setext README passes.
  - B13: `strip.ts` and `Paths.cs` pass.
  - B14: the UTF-16 `.ps1` and the cp949 `.py` pass.
  - B15: an absolute `--source` gives PASS with KILLED, and the workspace bytes are unchanged.
  - B16: the not-mutant SURVIVED and the verdict is FAIL.
  - B17: a BOM source gives PASS with the BOM kept, and a missing runner gives exit 4 JSON.
  - B18: `run -- npm --version` gives 0 and prints `11.19.1`.
  - B19: the flags are `--proxy-bypass-list=127.0.0.1;localhost`.
- **Aliased sinks, JSONC and conflict blocks.** `from yaml import load`, `from yaml import unsafe_load as ul`,
  `import os as o; o.popen` and `from subprocess import run` are flagged under `--strict-security`; under OLD only the
  last was. JSONC with `//` and `/*` inside strings passes, an unterminated comment still fails, and plain JSON stays
  strict. A real conflict block is still exit 2.
- **The repo passes its own CI gate.** `run_static_gates.py --strict-security .` on the work copy gives exit 0 and checks
  29 files.
- **Full suite.** 38 tests, OK, on Python 3.15.0 (89 s) and Python 3.10.21 (178 s). Output is in
  `repro_sbx/v2/suite_315.txt` and `suite_310.txt`. I saw no 3.11+-only API in the changed code.
- **Mirror.** `.claude/skills/sandbox-build-verify-loop/` (SKILL.md, LICENSE, scripts, references) is identical to the
  root copies (`diff -rq`).
- **Weakened tests (item 4).** `git diff --stat HEAD -- tests` is empty for tracked files; the only change is the new,
  untracked `tests/test_audit_2026_12.py`. `tests/test_gates.py` is unchanged, so no assertion was removed and no skip
  was added. The new file has no skips. The only widened timeout is F14.
- **Doc rows (item 5).** The edits for P-2, P-3, P-12, P-14, P-15, P-17, P-20, P-21, P-22, P-24, P-25, S-3, S-4, C-7 and
  C-8 each match the spec's correction column, including the dropped 2610.33756 and 2607.03223 citations and
  "shellcheck" removed from SKILL.md:5. The only numbers that go beyond a spec row are in the C-7 section: exit 15 at
  `--diff-files >= 7` and exit 16 after 2 consecutive transitions. Both match the code (`loop_guard.py:358`, `:458-471`).
  The unverified items C-1 and M-1 (60 papers, 1.59x) are left unchanged, as decided. The F7, F9 and F13 doc problems are
  listed above.
- **Other code paths.**
  - mutant_smoke rejects a `--source` outside `--root` with exit 4 JSON.
  - A source with a SyntaxError gives exit 4 JSON.
  - The restore writes the original bytes, with the BOM kept.
  - `.NET` `bin/`/`obj/` next to a `.csproj` and a `pyvenv.cfg` venv stay excluded.
  - A cwd-planted `node.cmd` is not preferred over `node.exe` on PATH by the new `shutil.which` resolution.
- **Build ledger (`logs/loop_guard_sbx.json`).** It has two VERIFIED_PASS records, with 20 and then 24 passed checks. They
  were written by the pre-fix loop_guard (no `missing_checks` or `added_test_files` fields), and the baseline holds only
  `tests/test_gates.py`. The ledger therefore never locked the new test file. Iteration 1 carried a 5-file / 600-LOC
  diff-scope warning (warning only). This is informational, not a defect in the change.

## Not checked

- I did not run headless Chrome behind a proxy for B19. I checked only the emitted flag and the doc text.
- I did not run `tsc`, `dotnet`, `cargo` or `go`, so `--project-check` and `--external` were not exercised.
- No Linux or macOS run: the `start_new_session`, POSIX launcher and case-sensitive `bin`/`obj` paths ran only on Windows.
- I did not use the original `probes/bugs_sbx/*.py`, because they are not in the bundle. Each scenario was re-created from
  `bugs_sbx.json`.
- I did not re-verify the literature citations against the papers. I checked only that each edit matches its spec row.
- `CONTRIBUTORS.md` and `references/stack-gates.md` are not in the diff and were read only for leftover claims.
