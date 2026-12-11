# Triage of review_perf.md (orchestrator re-runs)

Re-run 2026-12-11 against the current working tree (`skills/perf-debug-engineering/scripts/`, `perf-debug-bench/`)
and HEAD copies (`old/`). Probe files copied to `repro_perf/`.

| Finding | Re-run | Current | HEAD | Verdict |
| :--- | :--- | :--- | :--- | :--- |
| F1 high, regex `/*` blanks the file | `leak_pattern_scan.py lk/regex_strip.js` | `[]` | WEBGL-LEAK-01@2, WEB-FSL-01@4 | CONFIRMED (regression, gate bypass) |
| F2 medium, in-process oracle | `grade_suite.py --task t1` on `byp_tampered_bench` (grader identical to repo) | t1 PASS 5/5 with a tampered `ledger.py` | n/a | CONFIRMED (design question for the user) |
| F3 medium, fetchone loop | `lk/fetch_walk.py` | SQL-NPLUS1-01@2 HIGH | `[]` | CONFIRMED (regression) |
| F4 medium, aliased/stream sync | `lk/alias_sync.py`, `lk/stream_sync.py` | GPU-BENCH-01@6 HIGH | only GPU-PREC-01 | CONFIRMED (regression) |
| F5 medium, single quotes on Windows | `bench_guard.py --cmd-before "python -c 'print(12345)'"` | PASS, output `''` | PASS, output `12345` | CONFIRMED (regression) |
| F6 medium, timeout on .cmd shim | `--cmd-before slowshim.cmd --timeout 2` | FAIL "timed out after 2 s", elapsed 16 s | n/a | CONFIRMED |
| F7 low, superscript digits | `visual_quality_probe.py --frames-dir nk` | ValueError crash | report | CONFIRMED (regression) |
| F8 low, quote in regex | `lk/regex_quote.js` | `[]` | `[]` | CONFIRMED (B17 partly fixed) |
| F9 low, surviving mutants | reviewer's `tools/mutate.py` | n/a | n/a | ACCEPTED (add tests) |
| F10 low, flaky test in ledger | `loop_guard_perf.json` iterations 1-2 | n/a | n/a | ACCEPTED (record in report; locked test unchanged) |
