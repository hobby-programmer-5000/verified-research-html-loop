# Stage 2 build verification: verified-research-html-loop (vrh)

Terminal status: **VERIFIED_PASS**

Repo: `C:/Users/ckstn/gemini-skills/verified-research-html-loop`, working tree only (nothing committed, pushed or switched).
Copy kept in sync: `.claude/skills/verified-research-html-loop/` (SKILL.md, LICENSE, scripts/, references/ identical, checked with `git diff --no-index`).

## Counts

- Bugs: 28 in spec, 28 reproduced on the original code, 28 fixed, 0 NOT_REPRODUCED.
- Doc claims: 16 corrections applied (P-1, P-2, P-5, P-8, P-11, P-21, P-24, P-25, P-26, P-27, P-34, S-1, S-11, S-16, C-2, C-7). C-1 (UNVERIFIED, "60 papers") left as is.
- Tests: 43 before, 76 after (33 new in `tests/test_audit_fixes.py`; the 14 locked tests in `tests/test_research_gates.py` unchanged).

## Bugs: AC → test → result

All new tests are in `tests/test_audit_fixes.py`. "Before" = the final test file run against `git show HEAD:scripts/*.py` copies: 33 tests, 70 failures + 13 errors across subtests; 32 of 33 tests fail. The one that passes on HEAD, `test_ac_vrh_b1_dark_override_of_same_selector_wins`, is a no-false-positive guard for the B1 fix (a correct dark override must stay clean); the B1 bug test itself fails on HEAD. "After" = current tree.

