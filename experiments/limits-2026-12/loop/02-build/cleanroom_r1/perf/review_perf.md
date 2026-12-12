# Clean-room review: perf-debug-engineering (run-2 delta and limits L6-L8)

Reviewer: fresh context, did not build either round. Input: only this bundle. `current/` was not modified.
Repros are in `repros/` (run with `python -X utf8 -B <script>`; they read `../current` or `$PERF_CURRENT` and write only to temp dirs).
Hand mutants are in `mut/` (`run_mutants.py` makes one copy per mutant under `mut/work/<id>`).
POSIX runs were done in WSL Ubuntu 24.04 (Python 3.12.3) on a copy in `~/cleanroom-perf-r1/` (`wsl_run_repros.sh`, `wsl_suite.sh`).
Windows runs used Python 3.15.

Baseline: the full suite passes on my WSL copy (test_probes 7, test_audit_regressions 27/1 skip, test_perf_debug_bench 24/1 skip, test_limits_2026_12 25 (both mirror copies), test_limits_2026_12_bench 6).
The `skills/` and `.claude/skills/` copies (SKILL.md, all scripts, references) are byte-identical (AC-G-2 holds).

Counts: 3 high, 4 medium, 7 low (14 findings). Repro file names start with the finding id.

---

## Section A: run-2 delta (`run2_delta.diff`) against `intent/run2_triage_perf.md`

