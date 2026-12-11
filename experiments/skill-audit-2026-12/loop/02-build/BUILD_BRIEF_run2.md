# Build brief, run 2 (one repo per agent)

Stage 2 again, now to fix the clean-room review findings that the orchestrator reproduced. Same rules as
`loop/02-build/BUILD_BRIEF.md` (read it: gates, copy sync, Python 3.10, no commit/push/branch switch), with these
changes:

- Input: `loop/02-build/cleanroom_run1/triage_<short>.md` (the verdict table; fix every CONFIRMED or ACCEPTED row) and
  the full findings in `loop/02-build/cleanroom_run1/review_<short>.md` (repros in the folder next to it). The
  original criteria are still in `loop/01-research/spec.md`; a fix must keep its AC test passing.
- Before your first change: `loop_guard.py new-run --reason loop/02-build/cleanroom_run1/triage_<short>.md` on the
  existing `loop/02-build/loop_guard_<short>.json` (installed loop_guard). Iteration cap 5 restarts.
- Each finding gets a regression test tagged `RV-<short>-F<n>` that fails on the current tree and passes after the fix.
  A regression (the gate now rejects input it accepted before) also gets a test with the input that used to pass.
- Never fix a false positive by weakening a check that catches real defects; narrow it instead and keep both tests.
- Output: `loop/02-build/verification_<short>_run2.md` (same structure as run 1). Do not overwrite run-1 files.