| AC | Test | Before | After |
|---|---|---|---|
| AC-vrh-B1 | `TestHtmlThemes.test_ac_vrh_b1_unconditional_token_rule_rechecked_with_dark_tokens` (+ guard `test_ac_vrh_b1_dark_override_of_same_selector_wins`) | FAIL (guard passes) | PASS |
| AC-vrh-B2 | `TestHtmlThemes.test_ac_vrh_b2_dark_page_background_from_unconditional_body_rule` | FAIL | PASS |
| AC-vrh-B3 | `TestHtmlSvg.test_ac_vrh_b3_negative_dy_moves_text_up` | ERROR | PASS |
| AC-vrh-B4 | `TestHtmlSvg.test_ac_vrh_b4_tspan_without_x_continues_the_line` | FAIL | PASS |
| AC-vrh-B5 | `TestHtmlSvg.test_ac_vrh_b5_default_and_currentcolor_fill_are_checked` | FAIL | PASS |
| AC-vrh-B6 | `TestHtmlSvg.test_ac_vrh_b6_dark_theme_applied_to_svg_text` | FAIL | PASS |
| AC-vrh-B7 | `TestHtmlSecurity.test_ac_vrh_b7_style_in_svg_and_noscript_are_parsed_like_a_browser` | FAIL | PASS |
| AC-vrh-B8 | `TestHtmlSecurity.test_ac_vrh_b8_every_external_fetch_is_reported` | FAIL | PASS |
| AC-vrh-B9 | `TestHtmlSecurity.test_ac_vrh_b9_csp_policy_is_parsed` | FAIL | PASS |
| AC-vrh-B10 | `TestBrowserProbe.test_ac_vrh_b10_probe_measures_the_report_every_run` (real Chrome/Edge, 3 runs), `test_ac_vrh_b10_no_document_or_missing_svgs_never_pass`, `test_ac_vrh_b10_browser_without_cdp_is_exit_5_not_pass`, `test_ac_vrh_b10_same_document_compares_decoded_urls` | FAIL/ERROR | PASS |
| AC-vrh-B11 | `TestHtmlInputAndCli.test_ac_vrh_b11_browser_failure_is_a_reported_error_not_a_crash`, `test_ac_vrh_b11_probe_crash_is_contained` | ERROR | PASS |
| AC-vrh-B12 | `TestHtmlInputAndCli.test_ac_vrh_b12_bad_usage_exits_4` | FAIL | PASS |
| AC-vrh-B13 | `TestHtmlInputAndCli.test_ac_vrh_b13_non_utf8_input_and_bom` | FAIL | PASS |
| AC-vrh-B14 | `TestReportTables.test_ac_vrh_b14_whole_number_totals_are_exact` | FAIL | PASS |
| AC-vrh-B15 | `TestReportTables.test_ac_vrh_b15_markdown_emphasis_total_rows` | FAIL | PASS |
| AC-vrh-B16 | `TestReportTables.test_ac_vrh_b16_grand_total_after_subtotals` | FAIL | PASS |
| AC-vrh-B17 | `TestReportTables.test_ac_vrh_b17_units_and_accounting_negatives` | FAIL | PASS |
| AC-vrh-B18 | `TestReportTables.test_ac_vrh_b18_colspan_and_gridspan` | FAIL | PASS |
| AC-vrh-B19 | `TestLedgerGrounding.test_ac_vrh_b19_hidden_url_forms_are_checked` | FAIL | PASS |
| AC-vrh-B20 | `TestLedgerGrounding.test_ac_vrh_b20_grounded_citations_are_accepted` | FAIL | PASS |
| AC-vrh-B21 | `TestLedgerGrounding.test_ac_vrh_b21_conflict_disclosure_must_be_in_prose_next_to_the_citation` | FAIL | PASS |
| AC-vrh-B22 | `TestLedgerLive.test_ac_vrh_b22_transient_results_are_not_cached` | FAIL | PASS |
| AC-vrh-B23 | `TestLedgerLive.test_ac_vrh_b23_doi_resolution_beyond_crossref` | FAIL | PASS |
| AC-vrh-B24 | `TestLedgerGrounding.test_ac_vrh_b24_html_snapshot_excerpts_use_rendered_body_text` | FAIL | PASS |
| AC-vrh-B25 | `TestHtmlThemes.test_ac_vrh_b25_translucent_background_composited_over_page` | FAIL | PASS |
| AC-vrh-B26 | `TestReportTables.test_ac_vrh_b26_github_anchor_slugs` | FAIL | PASS |
| AC-vrh-B27 | `TestLedgerGrounding.test_ac_vrh_b27_bad_authority_tier_is_a_ledger_error` | FAIL/ERROR | PASS |
| AC-vrh-B28 | `TestBrowserProbe.test_ac_vrh_b28_missing_file_is_exit_4_without_a_browser` | FAIL | PASS |

Notes on choices:
- B10: the probe now prefers the page target whose URL is the served report, polls `location.href`/`readyState` until it is the report (re-navigating after 3 s), reads `location.href` in the same evaluation as the measurement, and fails when the measured SVG count is below the document's (`browser_svg_count_mismatch`). No document → `browser_document_timeout`/`browser_cdp_timeout` (exit 5 from the probe, SVG error exit 2 in `verify_html_gates.py`). Real-browser run on this machine: 3/3 FAIL `browser_svg_clip`, svg_count=1 (before: 6/6 PASS with svg_count=0).
- B12: all four scripts exit 4 on usage errors (argparse subclass), matching the documented codes; `--help` still exits 0.
- B13: UTF-8 BOM is accepted everywhere; non-UTF-8 input is a reported `input_not_utf8` error with exit 4 (documented code for undecodable input).
- B14: whole-number columns must match exactly; decimal/percent columns allow half a unit per shown value; a `≈` mark gives a rounded whole-number total the same slack.
- B23: a DOI unknown to Crossref is retried on the doi.org handle API. It is `doi_not_found` (exit 1) only when one service answers 404 and the other does not confirm it; with no definitive answer it is a `live_doi_unverified` warning. This keeps the locked test `test_live_check_wayback_crossref_and_cache` passing.
- B3: the repro calls `_parse_px_size('-1.2em', 14)` directly; that still returns 14.0 because a negative font-size is invalid. Signed offsets now go through `_parse_px_size(..., signed=True)`, and the end-to-end repro (`dy="-1.2em"`) is caught.

