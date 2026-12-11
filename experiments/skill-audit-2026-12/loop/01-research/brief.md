# Skill audit 2026-12: research brief

| Repo | Claims checked | Entailed | Partial | Contradicted | Unsupported | Unverified | Bugs (high/med/low) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `sandbox-build-verify-loop` | 40 | 23 | 11 | 3 | 1 | 2 | 19 (3/11/5) |
| `perf-debug-engineering` | 75 | 49 | 17 | 1 | 2 | 6 | 21 (1/14/6) |
| `verified-research-html-loop` | 64 | 47 | 12 | 0 | 4 | 1 | 28 (6/16/6) |

Totals: 179 claims, 68 bugs. Every cited arXiv ID resolved to a real paper on the cited topic. Every quote in `evidence_ledger.json` is checked against a saved copy (`--check-excerpts`).

Corpus-level counts ("60 papers / 204 quotes", "59 papers") and measured results without artifacts ("~1.59x", routing 18/18 and 24/24) could not be checked: the corpora and evaluation sets are not in the repositories. They stay `UNVERIFIED` in the final report.

Method: one fresh-context agent per repo checked the doc claims against the papers and specs it fetched (copies under `sources/`, git-ignored); one more agent per repo looked for bugs and kept a repro for each; a sampled mutation sweep with extended operators marks untested code (`probes/mutation/`). Criteria for the build are in `spec.md`.

