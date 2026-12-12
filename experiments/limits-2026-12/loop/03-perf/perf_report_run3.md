# Perf stage, run 3 (after the CI fix)

**Status: VERIFIED_PASS.** The only code change since run 2 is the CI fix of build run 3 (see `../02-build/ci_fix_r3/verification_ci_fix.md`): the gate's raw-text list is now a fixed tuple instead of the stdlib's. No optimization was made in this stage.

Final gate sha256 (first 16 hex characters): `7308600ab0e3e36c`. HEAD before the experiment: `gate_head_snapshot.py`. Gate before the CI fix: `../02-build/ci_fix_r3/gate_before_ci_fix.py`.

**Load:** OpenCode, Antigravity and Slimjet were not running. The Claude desktop app processes used about 3 of 12 cores in a 5 s sample. `bench_l9.py` alternates before and after in fresh processes. Python 3.15.0, Windows.

## AC-L9-7: final gate vs HEAD (bound: median ratio <= 1.20)

| Run file | Page | Runs | Median before (s) | Median after (s) | Ratio | Range before (s) | Range after (s) | Outcome |
| :--- | :--- | :-: | ---: | ---: | ---: | :--- | :--- | :--- |
| `bench_l9_cifix_ab_attrs.json` | attribute-heavy | 5 | 0.555 | 0.515 | 0.928 | 0.445-0.639 | 0.419-0.580 | same `0 0 0` |
| `bench_l9_cifix_ab_attrs_9runs.json` | attribute-heavy | 9 | 0.607 | 0.491 | 0.810 | 0.430-1.465 | 0.403-1.318 | same `0 0 0` |
| `bench_l9_cifix_ab_noattrs.json` | no attributes | 5 | 15.377 | 0.409 | 0.027 | 13.974-19.530 | 0.349-0.486 | same `0 0 0` |

## Cost of the CI fix (informational)

| Run file | Page | Runs | Median before fix (s) | Median after fix (s) | Ratio | Outcome |
| :--- | :--- | :-: | ---: | ---: | ---: | :--- |
| `bench_l9_cifix_vs_beforefix_attrs.json` | attribute-heavy | 5 | 0.450 | 0.459 | 1.020 | same `0 0 0` |

The bench page contains none of the four elements the fix adds, so no cost was expected. The 1.020 ratio is within the per-run range.

## Regression evidence

`regression_run3.log` (`OVERALL_FAIL_FLAG=0`) was produced in build run 3 on this same code. No file changed between that run and these benchmarks, so it is reused here, with `--allow-preexisting` and a stated reason. Results:

- static gate 6 files PASS
- full suite 191 OK on Python 3.15, on 3.10, and on 3.15 with the old-parser raw-text list
- copies identical; docs gate exit 0
- verdicts before and after the fix: 0 differences in 7 tracked and 1505 disk HTML files
- Chrome parity 28 / 67 / 5 cases, 0 mismatches

## loop_guard (`../02-build/loop_guard_vrh.json`, run 4)

Iteration 4 (`loop_guard_vrh_perf_run3.log`) records the build checks plus the two A/B checks again (`ab_l9_attrs_ratio_le_1_20`, `ab_l9_outcome_parity`). Result: VERIFIED_PASS, exit 0, no regressions, no missing checks, no tampered tests.
