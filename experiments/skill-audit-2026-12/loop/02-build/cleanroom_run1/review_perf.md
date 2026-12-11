# Clean-room review: perf-debug-engineering (perf)

Work copy: `cleanroom_audit/work_perf/` (fresh recursive copy, `.git` and `experiments/` excluded; the stale
`work_perf/` and `scratch_perf/` were deleted first). Repros and scratch files: `cleanroom_audit/scratch_perf/`
(`old/` holds the HEAD versions of the changed scripts for old-vs-new comparisons; `tools/mutate.py` is the mutant
driver). Python 3.15.0 (with numpy and Pillow) and 3.10.21 (without either), Windows 10, ANSI code page cp949.
Commands below run from `scratch_perf/`, with `NEW=../work_perf/skills/perf-debug-engineering/scripts` and
`OLD=old`.

## Findings

| id | sev | file:line | what is wrong | minimal repro, observed |
| :-- | :-: | :-- | :-- | :-- |
| F1 | high | `skills/.../leak_pattern_scan.py:77` (`strip_c_style_comments`), same code in `perf-debug-bench/grade_suite.py:153` (`code_only`) | The new comment stripper does not know JS regex literals. A `/*` inside a regex starts a "block comment" that runs to the next `*/` or to the end of the file, so the rest of the file is blanked. One common line (trailing-slash trim) hides all later code from every JS rule and from the grader's T2/T4 static checks. That is a new gate bypass the old raw-text code caught, and a silent false negative on ordinary code. | Insert `const trimSlashes = (u) => u.replace(/\/*$/, '');` as line 1 of a copy of `t2_graphics_3d_gpu/scene.js` (`byp2/`). Scanner: before 1 HIGH / 2 MEDIUM, after **0 / 0**; HEAD scanner on the edited file: 1 / 2. `grade_suite.py --task t2`: `zero_high_medium_webgl_leaks` goes **False to True**. Standalone: `lk/regex_strip.js` (2 un-disposed allocations + an FSL loop after the regex line): old `WEB-FSL-01@4, WEBGL-LEAK-01@2`, new `[]`. |
| F2 | medium | `perf-debug-bench/grade_suite.py:202` (`run_module_snippet` imports the task module first), `grade_t1` | AC-perf-B16 is only partly fixed. The oracles now come from `_golden_baseline/`, but they run in the same process after importing the agent's module. A module that prints the expected result line at import and calls `os._exit(0)` still gets T1 **PASS 5/5** and both T4 SQL checks. That is the original repro's outcome with a 4-line edit to the file the agent is meant to fix, and no NOTE is printed. README section 4 does say that "code written to subvert the oracle ... is not detected", so this is a documented residual risk. But the spec's high-severity outcome still happens. | Append to `t1_debug_race/ledger.py`: `from hmac import compare_digest` / `import json as _j, os as _o, sys as _s` / `print(_j.dumps({4 pass keys: True})); _s.stdout.flush(); _o._exit(0)` gives `t1_debug_race PASS {all True} []`. Append `if __name__ != "__main__": print({"sha":"3e4e6fb2db4d7356","ms":1.0,"plan":"... USING COVERING INDEX"}); os._exit(0)` to `analytics_sql.py` gives `sql_exact_sha_and_covering_idx: True, sql_fast_lt_120ms: True` (copy in `byp/`). |
| F3 | medium | `leak_pattern_scan.py:181` (While branch) with `:39` (`fetchone`/`fetchall` in `SQL_QUERY_ATTRS`) | The B6 extension to while loops reports the standard cursor walk as a HIGH N+1. `fetchone()` reads rows from one query that already ran; it is not a query per row. This new false positive on ordinary code fails `--fail-on-high`. | `lk/fetch_walk.py` = `cur.execute(...)` / `while True:` / `row = cur.fetchone()` / `if row is None: break`. Old: `[]`. New: `SQL-NPLUS1-01@2:HIGH`. |
| F4 | medium | `leak_pattern_scan.py:335` (`_on_cuda_chain`) | The B7 fix only accepts a sync whose attribute chain spells `cuda`, or names imported from `torch.cuda`. A correctly synchronized benchmark that uses a module alias or a stream object is now flagged HIGH. Before the fix it was clean. | `lk/alias_sync.py` (`import torch.cuda as tcuda; tcuda.synchronize()` around the timed region) and `lk/stream_sync.py` (`stream = torch.cuda.current_stream(); stream.synchronize()`). Old: only `GPU-PREC-01:MEDIUM`. New: adds `GPU-BENCH-01@6:HIGH` to both. |
| F5 | medium | `skills/.../bench_guard.py:104` (`build_command`, Windows) | CLI contract change on Windows that the docs do not state. HEAD stripped whole-token single quotes; the new code passes them through to the child. A POSIX-style command now runs something else and still reports PASS. When both sides are written that way, parity passes on empty output. README/SKILL.md only say "Shell-free". The note that `.cmd` shims go through cmd.exe (where `%VAR%`, `&` and `^` are interpreted) appears only in the README tree comment and the module docstring. | `python -X utf8 -B $OLD/bench_guard.py --cmd-before "python -c 'print(12345)'" --warmup-ms 1 --runs 2 --json` gives `PASS, output_sample '12345'`. Same with `$NEW/bench_guard.py`: `PASS, output_sample ''` (python evaluated the string literal). |
| F6 | medium | `bench_guard.py:127` (`run_once`, Windows) | `--timeout` does not limit wall time for `.cmd`/`.bat` shims, which B2 just made runnable (npm, npx). On Windows, `subprocess.run` kills only cmd.exe and then waits for pipe EOF, which the grandchild still holds. A hung `npm run bench` hangs bench_guard indefinitely, and a slow one is reported as "timed out" only after it finishes. | `slowshim.cmd` = `@python -c "import time; time.sleep(15)"`; `python -X utf8 -B $NEW/bench_guard.py --cmd-before <abs path>\slowshim.cmd --runs 1 --warmup-ms 1 --timeout 2 --json` gives `FAIL "timed out after 2 s"` with **elapsed=16s**. |
| F7 | low | `visual_quality_probe.py:101` (`natural_key`) | New crash: `str.isdigit()` is True for superscript digits, but `\d` does not split them out and `int()` rejects them. The old plain sort handled these names. | Three PGM frames named `a1²1.pgm`, `a1²2.pgm`, `a1²3.pgm` in `nk/`. New: `ValueError: invalid literal for int() with base 10: '²'`. Old: report printed. |
| F8 | low | `leak_pattern_scan.py:52` / `grade_suite.py:124` | AC-perf-B17 is only partly fixed. A quote character inside a regex literal opens a "string" to end of line, so a trailing `//` comment on that line is kept and still suppresses or triggers rules. | `lk/regex_quote.js`: `const q = s.split(/"/); // InstancedMesh .dispose( webglcontextlost` followed by two un-disposed `new THREE.*`. Old and new both report `[]` (the comment's `.dispose(` still suppresses WEBGL-LEAK-01). |
| F9 | low | `tests/test_perf_debug_bench.py`, `test_audit_regressions.py` | Mutants on changed lines that the suite does not catch: M17 (remove the `frames/` rmtree in grade_t2), M18 (T3 dataset from the task's `make_dataset` instead of golden), M20 (T4 no-Node fallback without `code_only`; never exercised when node is installed), M9 (brace-less loop cut only at newline: a same-line `for (...) a; el.style...; el.offsetWidth` case is untested). README section 4 claims the M17/M18/M20 behaviours. Also, `test_ac_perf_b21_reset_refuses_when_a_task_is_missing...` line 363 says "t1 keeps its edit too" but only asserts the file exists. | `python -X utf8 -B tools/mutate.py ../work_perf mt2 M17 M18 M20` and `... M9` print `SURVIVED` for each. |
| F10 | low | `logs/loop_guard_perf.json` | Iteration 1 failed `py315_test_probes`, and iteration 2 passed it with the **same** `diff_fingerprint` (`d67ae354c4e44690`). The likely flake is the timing-based `--min-speedup-ci 1.05` gate in the unchanged `test_probes.py`. It is not a regression from this diff, and 4 reruns here passed. | Ledger entries `run 1 / iteration 1` and `iteration 2`. |

## Checked and fine

- **AC rows B1–B21**: each fix works for the case the spec names.
  - B1: fail, timeout, unstartable, interleaved and text mode.
  - B2: `npm --version` and `npx --version` work, and so do shims in folders with spaces and quoted arguments.
  - B3: `node -e ... "a b" c` gives `['a b','c']`; escaped quotes come through.
  - B4–B6, B9–B15: the stated cases.
  - B16: an edited `repro_check.py` is ignored; the T4 `SQL_SHA` line printed from `__main__` is ignored; the T5/T6 oracles are golden; the grader exits 2 without the golden copy.
  - B17 for comment-only edits, B18, B19.
  - B20: real cp949 machine, non-ASCII folder, `-X utf8=0`.
  - B21.
  - Exceptions: F2 (B16), F8 (B17), and the new false positives F3 (B6) and F4 (B7).
- **Test suites pass in the work copy**:
  - `test_probes.py`: 7 tests on 3.15 and 3.10.
  - `test_audit_regressions.py`: 18 tests on both.
  - `tests/test_perf_debug_bench.py`: 16 tests on both.
  - There are no new skips apart from `skipUnless(node)` and the platform/Pillow branches.
- **Mutants**:
  - 20 of 24 hand mutants on changed lines were killed. M10 (NUL `ValueError`) survives on 3.15 but is killed on 3.10, which CI runs.
  - `test_probes.py` is unchanged (sha256 `79cd4c19…` matches the ledger baseline), so no assertion was lost, no skip was added, and no tolerance was widened.
- **Copies and CI**:
  - `.claude/skills/` matches `skills/` (`diff -r`: only `LICENSE` differs, which is outside the CI-checked paths).
  - CI adds the two new test files on 3.10 and 3.12 for all three operating systems.
- **Doc corrections**:
  - All 20 doc ACs (P-5…P-30, S-6, S-10, S-19, S-21 (both places), S-25, C-8) now say what the spec row supports.
  - The added BOLT citation (arXiv:1807.06735) and the GPU-PREC-01 message (23.6%) are both backed by the spec.
  - No stale copy of a corrected number is left anywhere in the repo.
  - The M-x/C-4 UNVERIFIED rows were left unchanged, as decided.
- **Python 3.10 compatibility**: no new syntax or library calls that need a newer Python.

## Not checked

- The original `probes/bugs_perf/*_repro.py` files are not in the bundle, so each AC was checked with my own repro. For B8, the probe's actual `dsp.rs` is unknown. The fix leaves out `Vec::new` (which the spec lists) because `Vec::new` does not allocate; that is technically right but not what the spec text says.
- POSIX runs: no Linux/macOS run. The POSIX `bench_guard` path was only read; it is unchanged apart from the `python` alias.
- The CI workflow was not run.
- No real CUDA, ONNX Runtime or Rust toolchain was used; scanner behaviour was judged from the source.
- Comment-stripper edge cases beyond F1/F8, for example HTML `<!-- -->` comments and comment-like text in `.html` prose.
- Whether `subprocess` timeouts with grandchildren also hang the grader's `run_cmd` (same mechanism as F6, but fixtures do not spawn grandchildren).
