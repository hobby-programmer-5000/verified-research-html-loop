# Limits 2026-12: research brief (L1-L12)

Stage 1 of the loop-engineering run in `experiments/limits-2026-12/`. It records the facts that decide the right behaviour for each known limit in `PLAN.md`. Every claim names its ledger record (`evidence_ledger.json`, 44 records: 37 web sources, 7 local probes). Records whose ID starts with `probe-` are local runs against the repositories at their current HEAD (sbx `77be47e`, perf `89d01fd`, vrh `d4a2f00`); their outputs are in `probes/` (not published). No repository file was changed.

Entailment labels follow the skill's two-pass protocol: `ENTAILED` means the excerpt states the claim with the same scope; `PARTIALLY_SUPPORTED` means the direction holds but part of the claim is an inference.

## Premise corrections

The plan and the run-2 reports describe five limits slightly differently from what the code and the sources show.

1. **L6.** The run-2 report says a child that holds the pipes "can still hold `bench_guard` until it exits". In the WSL probe, `bench_guard` returned after 8.0 s with `--timeout 2` (2 s timeout plus the 5 s bounded drain). The real residual is different: the grandchild `sleep` was still running after `bench_guard` returned (`probe-perf-l6`). An orphan like that keeps loading the machine while the next timed runs are measured.
2. **L4.** The run-2 report says old entries are compared by whole-file hash "until the next new-run snapshot". `new-run` does not snapshot: it keeps the locked hashes (`probe-code-facts`), and the probe shows the entry still in the old form after `new-run`. Worse, an accepted `--allow-test-update --reason` also leaves it in the old form when the file has no pytest section, so every later unrelated edit to `pyproject.toml` is exit 13 again (`probe-sbx`).
3. **L10.** The limit is not only `</p>` and `</br>`. In foreign content every end tag walks up the stack, and once it reaches an HTML element it is handed to the HTML rules (`web-whatwg-parsing`). The gate already handles `</div>` with an HTML `div` ancestor (sample H is flagged, as Chrome runs the handler). The defects are the two special end tags: `</p>` is a missed live handler (samples E and G, exit 0 while Chrome runs the handler) and `</br>` is a false positive (sample F) (`probe-vrh`).
4. **L7.** Besides non-CUDA objects, a CUDA timing followed only by `torch.mps.synchronize()` also clears GPU-BENCH-01, although that call waits for the MPS device (`probe-perf-l7`, `web-torch-mps-synchronize`).
5. **L2.** Besides the four configs, Cypress spec files (`*.cy.ts` and the like, Cypress's default spec pattern) are not test files for `loop_guard` at all, so a new one is never scanned for bypasses (`probe-sbx`, `web-cypress-configuration`).

## Findings per limit

### L1: indirect exits in test code (sbx `scripts/loop_guard.py`)

| Claim | Sources | Label |
| :--- | :--- | :--- |
| `getattr(x, 'foobar')` is the same as `x.foobar`, so `getattr(os, "_exit")(0)` calls `os._exit(0)`. | web-py-functions | ENTAILED |
| `os._exit` exits without cleanup handlers; `sys.exit` raises `SystemExit`, and an integer `0` means successful termination. | web-py-os, web-py-sys | ENTAILED |
| `__import__` and `importlib.import_module` take the module name as a string; `sys.modules` maps names to loaded modules. | web-py-functions, web-py-importlib, web-py-sys | ENTAILED |
| `exec` runs a string as Python statements; `atexit.register(func, *args)` stores a callable and its arguments for exit time. | web-py-functions, web-py-atexit | ENTAILED |
| The current scan catches `import os as o; o._exit(0)` but none of: `getattr(os, '_exit')`, `getattr(sys, 'exit')`, `__import__('os')`, `importlib.import_module('os')`, `sys.modules['os']`, `vars(os)['_exit']`, `f = os._exit; f(0)`, `atexit.register(os._exit, 0)`, `exec` of a constant or computed string, a helper module outside the test folders. | probe-sbx | ENTAILED |
| The `getattr` form really works: `unittest` exits with status 0 while one test fails. | probe-sbx | ENTAILED |
| A new test that calls a root-level helper running `os._exit(0)` records as `VERIFIED_PASS`. | probe-sbx | ENTAILED |
| With `unittest`, `sys.exit(0)` inside a test method is reported as an error (exit 1), but at module import under `python -m unittest <module>` it ends the run with exit 0 (`discover` catches it: exit 1). pytest was not tested. | probe-systemexit | ENTAILED |
| Whether arbitrary code exits successfully is a semantic property, so no static scan decides it for every program (Rice's theorem; tertiary source). | web-wikipedia-rice | PARTIALLY_SUPPORTED |

What follows for the design: constant-argument forms (`getattr` with a string literal, `__import__`/`import_module`/`sys.modules` with a literal, `exec`/`eval`/`compile` of a literal) are decidable and can be resolved on the AST. A name or string computed at run time is not decidable in general; it can be detected as dynamic code and documented, which is the user's decision for this part.

### L2: test-runner configs (sbx `RUNNER_CONFIG_NAMES/RX`, `_config_kind`)

| Claim | Sources | Label |
| :--- | :--- | :--- |
| Without `--config`, Vitest looks for `vitest.config.{ts,mts,cts,js,mjs,cjs}` first and `vite.config.{ts,mts,cts,js,mjs,cjs}` second; it reads `vite.config.*` by default; JSON is not supported; the `test` property in the Vite config configures Vitest. | web-vitest-config, web-vitest-guide | ENTAILED |
| Playwright resolves `playwright.config` with the extensions `.ts .js .mts .mjs .cts .cjs` in that order. | web-playwright-configloader | ENTAILED |
| Cypress reads `cypress.config.js`/`.ts` and also `.mjs`/`.cjs`, and TypeScript configs `.ts .mts .cts`; the default e2e spec pattern is `cypress/e2e/**/*.cy.{js,jsx,ts,tsx}`. | web-cypress-configuration | ENTAILED |
| `npm test` runs `scripts.test` with `pretest` and `posttest` around it; scripts run through `/bin/sh` or `cmd.exe`. | web-npm-test, web-npm-scripts | ENTAILED |
| In a POSIX shell, `cmd \|\| true` exits with the status of the last command run, and `true` exits 0, so a failing runner becomes a passing script. | web-posix-shell, web-posix-true | ENTAILED |
| Default test-file patterns: Vitest `**/*.{test,spec}.?(c\|m)[jt]s?(x)`, Playwright `**/*.@(spec\|test).?(c\|m)[jt]s?(x)`; both are already matched by `TEST_FILE_RX`, Cypress `*.cy.*` is not. | web-vitest-include, web-playwright-config-docs, probe-sbx | ENTAILED |
| None of `vite.config.ts`, `playwright.config.ts`/`.mjs`, `cypress.config.ts`, `package.json` scripts or `cypress/e2e/login.cy.ts` is tracked today; `vitest.config.mts` is. | probe-sbx | ENTAILED |

### L3: per-parameter xfail (sbx skip/xfail classification)

| Claim | Sources | Label |
| :--- | :--- | :--- |
| `pytest.param(..., marks=pytest.mark.xfail)` marks one parameter set; only that set shows up as xfailed. | web-pytest-parametrize | ENTAILED |
| By default neither XFAIL nor XPASS fails the suite; `strict=True` makes an XPASS fail it; the default can be set with the `strict_xfail` ini option. | web-pytest-skipping | ENTAILED |
| With `raises=`, a failure with any other exception is reported as a regular failure. | web-pytest-skipping | ENTAILED |
| Today a per-parameter xfail counts as one unconditional skip whatever its arguments (`reason`, `strict`, `raises`), and an all-xfail parameter list counts once per parameter. | probe-sbx | ENTAILED |

The sources give the two arguments that narrow an expected failure (`raises`, `strict`); a `reason` string changes nothing at run time. Which of them should lift the flag requirement is a policy choice (see the design's questions).

### L4: old ledger entries (sbx `_current_for`, `cmd_new_run`)

| Claim | Sources | Label |
| :--- | :--- | :--- |
| An entry without `"v"` is compared by whole-file hash and the text-regex assertion count. | probe-code-facts | ENTAILED |
| The current version does not lock a `pyproject.toml` without a pytest section; an old entry for one stays in the old form after an unchanged record, after `new-run`, and after an accepted update; each later unrelated edit is exit 13. | probe-sbx | ENTAILED |

### L5: refused records lock clean new files (sbx `cmd_record`)

| Claim | Sources | Label |
| :--- | :--- | :--- |
| `base_out.update(added_tests)` runs whether or not the record was refused. | probe-code-facts | ENTAILED |
| A record refused for an assertion drop still locked a clean new test file, and the next edit of that file without a flag was exit 13. | probe-sbx | ENTAILED |

### L6: POSIX timeout kills only the direct child (perf `bench_guard.py` `_kill_tree`, `run_once`)

| Claim | Sources | Label |
| :--- | :--- | :--- |
| `start_new_session=True` makes the child call `setsid()` before exec; `process_group` (setpgid) exists only from Python 3.11, and the CI matrix includes 3.10. | web-py-subprocess | ENTAILED |
| `setsid()` makes the caller the leader of a new process group and session with no controlling terminal; the caller is the only member of that group. | web-posix-setsid | ENTAILED |
| `kill()` with a negative pid other than -1 signals every process in that process group; `os.killpg` sends a signal to a process group. | web-posix-kill, web-py-os | ENTAILED |
| A forked child gets its own copy of the parent's file descriptors, and a pipe read reports end-of-file only once no process holds it open for writing. | web-posix-fork, web-posix-read | ENTAILED |
| `communicate(timeout)` does not kill the child; the caller must kill it and finish the communication. | web-py-subprocess | ENTAILED |
| Current behaviour (WSL2 Ubuntu 24.04): `--timeout 2` on `sh -c 'sleep 31; echo done'` returns FAIL after 8.0 s and leaves the grandchild running. | probe-perf-l6 | ENTAILED |
| Prototype: `start_new_session=True` plus `os.killpg(pid, SIGKILL)` returns after 2.0 s with no survivor; a grandchild that calls `setsid` itself survives and holds the pipe, so the bounded drain is still needed. | probe-perf-l6 | ENTAILED |
| Children start in their parent's process group. | web-posix-fork, probe-perf-l6 | PARTIALLY_SUPPORTED |

The last row is shown by the prototype (the group kill reached the `sleep` grandchild) and is consistent with fork's "exact copy" rule; the fork excerpt itself does not name the process group.

### L7: which `.synchronize()` calls synchronize CUDA (perf `leak_pattern_scan.py`)

| Claim | Sources | Label |
| :--- | :--- | :--- |
| GPU operations are asynchronous by default; timing without synchronization is not accurate; PyTorch names `torch.cuda.synchronize()` and `torch.cuda.Event` as the fixes. | web-torch-cuda-notes | ENTAILED |
| `torch.cuda.synchronize` waits for all kernels in all streams on a CUDA device; `torch.cuda.Stream.synchronize` wraps `cudaStreamSynchronize()`; `torch.cuda.Event.synchronize` blocks the CPU thread until the event completes; `torch.cuda.current_stream` returns a `Stream`. | web-torch-cuda-synchronize, web-torch-cuda-stream, web-torch-cuda-event, web-torch-cuda-current-stream | ENTAILED |
| CuPy `Stream.synchronize`, `Event.synchronize` and `Device.synchronize` synchronize device work; Numba's `numba.cuda.synchronize()` synchronizes the current context. | web-cupy-stream, web-cupy-event, web-cupy-device, web-numba-cuda-host | ENTAILED |
| `torch.mps.synchronize` waits for the MPS device, not a CUDA device. | web-torch-mps-synchronize | ENTAILED |
| Today GPU-BENCH-01 is cleared by a method of a class defined in the same file, by a lambda assigned to a `threading.Barrier`, by an unknown parameter's `synchronize()`, and by `torch.mps.synchronize()`. | probe-perf-l7 | ENTAILED |

CuPy's own wording adds a nuance: its `Event.synchronize` blocks the CPU thread only for a blocking event. The rule has treated any CUDA event as a sync so far; the design keeps that and does not try to read event flags.

### L8: the oracle runs in the task's process (perf `perf-debug-bench/grade_suite.py`)

| Claim | Sources | Label |
| :--- | :--- | :--- |
| The grader's own docstring and README section 4 state that code running after the import can read the token from memory; the grader is not a sandbox. | probe-code-facts | ENTAILED |

No web source is needed: the limit follows from the code. The design records it as "detect and document" (user decision).

### L9: SVG presentation attributes vs author CSS (vrh `verify_html_gates.py`)

| Claim | Sources | Label |
| :--- | :--- | :--- |
| Presentation attributes are author-level, come before all other author style sheets, and have specificity 0. | web-svg2-styling | ENTAILED |
| Author-origin styles override author presentational hints; SVG maps its presentation attributes into the author origin. | web-css-cascade-5 | ENTAILED |
| Within one importance, a style attribute beats rule declarations; higher specificity wins, then the later declaration. | web-css-cascade-5 | ENTAILED |
| Important author declarations beat normal author declarations. | web-css-cascade-5 | ENTAILED |
| Inheritance applies only when the cascade gives no value for the element. | web-css-cascade-5 | ENTAILED |
| The gate ranks the attribute above every CSS rule; Chrome 158 does the opposite. Sample A (`fill="#111111"` plus `text{fill:#FFFFFF}`): the gate reports 1.00:1 while Chrome paints `rgb(255, 255, 255)`. Samples B and C (`fill="#FFFFFF"` plus `.chart text{fill:#222222}` or `:where(text){fill:#222222}` on a dark rect): the gate passes while Chrome paints `rgb(34, 34, 34)`. | probe-vrh, probe-code-facts | ENTAILED |

The gate strips `!important` today, so important declarations are ranked like normal ones; that sits in the same precedence function.

### L10: end tags in foreign content (vrh `_ReportHTMLParser.handle_endtag`)

| Claim | Sources | Label |
| :--- | :--- | :--- |
| End tags at an SVG/MathML node (integration points included) are processed by the foreign-content rules; only start tags and characters at integration points go to the HTML rules. | web-whatwg-parsing | ENTAILED |
| `</br>` and `</p>` in foreign content pop up to the nearest MathML text integration point, HTML integration point or HTML element and are then reprocessed with the HTML rules. | web-whatwg-parsing | ENTAILED |
| In the HTML rules `</br>` acts as a `<br>` start tag, and `</p>` without a `p` in button scope inserts an empty `p` element. | web-whatwg-parsing | ENTAILED |
| Any other end tag in foreign content pops to a foreign ancestor with the same name; when the walk reaches an HTML element, the token goes to the HTML rules. | web-whatwg-parsing | ENTAILED |
| SVG `foreignObject`/`desc`/`title` and MathML `mi mo mn ms mtext annotation-xml` are scope markers and in the special category, so HTML end tags do not reach past them. | web-whatwg-parsing | ENTAILED |
| Chrome 158 agrees on two scope cases: `</p>` inside an SVG `desc` inserts an empty `p` there and leaves the outer `p` open (sample I); `</p>` inside `foreignObject > div` inserts an empty `p` in the `div` (sample J). | probe-vrh | ENTAILED |
| In HTML content `style`, `noframes` and `noscript` (scripting on) are raw text and `title` is RCDATA. | web-whatwg-parsing | ENTAILED |
| The gate pops to the nearest open element with the same name anywhere on the stack and ignores an unmatched end tag; Chrome 158 confirms the browser side: after `</p>` in an SVG, `<style>` and `<noscript>` are HTML raw text, so a quote trick makes an `<img onerror>` live (samples E, G) that the gate passes; after `</br>`, `<title>` is RCDATA and the handler is inert (sample F) while the gate flags it. | probe-vrh, probe-code-facts | ENTAILED |

### L11: platforms

| Claim | Sources | Label |
| :--- | :--- | :--- |
| A local POSIX host exists: WSL2 Ubuntu 24.04 with Python 3.12.3 ran the L6 probe. | probe-perf-l6 | ENTAILED |

The CI matrix of all three repos is `ubuntu-latest`, `windows-latest`, `macos-latest` with Python 3.10 and 3.12 (read from each `.github/workflows/ci.yml`; a repository fact, not a ledger record).

### L12: second clean-room review of the run-2 fixes

| Claim | Sources | Label |
| :--- | :--- | :--- |
| The run-2 changes are inside the commits `77be47e` (sbx), `89d01fd` (perf) and `487ec99`..`d4a2f00` (vrh), together with run 1; the run-1 diffs in `cleanroom_run1/diffs/` apply cleanly to each commit's parent, so the run-2 delta can be rebuilt. | probe-l12-delta | ENTAILED |
| Rebuilt run-2 delta, mirrored skill copies included: sbx 19 files +2732/-399, perf 19 files +1826/-230, vrh 19 files +3001/-372. | probe-l12-delta | ENTAILED |

## Unresolved / Limitations

- **Rice's theorem** is cited from a tertiary source (Wikipedia). It is used only as background for "the general case is undecidable"; no acceptance criterion depends on it.
- **Process-group inheritance** (L6) rests on the prototype run and fork's "exact copy" wording, not on an excerpt that names the process group (`PARTIALLY_SUPPORTED`). The L6 tests on Linux and macOS will check it directly.
- **macOS** was not probed. The L6 design uses only POSIX calls the sources describe, but the first macOS evidence will come from CI.
- **pytest behaviour** is taken from the docs; pytest is not installed on this host, so no pytest run was made. The L1 run-time demonstration used `unittest`.
- **`playwright-ct.config.*`** (Playwright component testing) is not in the fetched loader file, so it is not covered by a hard criterion.
- **Chrome** is the only browser used for L9/L10 parity (158.0.8127.109, Windows). The WHATWG and CSS sources are normative; the browser run only confirms them on these samples.
- **CuPy event flags** (blocking vs non-blocking) are not modelled, as stated under L7.
- **L8** has no complete fix without a real sandbox; this brief does not claim one.

## Sources

Web sources (all saved under `sources/`, hashes in the ledger):

- web-whatwg-parsing: <https://html.spec.whatwg.org/multipage/parsing.html>
- web-svg2-styling: <https://www.w3.org/TR/SVG2/styling.html>
- web-css-cascade-5: <https://www.w3.org/TR/css-cascade-5/>
- web-py-subprocess: <https://docs.python.org/3/library/subprocess.html>
- web-py-os: <https://docs.python.org/3/library/os.html>
- web-posix-kill: <https://pubs.opengroup.org/onlinepubs/9799919799/functions/kill.html>
- web-posix-setsid: <https://pubs.opengroup.org/onlinepubs/9799919799/functions/setsid.html>
- web-posix-read: <https://pubs.opengroup.org/onlinepubs/9799919799/functions/read.html>
- web-posix-fork: <https://pubs.opengroup.org/onlinepubs/9799919799/functions/fork.html>
- web-posix-shell: <https://pubs.opengroup.org/onlinepubs/9799919799/utilities/V3_chap02.html>
- web-posix-true: <https://pubs.opengroup.org/onlinepubs/9799919799/utilities/true.html>
- web-torch-cuda-synchronize: <https://docs.pytorch.org/docs/2.15/generated/torch.cuda.synchronize.html>
- web-torch-cuda-stream: <https://docs.pytorch.org/docs/2.15/generated/torch.cuda.Stream_class.html>
- web-torch-cuda-event: <https://docs.pytorch.org/docs/2.15/generated/torch.cuda.Event.html>
- web-torch-cuda-notes: <https://docs.pytorch.org/docs/2.15/notes/cuda.html>
- web-torch-mps-synchronize: <https://docs.pytorch.org/docs/2.15/generated/torch.mps.synchronize.html>
- web-torch-cuda-current-stream: <https://docs.pytorch.org/docs/2.15/generated/torch.cuda.current_stream.html>
- web-cupy-stream: <https://docs.cupy.dev/en/stable/reference/generated/cupy.cuda.Stream.html>
- web-cupy-event: <https://docs.cupy.dev/en/stable/reference/generated/cupy.cuda.Event.html>
- web-cupy-device: <https://docs.cupy.dev/en/stable/reference/generated/cupy.cuda.Device.html>
- web-numba-cuda-host: <https://numba.readthedocs.io/en/stable/cuda-reference/host.html>
- web-vitest-guide: <https://vitest.dev/guide/>
- web-vitest-config: <https://vitest.dev/config/>
- web-vitest-include: <https://vitest.dev/config/include>
- web-playwright-config-docs: <https://playwright.dev/docs/test-configuration>
- web-playwright-configloader: <https://github.com/microsoft/playwright/blob/13f054782a4143f82f32141904867b375427141e/packages/playwright/src/common/configLoader.ts>
- web-cypress-configuration: <https://docs.cypress.io/app/references/configuration>
- web-npm-test: <https://docs.npmjs.com/cli/v11/commands/npm-test/>
- web-npm-scripts: <https://docs.npmjs.com/cli/v11/using-npm/scripts/>
- web-py-functions: <https://docs.python.org/3/builtins/functions.html>
- web-py-importlib: <https://docs.python.org/3/library/importlib.html>
- web-py-sys: <https://docs.python.org/3/library/sys.html>
- web-py-atexit: <https://docs.python.org/3/library/atexit.html>
- web-py-constants: <https://docs.python.org/3/builtins/constants.html>
- web-wikipedia-rice: <https://en.wikipedia.org/wiki/Rice%27s_theorem>
- web-pytest-skipping: <https://docs.pytest.org/en/stable/how-to/skipping.html>
- web-pytest-parametrize: <https://docs.pytest.org/en/stable/how-to/parametrize.html>

Local probes (`source_type: local_probe`): probe-sbx, probe-systemexit, probe-perf-l6, probe-perf-l7, probe-vrh, probe-l12-delta, probe-code-facts.