## Doc corrections

| AC | File | Change |
|---|---|---|
| AC-vrh-P-1 | `references/literature_frontiers_2026.md` row "Atomic Fact" | "Atomic decomposition boosts recall" removed |
| AC-vrh-P-2 | same row | reworded to the GPT-4/GPT-3.5 Bengali vs Spanish/Arabic extraction-error finding and grounding errors in medium/low-resource languages |
| AC-vrh-P-5 | same row | "some claims need multi-sentence context, so sentence-level labels can miss it", cites arXiv:2405.02228 |
| AC-vrh-P-8 | citation row | "both paradigms depend heavily on retrieval quality" |
| AC-vrh-P-11 | NLI row | "Standalone NLI (DeBERTa) reaches only 0.3157 overall Macro-F1 and recalls 5% of Not Enough Evidence claims" |
| AC-vrh-P-21 | judge row | "may show self-family bias (offered as a possible explanation in arXiv:2510.13898)" |
| AC-vrh-P-24 | rules | citation dropped, marked as the skill's own rule |
| AC-vrh-P-25 | rules | arXiv:2602.18693 kept only for source-level disagreement |
| AC-vrh-P-26 | rules | citation dropped, marked as the skill's own rule |
| AC-vrh-P-27 | rules | arXiv:2610.00689 cited for inequality direction only; unit rule marked as own rule |
| AC-vrh-P-34 | rules | "suggests, but does not show, same-family judge bias" |
| AC-vrh-S-1 | `references/html-svg-multiformat-gates.md`, `README.md` | "Normative" removed; 0.04045 attributed to the informative note under "relative luminance", pre-May-2021 value 0.03928. Also the code comment and the `--contrast-policy` help text. |
| AC-vrh-S-11 | `references/html-svg-multiformat-gates.md` | states the `wcag22+apca` floor is a simplification and gives APCA Bronze simple mode thresholds (Lc 75 body ≥18px/400, 16px/500, 14px/700; Lc 60 other content text; Lc 45 above 36px); APCA is a WCAG 3 candidate, not a W3C standard |
| AC-vrh-S-16 | `references/fact-check-and-provenance.md` | example excerpt now `"(L1 + 0.05) / (L2 + 0.05), where"` |
| AC-vrh-C-2 | `README.md` (two places) | "Verbatim-verified" dropped |
| AC-vrh-C-7 | `README.md` tree | all four test files listed plus the new one; tree marked as main files only |

Behavior docs updated with the fixes: `SKILL.md` (Gate A DOI fallback, cache, URL matching, conflict disclosure; Gate B totals; Gate C security/CSP/dark/browser probe), `references/html-svg-multiformat-gates.md` (parsing, offline list, CSP check, dark pass, tspan layout, fills, translucent backgrounds, browser probe), `references/math-and-anti-slop.md` (table-sum rule), `references/fact-check-and-provenance.md` (DOI handle fallback, link matching, conflict disclosure rule). No new numbers or citations beyond the ledger excerpts.

## Gates

All commands run from the repo root with `python -X utf8 -B` (default interpreter Python 3.15.0).