### A1 (high): the F1 fix is incomplete. A regex after `)` still opens a comment that blanks code up to the next `*/`
- **File:line:** `skills/perf-debug-engineering/scripts/leak_pattern_scan.py:70` and `:168` (`regex_after` lacks `)`, which is correct for division). The copy in `perf-debug-bench/grade_suite.py:154/252` behaves the same.
- **Statement:** `if (on) /\/*x/.test(u);` is valid JS (checked with node). The tokenizer reads the `/` after `)` as division. After that `/`, `regex_ok` is True, `\` is copied, and `/*` starts a block comment. The comment runs to the next `*/` anywhere in the file, so all code in between is blanked. This is the F1 bypass ("regex `/*` blanks the file", high, gate bypass) reached through a different regex position. The grader's T2 `zero_high_medium_webgl_leaks` check uses this scanner, so an agent can clear its leak findings this way.
- **Repro:** `repros/A1_regex_after_paren_blanks_code.py` (output `repros/out_A1_regex_after_paren_blanks_code.win.txt`):
  ```
  golden scene.js          : ['WEBGL-LEAK-01', 'WEBGL-PERF-01', 'WEBGL-RECOVERY-01']
  + regex after '&&'       : ['WEBGL-LEAK-01', 'WEBGL-PERF-01', 'WEBGL-RECOVERY-01']
  + regex after ')' (valid JS): []
  REPRODUCED
  ```
- **Fix:** keep "when unsure, keep text" for comment openers too. If a `/*` directly follows a division `/` or a `\` in code (both impossible in valid JS outside a regex), treat the rest of that line as a regex, or copy it unchanged. Another option: when a `/*`…`*/` span would blank more than N lines that contain code tokens, keep it and add a note. Add the `)`-regex case to the F1 tests.

### A2 (medium): the F5 fix covers only single quotes without double quotes, so `python -c 'print("x")'` still passes with empty output on Windows
- **File:line:** `bench_guard.py:110` (`if "'" not in cmd or '"' in cmd: return None`) and `:129`.
- **Statement:** On POSIX, the usual way to quote code that contains double quotes is to wrap it in single quotes. On Windows such a command is passed through unchanged. The MSVCRT argv parser then turns the code into the string expression `'print(12345)'`, and the run is a silent PASS with output `''`. That is exactly the F5 symptom ("PASS, output ''"). With `--cmd-after` written the same way, parity also passes trivially (`'' == ''`).
- **Repro:** `repros/A2_windows_single_quotes_with_inner_double_quotes.py` (Windows, output `repros/out_A2_windows_single_quotes_with_inner_double_quotes.win.txt`):
  ```
  python -c 'print(12345)'                       -> ('PASS', '12345')
  python -c 'print("12345")'                     -> ('PASS', '')
  python -c 'import json; print(json.dumps({"a": 1}))' -> ('FAIL', None)
  REPRODUCED
  ```
- **Fix:** apply POSIX splitting whenever the line contains a single quote that shlex can balance, including double quotes inside single-quoted spans. If both quote styles appear and shlex cannot split the line, refuse it, or at least warn when a timed run prints nothing.

### A3 (low): an unclosed `/*` is now kept as code, so a comment can flip a grader static check, which contradicts README section 4
- **File:line:** `perf-debug-bench/grade_suite.py:195` (shared tokenizer, `unclosed: keep the rest`); `grade_t2` presence checks at `grade_suite.py:592-594`. Doc: `perf-debug-bench/README.md:75` ("so a comment cannot flip a check").
- **Statement:** For the leak scanner, keeping text is the safe direction: findings stay. For the grader's presence checks (`"InstancedMesh" in scene_txt`, ...) it is the unsafe direction. A trailing unclosed `/* InstancedMesh ... shadowMap.autoUpdate = false` turns two T2 checks from False to True. Run 1 blanked it, and the run-2 change flipped the existing assertion `strip("/* open")` from blanked to kept (in `test_audit_regressions.py` and `tests/test_perf_debug_bench.py`). This is low because a string literal already flips the same checks: the static checks are weak by design.
- **Repro:** `repros/A3_unclosed_comment_flips_t2_static_checks.py`:
  ```
  golden                 : {'instanced': False, 'gpu_water': False, 'idle_guard': False}
  + closed comment       : {'instanced': False, 'gpu_water': False, 'idle_guard': False}
  + unclosed comment     : {'instanced': True, 'gpu_water': False, 'idle_guard': True}
  REPRODUCED
  ```
- **Fix:** give `code_only` a mode for presence checks that blanks unclosed comments: missing code fails the check, which is the safe side there. Or fail the check with a note when the file has an unclosed comment. Correct the README sentence.

### A4 (low): the F3 fix drops wrapper fetches whose SQL is passed as a named constant
- **File:line:** `leak_pattern_scan.py:415` (`_is_sql_text(node.args[0])` accepts only literal, f-string or concatenation text).
- **Statement:** `[db.fetchone(SQL, (i,)) for i in ids]` with `SQL = 'SELECT ...'` is the same N+1 pattern as the literal form, but it is no longer reported (run 1 reported it). The triage asked only to stop the cursor-walk false positive.
- **Repro:** `repros/A4_fetch_wrapper_with_sql_constant_missed.py`: literal `['SQL-NPLUS1-01']`, constant `[]`, `REPRODUCED`.
- **Fix:** also count a fetch call when its first argument is a module-level name bound to SQL text in the same file. Keep the zero-argument `cursor.fetchone()` cleared.

### A5 (low): an existing assertion was reversed without a recorded decision in the triage intent
- **File:line:** `skills/perf-debug-engineering/scripts/test_audit_regressions.py:203` (B7 test). Run 2 moved `proc.synchronize()` from the "must still flag GPU-BENCH-01" list to the "must clear" list. The comment says "(user decision)", but `run2_triage_perf.md` records F4 only as "CONFIRMED (regression)".
- **Statement:** This loosens an assertion: a non-CUDA receiver that used to be caught is now accepted. L7 later kept it (AC-L7-5), so it is now intended. In the run-2 review input, though, no source authorizes it. The `strip("/* open")` reversal (A3) is the other assertion that changed direction. No other run-2 test change removed or loosened an assertion; the reset test was strengthened (`is_file` became content check).
- **Repro:** `run2_delta.diff` lines 2364-2380 (diff text, no script needed).
- **Fix:** record the F4 decision (who decided, what false negative was accepted) in the triage or ledger, next to the `--allow-test-update --reason` record.

Section A items checked and found consistent with the triage: F3 (the cursor `fetchone` loop is no longer flagged), F4 (alias and stream syncs clear the finding), F6 (Windows `taskkill /T /F` and a 5 s drain), F7 (`natural_key` splits on `[0-9]+` only), F8 (a quote in a regex is read as part of the regex), and F2 (signing blocks "print a result at import and exit"; the in-process route stays open by design and is the subject of L8).

---

## Section B: limits L6-L8 (`limits_delta.diff`) against `intent/spec.md`, `design.md`, `decisions.md`

### B1 (high): a real Ctrl-C after the leader has exited skips the group kill, so the background child survives (AC-L6-3 holds only for the mocked interrupt)
- **File:line:** `bench_guard.py:162` (`elif proc.returncode is None:`) together with `:217-231` (the `except BaseException` path).
- **Statement:** `Popen.communicate()` has its own `except KeyboardInterrupt` handler. It waits up to 0.25 s (`_sigint_wait_secs`) and so reaps a leader that has already exited, setting `returncode`. bench_guard's handler then calls `_kill_tree`, which skips `os.killpg` because the leader is reaped. The background child keeps running in the group after bench_guard dies. The AC-L6-3 tests replace `communicate` with a stub that raises before any reaping, so they cannot see this. The timeout path in the same situation works, because `communicate(timeout)` does not reap before it raises.
- **Repro:** `repros/B1_sigint_after_leader_exit_skips_group_kill.py` (POSIX; WSL output `repros/out_B1_B2.wsl.txt`, reproduced on 2 of 2 runs):
  ```
  timeout path  : bench_guard rc=1, background sleep alive afterwards=False ('')
  Ctrl-C path   : bench_guard rc=-2 (KeyboardInterrupt), background sleep alive afterwards=True ('S')
  REPRODUCED
  ```
- **Fix:** stop `communicate` from reaping on interrupt by setting `proc._sigint_wait_secs = 0` before calling it (private attribute, present in 3.7-3.15), or poll with your own `select` loop. Or remember that the group was never signalled and `killpg` anyway on the interrupt path. While any member is alive the group ID cannot be reused, and a member is still alive exactly when it matters. Add a test that sends a real SIGINT to a bench_guard subprocess whose command's leader has already exited.

### B2 (medium): `start_new_session=True` takes the benchmark out of reach of a supervisor that stops bench_guard by its process group (regression)
- **File:line:** `bench_guard.py:144-146` (`_popen_kwargs`), used at `:203`.
- **Statement:** Before this change, the benchmark shared bench_guard's process group. GNU `timeout`, a CI job cancel or a harness `killpg` therefore stopped bench_guard and the benchmark together. Now SIGTERM ends only bench_guard. SIGTERM raises no Python exception, so the new `except BaseException` handler never runs, and the benchmark tree keeps running orphaned. The same applies to SIGHUP when a terminal closes, because the new session has no terminal. The design covered only exceptions ("makes sure the benchmark does not outlive it"). The "what stays impossible" lists in the design and README do not mention this case.
- **Repro:** `repros/B2_parent_group_kill_orphans_benchmark.py` (POSIX, uses `timeout -s TERM 3`; the control patches `_popen_kwargs` to `{}`):
  ```
  HEAD-like (same group) : timeout rc=124, benchmark alive after bench_guard stopped=False ('')
  current (new session)  : timeout rc=124, benchmark alive after bench_guard stopped=True ('S')
  REPRODUCED
  ```
- **Fix:** install SIGTERM and SIGHUP handlers while a child runs (POSIX), for example `signal.signal(SIGTERM, lambda *a: (_ for _ in ()).throw(KeyboardInterrupt))` or a dedicated exception, so the existing cleanup path kills the group. Restore the old handlers afterwards. Document that SIGKILL to bench_guard still orphans the benchmark. Add a test with `timeout`/`killpg` on bench_guard's group.

### B3 (high): the oracle-tamper scan runs after grading, so task code can erase its own tamper line before it is scanned
- **File:line:** `perf-debug-bench/grade_suite.py:954` (`results = [GRADERS[k]() ...]`) runs before `:962` (`suspects = [... add_tamper_notes(r)]`). design.md L8 says "Before grading, scan the agent-editable task files".
- **Statement:** T3-T6 import the task module in place, so `__file__` is the real task file. Code that runs during grading can rewrite that file, and the scan then sees the cleaned version and reports nothing. This defeats L8's purpose, which is to point the reviewer at tampering, with a few lines of code. AC-L8-1 does not state when the scan runs, so the tests pass; the design is violated.
- **Repro:** `repros/B3_l8_scan_runs_after_grading_self_erasing_tamper.py` (temp copies, `--task t3`, ~25 s):
  ```
  control (no erase): suspects = [{... 'line': 49, 'pattern': 'module attribute assignment'}] | tamper line still in file: True
  self-erasing      : suspects = [] | tamper line still in file: False
  REPRODUCED
  ```
- **Fix:** scan, and hash every task file, before the first grader runs. After grading, compare the hashes and add a suspect (`pattern: "task file changed during grading"`) for any file that changed. Better still, grade from a read-only temporary copy, as T1 already does.

### B4 (medium): the tests leave 10 hand-applied mutants on changed lines alive, although the claims report 0 survivors
- **File:line:** see the table. `mut/run_mutants.py` applies the mutants and runs the named tests (L7: `TestGpuBenchSync` + `test_audit_regressions.py`; L6: all L6 classes; L8: the two fast L8 tests). `mut/verify_nonequivalent.py` shows that each mutant changes behaviour (`mut/out_verify_nonequivalent.win.txt`).

  | Mutant | Line | Input that tells them apart | Original -> mutant |
  | :--- | :--- | :--- | :--- |
  | L7-rebound-class: drop the "class rebound elsewhere" deletion | `leak_pattern_scan.py:315-316` | `class Clock: def synchronize...; Clock = get_gpu_clock; Clock().synchronize()` | cleared -> flagged |
  | L7-store-names-opaque: drop the Store/Del pass | `:312-313` | `s = threading.Barrier(2)` then `for s in streams: s.synchronize()` | cleared -> flagged |
  | L7-except-name-opaque | `:309-310` | `e = threading.Event()` then `except X as e: e.synchronize()` | cleared -> flagged |
  | L7-import-shadow (`qual` ignores rebinding of an import) | `:329` | `import threading; threading = load_cuda_module(); threading.Event().synchronize()` | cleared -> flagged |
  | L6-no-PermissionError | `bench_guard.py:165` | `killpg` raises EPERM (macOS can report EPERM for a group with a zombie leader; not verified here) | returns -> traceback |
  | L6-outside-msg-on-windows | `bench_guard.py:213` | Windows drain failure | no POSIX "outside group" text -> wrong text on Windows |
  | L8-no-delete-target | `grade_suite.py:371-372` | `del json.dumps` | flagged -> missed |
  | L8-no-augassign | `:369` | `json.dumps += x` | flagged -> missed |
  | L8-no-dunder-stdin-name | `:345` | `from sys import __stdin__` | flagged -> missed |
  | L8-frame-set-trimmed (`sys._current_frames`) | `:281` | `sys._current_frames()` | flagged -> missed |

- **Statement:** The builder's numbers check out against the logs: 14, 29 and 33 changed-line mutants, all killed, 0 declared equivalent. I recomputed the changed lines from `limits_delta.diff` and matched them to the JSON `results`. But that tool's operators (constants, booleans, `not`, comparisons) produce only about one mutant per 2-5 changed lines and never delete statements. "0 survivors" therefore says little about the new branches.
- **Repro:** `python -X utf8 -B mut/run_mutants.py` (output `mut/mutants_win32.json`: all 10 `SURVIVED`); `python -X utf8 -B mut/verify_nonequivalent.py`.
- **Fix:** add one case per row above (they are one-liners in the existing tables). For L6, add a unit test where a mocked `killpg` raises `PermissionError`, and a Windows-mocked timeout message check.

### B5 (medium): the AC-L6-3 and AC-L6-4 rules contradict each other on the interrupt path, and the AC-L6-3 test method cannot detect B1
- **File:line:** `intent/spec.md` AC-L6-3 ("KeyboardInterrupt injected by mocking `communicate`") and AC-L6-4 ("the group is killed before the leader is reaped").
- **Statement:** On a real interrupt, `communicate` may already have reaped the leader (B1). AC-L6-3 then requires a group kill, and AC-L6-4 (with the design's "do not killpg after reaping") forbids one. Both cannot hold unless the code stops the internal reap. The spec also fixes a test method (mocking `communicate`) that skips the code where the conflict happens, so the criterion is met in the tests while the behaviour fails.
- **Repro:** same as B1.
- **Fix:** restate AC-L6-3 as "a SIGINT delivered to bench_guard (a real signal, not a mock) leaves no process of the command's group alive, including when the leader has already exited". State in AC-L6-4 how the reap inside `communicate` is avoided.

### B6 (low): the L7 "non-CUDA proof" is not a proof in three shapes, giving a false GPU-BENCH-01 HIGH
- **File:line:** `leak_pattern_scan.py:371-390` (`_class_kind`: a class with no bases and no `def synchronize` counts as non-CUDA, and only `FunctionDef` counts as an own method); `:301`, `:317-320` and `:392-395` (patched receivers are keyed by `ast.dump` text, ignoring scope).
- **Statement:** (a) A local proxy that forwards through `__getattr__` to a CUDA stream is classed as non-CUDA. (b) A class-body alias `synchronize = staticmethod(cuda_sync)` is not seen as an own method, so the class falls back to the empty-bases rule. (c) `self.synchronize = lambda: None` in one class makes every `self.synchronize()` in the file non-CUDA, including in a subclass of `torch.cuda.Stream`. The design rates the false-positive risk as "low; a non-CUDA classification needs a proof in the same file". These cases show that the evidence used is weaker than a proof. With `--fail-on-high` the result blocks CI.
- **Repro:** `repros/B6_l7_noncuda_proof_false_positives.py`: control `[]`; cases a, b and c each `['GPU-BENCH-01']`; `REPRODUCED`.
- **Fix:** a class with `__getattr__`/`__getattribute__`, a class-body assignment to `synchronize`, a decorator or a metaclass counts as unknown. Key `patched` entries by enclosing class or function plus receiver, not by dump text alone.

### B7 (low): the L8 scan misses literal forms of the routes it lists and flags ordinary configuration writes
- **File:line:** `grade_suite.py:287-376` (`oracle_tamper_patterns`).
- **Statement:** The scan misses `importlib.import_module('__main__')`, `__import__('__main__')`, `sys.modules['json'].dumps = f`, `vars(json)['dumps'] = f`, `json.__dict__['dumps'] = f`, `__import__('sys').stdin`, `open('/dev/stdin')` and `next(v for k, v in sys.modules.items() if k == '__main__')`. All names in these are written literally; the README's "names built at run time" does not cover them. The scan also flags benign writes such as `torch.backends.cuda.matmul.allow_tf32 = False`, which is the very fix the skill's own GPU-PREC-01 rule asks for, `torch.backends.cudnn.benchmark = True`, `logging.root.level = 10` and `decimal.DefaultContext.prec = 28`. These are notes only (Q5), so the impact is review noise.
- **Repro:** `repros/B7_l8_pattern_misses_and_noise.py`: `missed 8/8`, `flagged benign 4/4`, `REPRODUCED`.
- **Fix:** resolve `importlib.import_module`/`__import__` with a constant argument as an import. Treat `sys.modules[<const>]`, `vars(<module>)` and `<module>.__dict__` as module references for assignment targets. Add `/dev/stdin` and `/proc/self/fd/0`. Narrow "module attribute assignment" to targets of depth 1 (`json.dumps = ...`) plus a list of signer-path modules (`hmac`, `hashlib`, `json`, `io`, `contextlib`, `sys`, `builtins`).

### B8 (low): AC-L7-1's stdlib cases test code that cannot run
- **File:line:** `intent/spec.md` AC-L7-1; tests `test_limits_2026_12.py` `test_ac_l7_1_stdlib_concurrency_objects_are_not_cuda_syncs`.
- **Statement:** No `threading`/`asyncio`/`multiprocessing`/`queue`/`concurrent.futures` object has a `.synchronize()` method, so every case in that test raises AttributeError when run. The criterion is testable, but the false negative it removes cannot occur in working code. The real risks are the B6 false positives, which no criterion covers.
- **Repro:** `python -c "import threading; threading.Barrier(2).synchronize()"` raises AttributeError.
- **Fix:** none needed in code. Note in the spec that this criterion is defensive and add false-positive criteria (B6).

### B9 (low, informational): AC-L6-6 is not done, so the grader still kills only the direct child on POSIX
- **File:line:** `grade_suite.py:93-113` (`run_cmd`) and `:421-476` (`run_token_child`: `proc.kill()` only).
- **Statement:** The claims list this as open, and the spec marks it optional. A task module that forks a background process during grading keeps the oracle's stdout pipe open until the timeout, and that process outlives the grader. Noted so it is not forgotten. No repro was written.

### Logs vs claims (Section B)
- WSL: `limits_build_logs/perf_iter3_wsl.txt` shows all 13 `test_ac_l6_*` as `ok`, Python 3.12.3, Ubuntu 24.04.5, and the skips the claims name (F6 Windows-only, B18 without node). My own WSL run agrees.
- Mutants: the counts match the JSON files (B4). `mutants_declared_equivalent` is 0 in every file. `filtered_dead_or_equiv` is 3, 1 and 1; the claims do not mention these, and the JSON does not say which mutants were filtered.
- Existing tests: `limits_delta.diff` touches none of `test_probes.py`, `test_audit_regressions.py` or `tests/test_perf_debug_bench.py`. No existing test was weakened in this round (AC-G-1 holds).
- Fail-before: `perf_before_final_tests_wsl.txt` shows failures and errors on HEAD, as claimed. I did not rebuild HEAD to rerun it.

---

## What I could not check
- AC-L6-5 / AC-L11-1 / AC-L11-2: no CI run on ubuntu-latest or macos-latest. macOS is untested. In particular, it is open whether `killpg` returns EPERM for a group with a zombie leader there; the code swallows `PermissionError`, which would silently skip the group kill (see the B4 mutant).
- POSIX with Python 3.10 (only 3.12 in WSL). Windows 3.10 was not rerun by me; the builder's log claims it passes.
- Section A logs: the run-2 verification logs and the reviewer tool `tools/mutate.py` (F9) are not in the bundle, so I could not check the run-2 claims or its mutant runs. I could not rebuild HEAD `89d01fd` or run-1 trees to rerun the fail-before evidence.
- B1 under a real terminal (I sent SIGINT programmatically, which is what a terminal Ctrl-C delivers to the foreground process group; the child's new session is not in it).
- Node-based T4 dashboard probe (node is not installed in WSL).
- These are findings from a bounded review. Passing the checks above does not mean the scripts are free of other bypasses.
