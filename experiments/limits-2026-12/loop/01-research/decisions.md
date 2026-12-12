# User decisions on design.md "Questions for the user" (2026-12-12)

| Q | Limit | Decision |
|---|---|---|
| Q1 | L3 | Default: a per-param xfail in a new file is accepted without a flag only with `raises=` and `strict=True` (or strict xfail in the tracked config) and at least one unmarked sibling parameter. |
| Q2 | L1 | Default: dynamic code (exec of a computed string, computed getattr on os/sys, ctypes) needs `--allow-test-update --reason`; literal forms such as `getattr(os, '_exit')` are blocked outright. |
| Q3 | L2 | Default: `vite.config.*` is a runner config only in a Vitest project with no `vitest.config.*` beside it. |
| Q4 | L1/L2 | Default (not asked: the question tool takes 4 questions at most): existing files of newly tracked kinds are adopted at `new-run`; a plain `record` needs the flag and a reason. |
| Q5 | L8 | Default: an oracle-tamper suspicion is a visible note only; the grade stays as measured. |
