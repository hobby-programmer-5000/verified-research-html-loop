# Triage of review_sbx.md (orchestrator re-runs)

Re-run 2026-12-11 with the reviewer's probes (`repro_sbx/r_loopguard.py`, `repro_sbx/v2/r_lg2.py`,
`repro_sbx/r_gates.py`, `repro_sbx/r_launch.py`) against the repo's current `scripts/`, plus single-file checks.

| Finding | Re-run | Current result | Verdict |
| :--- | :--- | :--- | :--- |
| F1 high, new conftest/pytest.ini/aliased exit | `r_loopguard.py` B1-gap lines | record rc 0 VERIFIED_PASS, files locked | CONFIRMED (design decision by user) |
| F2 medium, `--allow-test-update` retires checks / deletes files | `r_lg2.py` 1c | VERIFIED_PASS, `retired_checks: [test_add]` | CONFIRMED (design decision by user) |
| F3 medium, commented-out assertion | `r_lg2.py` 2 | VERIFIED_PASS (control: deleted assert gives 13) | CONFIRMED |
| F4 medium, legitimate skip/xfail/todo in new tests | `r_loopguard.py` B1-FP, `r_lg2.py` 3, 4 | exit 13 even with `--allow-test-update` | CONFIRMED (design decision by user) |
| F5 medium, conda `env/` walked | `r_gates.py` conda case | FAIL `python_compile` (HEAD PASS) | CONFIRMED (regression) |
| F6 medium, TSX/JSX false positives | `tsx/Img.tsx`, `v2/jsx/Apos.jsx`, Paren.jsx | exit 1 | CONFIRMED (regression) |
| F7 medium, classic script checked as CommonJS | own `<script>const module=...` page | exit 1 | CONFIRMED (regression) |
| F8 low, stray conflict marker | `r_gates.py` | PASS (HEAD exit 2) | CONFIRMED (regression) |
| F9 low, Latin-1 `.env` dropped | `r_gates.py` | NO_FILES_CHECKED alone; PASS when mixed | CONFIRMED |
| F10 low, `build/` excluded at any depth | `r_gates.py` | NO_FILES_CHECKED / PASS | CONFIRMED |
| F11 low, `.cmd` argument injection | `r_launch.py` | `x|whoami` runs whoami | CONFIRMED |
| F12 low, holdout-only first record | `r_loopguard.py` B2-edge | VERIFIED_PASS | CONFIRMED |
| F13 low, README not updated (exit 4) / new runner configs never locked | `r_gates.py`, `r_lg2.py` 5, 5b | exit 4 undocumented; configs VERIFIED_PASS | CONFIRMED |
| F14 low, CI mutant timeout 20 s to 180 s | `ci.yml` diff | as stated | ACCEPTED (justify in commit/README or lower) |
| F15 low, surviving hand mutants | reviewer's results files | n/a | ACCEPTED (add tests) |
