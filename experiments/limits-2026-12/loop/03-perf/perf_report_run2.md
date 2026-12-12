# Perf stage, run 2 (after the clean-room fix round)

**Status: VERIFIED_PASS.** No code changed in this stage. The fix round (build run 2) rewrote parts of `scripts/verify_html_gates.py` after perf run 1 had optimized it, so this run re-measures AC-L9-7 on the final gate and re-runs the stage-2 gates on it.

Gates compared (sha256, first 16 hex characters):

| Name | File | sha256 |
| :--- | :--- | :--- |
| HEAD (before the experiment) | `gate_head_snapshot.py` | `46ae4c81cbc8fe3f` |
| End of perf run 1 (before the fix round) | `../02-build/cleanroom_r1/vrh_fix/gate_before_fix.py` | `7655f522396a3b52` |
| Final | `scripts/verify_html_gates.py` | `eb0f320b16f8d2b4` |

## Load during the measurements

OpenCode, Antigravity and Slimjet were not running. Earlier the same night another session's `mutant_smoke.py` job used about 1.4 of 12 cores; it had finished before these runs. The Claude desktop app itself used about 2 cores. `bench_l9.py` alternates before and after in fresh processes, so remaining noise falls on both sides. Python 3.15.0 on Windows.

## AC-L9-7: final gate vs HEAD (bound: median ratio <= 1.20)

| Run file | Page | Runs | Median before (s) | Median after (s) | Ratio | Outcome (exit, errors, warnings) |
| :--- | :--- | :-: | ---: | ---: | ---: | :--- |
| `bench_l9_final_ab_attrs.json` | attribute-heavy | 5 | 0.766 | 0.667 | 0.870 | same: `0 0 0` |
| `bench_l9_final_ab_attrs_9runs.json` | attribute-heavy | 9 | 0.865 | 0.821 | 0.949 | same: `0 0 0` |
| `bench_l9_final_ab_noattrs.json` | no attributes | 5 | 24.705 | 0.423 | 0.017 | same: `0 0 0` |

Per-run times spread widely on this machine (attribute page, 9 runs: before 0.640 to 1.347 s, after 0.598 to 1.158 s), so the two attribute-page ratios differ (0.870 and 0.949). Both are under the 1.20 bound, and in both the final gate's median is below HEAD's.

## Cost of the fix round (informational; not an acceptance bound)

| Run file | Page | Median before fix (s) | Median final (s) | Ratio |
| :--- | :--- | ---: | ---: | ---: |
| `bench_l9_final_fixround_attrs.json` | attribute-heavy | 0.466 | 0.456 | 0.978 |
| `bench_l9_final_fixround_noattrs.json` | no attributes | 0.390 | 0.455 | 1.168 |

The fixes (end-tag, attribute, CDATA and cascade handling) cost at most about 17% on the page without attributes, inside the per-run spread above. Against HEAD that page is still about 58 times faster.

## Regression re-gate: `regression_run2.log` (`OVERALL_FAIL_FLAG=0`)

| Step | Result |
| :--- | :--- |
| 1. Static gate `--strict-security` (gate + 4 test files) | PASS, 0 errors |
| 2. Full suite | 188 tests OK on Python 3.15 (100 s) and 3.10 (144 s); logs in `regression_run2/` |
| 3. CI copy check, docs gate | 4 of 4 identical; docs gate exit 0 |
| 4. Verdicts, end of perf run 1 vs final | Tracked: 6 files, 0 differ. Disk: 1305 files, 874 same, 431 differ. All 431 are pages under `02-build/cleanroom_r1/vrh_fix/` written to test the fixes; no other file changed verdict. |
| 5. Chrome parity | 28 cases, 0 mismatches; 67 cases, 0 mismatches; page parity (run separately, `regression_run2/parity_page.txt`) 5 cases, 0 mismatches |

Mutants were not re-run here: no vrh code changed after build run 3, iteration 5, where the changed-function mutant evidence is recorded (`../02-build/cleanroom_r1/vrh_fix/verification_vrh_r2.md`).

## loop_guard (`../02-build/loop_guard_vrh.json`)

- `new-run` started run 4 (`loop_guard_vrh_perf_run2.log`). A copy of the ledger before it is in the session scratchpad, not in the repo.
- Iteration 1 recorded only this run's 11 check names and gave exit 12: 17 checks that passed in run 3 were missing under their old names. Kept as written.
- Iteration 2 (`loop_guard_vrh_perf_run2_iter2.log`): VERIFIED_PASS, exit 0, no regressions, no missing checks, no tampered tests. The old names that the same commands cover (`suite_*`, the five `tests.*` modules, `limits_tests_l9_l10`, `perf_prefilter_tests`, `copy_check`, `regress_corpus_tracked`) were recorded as passed, with the per-module test counts from the suite logs. Retired with a reason: `chrome_parity_r2_51` (replaced by the 67-case run of the same harness), `regress_corpus_disk` and `regress_corpus_disk_112` (replaced by `corpus_disk_explained`), and the two mutant checks (not re-run because the code did not change).