| Gate | Command | Result |
|---|---|---|
| Baseline suite (before any change) | `python -X utf8 -B -m unittest discover -s tests` | 43 tests OK |
| Full suite, Python 3.15 (final) | `python -X utf8 -B -m unittest discover -s tests -v` | 76 tests OK, 0 skipped (browser tests ran with local Chrome) |
| Full suite, Python 3.10 (final) | `C:/Users/ckstn/AppData/Roaming/uv/python/cpython-3.10-windows-x86_64-none/python.exe -X utf8 -B -m unittest discover -s tests -v` | 76 tests OK |
| CI step 1: copy diff | `git diff --no-index --exit-code {SKILL.md,LICENSE,scripts,references} .claude/skills/verified-research-html-loop/...` | identical (all four) |
| CI step 2: unittest | same as full suite | 76 OK |
| CI step 3: doc gate | `python -X utf8 -B scripts/verify_report_gates.py --strict-slop --no-pii SKILL.md README.md CONTRIBUTORS.md references/fact-check-and-provenance.md references/math-and-anti-slop.md references/html-svg-multiformat-gates.md references/literature_frontiers_2026.md` | 7/7 PASS, 0 warnings, rc 0 |
| Static gate | `python -X utf8 -B ~/.claude/skills/sandbox-build-verify-loop/scripts/run_static_gates.py --strict-security <4 scripts, tests/test_audit_fixes.py, SKILL.md, README.md, references/*.md, and the .claude copies>` | PASS, 20 files, 0 errors, rc 0 |
| loop_guard | `loop_guard.py record --state experiments/skill-audit-2026-12/loop/02-build/loop_guard_vrh.json` after each full run | iteration 1: 75/75, VERIFIED_PASS; iteration 2: 76/76, VERIFIED_PASS, 0 regressions, 0 tampered tests. Warning each time: diff scope 5 files exceeds the recommended 2-file cap (expected: 28 bugs across 4 scripts). 2 of 5 iterations used. |

Mutant smoke: `mutant_smoke.py --root . --source scripts/<file> --test-cmd "<python> -X utf8 -B -m unittest -f tests.test_audit_fixes tests.test_research_gates" --extended-operators --max-mutants 30 --timeout 240 --json`. The selection is spread evenly over each file, so most sites are in code the audit did not touch.

| Script | Sites | Tested | Killed | Timed out | Survivors in changed lines | Resolution |
|---|---|---|---|---|---|---|
| `browser_bbox_probe.py` | 188 | 30 | 16 | 0 | 4 (L267 `line` of probe errors, L389 exit 5 on CDP timeout, L401 `returnByValue`, L421 `line` of count-mismatch error) | L267, L389, L421: new assertions/test (`test_ac_vrh_b10_browser_without_cdp_is_exit_5_not_pass`, line checks in B10/B28). L401: equivalent, see below. |
| `verify_html_gates.py` | 1182 | 30 | 8 | 0 | 4 (L803 URL in style-attr message, L851 `</math>` depth, L1050 chunk advance, L1511 default `line` for probe-crash errors) | new assertions in B7, B8, B4 and B11 tests |
| `verify_report_gates.py` | 372 | 30 | 14 | 0 | 1 (L205 row label in `table_column_unchecked` message) | new assertion in B17 test |
| `verify_evidence_ledger.py` (rerun on final code) | 299 | 30 | 14 | 0 | 6 (L140 skip-tag depth, L460 handle 2xx bound, L476/481/484 early-failure payload, L710 default tier) | new assertions in B24, B23, B13 and B27 tests |

Each of those 15 changed-code survivors except L401 was then re-applied by hand to a scratch copy with the final tests: 14/14 KILLED. Equivalence reason for `browser_bbox_probe.py` L401 (`returnByValue: True` → `False`): the evaluated expression is `JSON.stringify(...)`, which returns a string, and CDP always returns primitive results by value, so the mutant gets the same result. The remaining survivors are in lines this build did not change (color parsing, message truncation in old messages, JSON indent, CLI print paths). They are listed in the raw JSON and are out of this build's scope.

## Open items

- AC-vrh-C-1 ("60 papers", UNVERIFIED) left unchanged as the brief says.
- Survivors in unchanged lines (see table) are not addressed, since this build did not touch that code.
- The full mutant smoke was not rerun after the new assertions were added (one run takes about 45 minutes per script). Instead, each changed-code survivor was re-applied by hand and confirmed killed.
- `_parse_px_size` API: signed offsets need `signed=True`. The spec's B3 repro calls the helper without it and still sees 14.0. The end-to-end behavior is fixed.
- No commit, push or branch change. The unrelated uncommitted files under `experiments/loop-engineering-2026-12/` were not touched.
