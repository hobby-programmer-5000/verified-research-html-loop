# Stage 2 build verification, run 2: verified-research-html-loop (vrh)

Terminal status: **VERIFIED_PASS**. Two places depart from the literal decision text or change a locked test; see "Decisions applied" below.

Repo: `C:/Users/ckstn/gemini-skills/verified-research-html-loop`, working tree only (no commit, push or branch change).
Input: `cleanroom_run1/triage_vrh.md` (F1–F11, all CONFIRMED or ACCEPTED) and `cleanroom_run1/review_vrh.md`.
Copy kept in sync: `.claude/skills/verified-research-html-loop/` (SKILL.md, LICENSE, scripts/, references/ identical, checked with `git diff --no-index`).

## Counts

- Findings: 11 in the triage. 10 fixed (F1–F10), 1 handled with tests (F11). 0 NOT_REPRODUCED: every review probe showed the defect on the run-1 tree.
- Doc changes: `SKILL.md`, `references/html-svg-multiformat-gates.md`, `references/fact-check-and-provenance.md`, `references/math-and-anti-slop.md` (plus their `.claude` copies).
- Tests: 76 before, 97 after. 21 new tests are in `tests/test_review_fixes.py`. Two existing tests were changed for the F3 and F9 decisions (details below).

## Findings: finding → test → result

"Before" means the final `tests/test_review_fixes.py` was run against a rebuilt run-1 tree (HEAD + `cleanroom_run1/diffs/verified-research-html-loop.diff`). "After" means the current tree. All tests are in `tests/test_review_fixes.py`.

| Finding | Test(s) | Before | After | Result |
|---|---|---|---|---|
| RV-vrh-F1 (B7 partial) | `TestForeignContent.test_rv_vrh_f1_title_desc_textarea_in_svg_and_math_hold_live_markup`, `test_rv_vrh_f1_html_rules_still_apply_at_integration_points` | FAIL, FAIL | PASS | fixed |
| RV-vrh-F2 (B5 false positive, regression) | `TestSvgFillCascade.test_rv_vrh_f2_descendant_and_child_selectors_resolve_the_fill` (the review inputs that used to pass), `test_rv_vrh_f2_fill_that_cannot_be_resolved_is_a_warning`, `test_rv_vrh_f2_selector_matcher`, guard `test_rv_vrh_f2_real_low_contrast_is_still_caught` | FAIL, FAIL, ERROR, guard passes | PASS | fixed |
| RV-vrh-F3 (B23/B22) | `TestLedgerFixes.test_rv_vrh_f3_crossref_404_with_doi_org_unreachable_is_unverified` | FAIL | PASS | fixed |
| RV-vrh-F4 (B21 false positive, regression) | `TestLedgerFixes.test_rv_vrh_f4_table_cell_and_separate_callout_disclose_a_conflict` (review inputs), guard `test_rv_vrh_f4_unrelated_callouts_and_tables_still_fail` | FAIL, guard passes | PASS | fixed |
| RV-vrh-F5 (B19 Markdown) | `TestLedgerFixes.test_rv_vrh_f5_markdown_link_destinations_are_decoded` | FAIL | PASS | fixed |
| RV-vrh-F6 (CSP elem/attr) | `TestCspAndCssLeaks.test_rv_vrh_f6_script_src_elem_and_attr_are_checked` | FAIL | PASS | fixed |
| RV-vrh-F7 (image-set, CSS escape) | `TestCspAndCssLeaks.test_rv_vrh_f7_image_set_and_css_escapes_are_found` | ERROR | PASS | fixed |
| RV-vrh-F8 (`<template>` SVG) | `TestTemplateSvg.test_rv_vrh_f8_svg_inside_template_is_not_expected_in_the_browser`, `test_rv_vrh_f8_template_report_passes_the_real_browser_probe` (real Chrome) | FAIL, FAIL | PASS | fixed |
| RV-vrh-F9 (`(1)` footnote, regression) | `TestParenthesisedNumbers.test_rv_vrh_f9_footnote_style_numbers_are_not_a_mismatch` (review input), guard `test_rv_vrh_f9_accounting_reading_still_checked` | FAIL, guard passes | PASS | fixed |
| RV-vrh-F10 (hidden disclosure) | `TestLedgerFixes.test_rv_vrh_f10_hidden_text_is_not_a_disclosure` | FAIL | PASS | fixed |
| RV-vrh-F11 (test gaps) | `TestCoverageGaps.test_rv_vrh_f11_*` (4 tests, one per surviving hand mutant M27, M37, M40, M41) | pass (the code was right) | PASS | tests added. The reviewer's mutants M27, M37, M40 and M41 were applied by hand and the new tests kill all 4. M38: written reason below. |

All four review probe scripts re-run on the final tree: `B7_svg_title`/`B7_math_title` exit 1; `FP_axis_text_dark`, `FP_chart_text_light_darkbg`, `svg_style_with_child_combinator` exit 0; `B23_crossref404_handle_timeout` exit 0 with a `live_doi_unverified` warning and an empty cache, then `B23_rerun_handle_ok` exit 0; `B21_html_table_disclosure`/`B21_separate_callout` exit 0; `B21_hidden_span` exit 2; `B19_md_entity` exit 1; both B9 elem/attr policies exit 1; `B8_image_set`/`B8_css_escape` exit 1; `footnote_paren` exit 0 with a warning; `--browser-bbox rv_vrh/tpl.html` exit 0 (PASS). Side effect: the probe `B20_md_amp` (`&amp;` in a Markdown link) went from a false `ungrounded_url` to exit 0.

## What changed

- **F1** (`verify_html_gates.py` `_ReportHTMLParser`): each node now has a namespace, set by the HTML tree-construction rules for foreign content. Inside `<svg>`/`<math>`, no element switches html.parser to raw text or RCDATA. At HTML integration points (SVG `foreignObject`/`desc`/`title`, MathML `annotation-xml` with an HTML encoding) and MathML text integration points (`mi`/`mo`/`mn`/`ms`/`mtext`), a child is an HTML element again. A breakout start tag (`img`, `p`, `div`, ...) pops out of foreign content. I checked the expectations in Chrome `--dump-dom`. These handlers fire: `svg>title`, `svg>desc`, `math>title`, `math>desc`. These do not fire: `svg>desc>style`, `math>mi>style`, `svg>title>textarea`, `svg>foreignObject>title`. The tests pin both sets. The `_svg_depth`/`_math_depth` counters were removed.
- **F2**: added a Selectors Level 4 subset matcher (type/class/id/attribute selectors, descendant/child/`+`/`~` combinators, structural pseudo-classes, `:is/:where/:not`, `:root`) with specificity and parent pointers. Ancestors outside the SVG are included. It replaces the old `tag` / `svg tag` / `.class` string match in `_node_style_prop`. A match has three values: true, false, or "may match" (for `:has()`, `:lang()`, an unparseable selector). A "may match" rule that would win gives a possible alternative fill. If every possible fill fails, the result is still an error. If they disagree, it is a `svg_fill_unresolved` warning (also in the dark pass, prefixed `[dark]`). User-action states (`:hover` ...) and pseudo-elements never match. An unparseable selector ranks above every real specificity, so its value is always kept as an alternative. Precedence of inline style over the presentation attribute over CSS is unchanged from run 1.
- **F3** (`verify_evidence_ledger.py` `_live_check_doi`): only a doi.org `404` is `doi_not_found`. A Crossref 404 with doi.org at status 0, timeout, 429 or 5xx is `doi_unverified` (warning) and is not cached. A cached `doi_not_found` without `handle_status: 404` (written by the older rule) is checked again instead of replayed.
- **F4** (`_HTMLLinkTextParser`, disclosure rule): each `<table>` is also kept as one block, so a cue in any cell counts for links in other cells. A separate callout counts when it is labelled `discrepanc*`, `methodological delta`, `conflict*`, `불일치` or `상충`. A callout is an `<aside>`, `role="note"`, a `callout`/`discrepancy`/`admonition` class, or a Markdown blockquote. A callout with no links counts for every group; one with links counts only for the groups whose sources it links. A plain paragraph or an unlabelled aside still does not count (guard test).
- **F5**: for Markdown files, URL/DOI extraction and disclosure blocks use the rendered view: backslash escapes removed and entity/numeric references decoded (`[x](https&#58;//...)`, `https\://`, reference definitions, `&amp;`).
- **F6**: `script-src-elem` and `script-src-attr` are checked, each falling back to `script-src` and then `default-src` (CSP3). A policy that leaves one kind unrestricted gets `csp_no_script_restriction`.
- **F7**: CSS escapes are decoded before the URL scan (`url(\68ttps://...)`, `u\72l(...)`). Quoted strings in `image-set()`/`-webkit-image-set()` are scanned too.
- **F8**: SVGs inside `<template>` are marked and left out of `expected_svgs` for the browser probe. They are still audited statically.
- **F9** (`verify_report_gates.py`): see "Decisions applied".
- **F10**: text inside elements with `hidden`, `aria-hidden="true"` or inline `display:none` / `visibility:hidden` is left out of report blocks. Source snapshots (`_html_visible_text`, B24) keep it, because an excerpt may quote collapsed text.

## Decisions applied, and where I departed from them

1. **F9, narrower than the decision text.** The decision says a parenthesised number that does not fit as an accounting negative makes the column `table_column_unchecked`, "not a mismatch". The brief also says never to fix a false positive by weakening a check that catches real defects. I combined the two:
   - The column is checked as accounting negatives when that reading fits the Total.
   - It is `table_column_unchecked` (warning) when it fits only with `(n)` read as a plain number or as a footnote marker (cell left out).
   - It is still `table_total_mismatch` when the Total fits none of the three readings.
   
   Example: `100, (20), Total 150` stays an error, while the review's `5, (1), Total 6` and `100, (20), Total 120` become warnings. If you want the literal rule (warning even when no reading fits), the change is one `if` in `_verify_tables`.
2. **F3 conflicts with a locked test.** The locked test `tests/test_research_gates.py::test_live_check_wayback_crossref_and_cache` had a fake fetcher that returns status 0 for doi.org. It asserted `live_doi_not_found` and a fully cached second run for Crossref 404 + doi.org 0, which is exactly the behavior the F3 decision reverses. I added one fixture line so doi.org answers `404` for `10.1000/bad`. No assertion was changed or removed; the test still checks not-found as an error and the cache replay. This was recorded with `loop_guard.py record --allow-test-update` as a spec-driven change. If you do not accept it, revert that two-line hunk and F3 becomes `BLOCKED_SPEC_CONFLICT`.
3. **Run-1 tests changed for the same decisions** (`tests/test_audit_fixes.py`, not locked):
   - B17 "accounting": the wrong Total changed from `120` to `150`. `120` is now ambiguous and is pinned as a warning in RV-vrh-F9; the mismatch assertion itself is unchanged.
   - B23: `(404, 0)` moved from the not-found list to the unverified list, and `(404, 503)` was added. Both lists keep the same assertions.
4. **F10**: `visibility:hidden` is also treated as hidden, in addition to the three forms in the decision.

## Gates

All commands were run from the repo root with `python -X utf8 -B` (Python 3.15.0 unless stated).

| Gate | Command | Result |
|---|---|---|
| loop_guard new run | `loop_guard.py new-run --state experiments/skill-audit-2026-12/loop/02-build/loop_guard_vrh.json --reason loop/02-build/cleanroom_run1/triage_vrh.md` | NEW_RUN, run 2, 76 carried checks, 30 locked files |
| Full suite 3.15 (final) | `python -X utf8 -B -m unittest discover -s tests -v` | 97 tests OK, 0 skipped (Chrome present) |
| Full suite 3.10 (final) | `.../cpython-3.10-windows-x86_64-none/python.exe -X utf8 -B -m unittest discover -s tests -v` (3.10.21) | 97 tests OK |
| CI step 1 copy diff | `git diff --no-index --exit-code {SKILL.md,LICENSE,scripts,references} .claude/skills/verified-research-html-loop/...` | identical (all four) |
| CI step 2 unittest | as above | 97 OK |
| CI step 3 doc gate | `scripts/verify_report_gates.py --strict-slop --no-pii SKILL.md README.md CONTRIBUTORS.md references/*.md (4 files)` | 7/7 PASS, 0 warnings, rc 0 |
| Static gate | `~/.claude/skills/sandbox-build-verify-loop/scripts/run_static_gates.py --strict-security` on the 3 scripts, 3 test files, SKILL.md, 3 references and their 7 `.claude` copies | PASS, 17 files, 0 errors |
| loop_guard record | after each full run | iter 1: 97/97 VERIFIED_PASS (`--allow-test-update` for the F3 fixture, see above). iter 2: 97/97 VERIFIED_PASS. iter 3: exit 13 `TEST_TAMPERING_DETECTED`, because `tests/test_review_fixes.py` gained assertions (65 → 69) for mutant survivors after it had been locked in iter 1; its weak-pattern count was unchanged (2, the two `skipUnless(chromium)` decorators). iter 4: re-recorded with `--allow-test-update` for that strengthening: 97/97 VERIFIED_PASS, 0 regressions. 4 of 5 iterations used. |

Mutant smoke used the installed `mutant_smoke.py --root . --source scripts/<file> --test-cmd "<python> -X utf8 -B -m unittest -f tests.test_review_fixes tests.test_audit_fixes tests.test_research_gates" --extended-operators --max-mutants 30 --timeout 300 --json`. I ran it on the code before the last small change (the unparseable-selector rank), then hand-checked the survivors in changed code against the final code.

| Script | Sites | Tested | Killed | Timed out | Survivors in code changed in run 2 | Resolution |
|---|---|---|---|---|---|---|
| `verify_html_gates.py` | 1588 | 30 | 8 | 1 | L1210 (`nth-last-of-type` `-`→`+`), L1283 (specificity `+`→`-`), L1329 (unparseable-selector specificity constant); timeout L985 (`i += 1`→`i += 0` in `_split_top_level`) | New assertions in `test_rv_vrh_f2_selector_matcher` and `test_rv_vrh_f2_fill_that_cannot_be_resolved_is_a_warning`. L1329 now returns `UNKNOWN_SPECIFICITY` (see F2). Re-applied by hand to the final code: L1210, L1283, L1329 KILLED. L985 is an infinite loop on any comma-separated selector; the suite hangs, so the mutant is detected as a timeout. |
| `verify_evidence_ledger.py` | 342 | 30 | 16 | 0 | L170 `self._in_head = True`→`False`, L209 `self._in_head = False`→`True` (lines kept from run 1, inside handlers I rewrote) | Equivalent for valid HTML, same as review mutant M38: every head element that holds text (`title`, `style`, `script`, `noscript`, `template`) is already skipped. Stray text in `<head>` is moved into `<body>` by a browser anyway, so counting it would not be wrong. |
| `verify_report_gates.py` | 379 | 30 | 17 | 0 | none in changed lines | n/a |

The other survivors are in lines this run did not change: color parsing, the APCA threshold, overlap and CLI print paths, live-check payload counters, and heading/anchor checks. They are listed in the JSON outputs and are out of scope.

## Open items

- F9 and F3: two departures from the literal decision text (see "Decisions applied" 1 and 2). Each can be reverted in one place if you disagree.
- Not changed, noticed while doing F2: an SVG presentation attribute (`fill="#fff"`) still outranks author CSS rules. In browsers any CSS rule overrides it. This is the run-1 behavior and outside the findings.
- Breakout end tags in foreign content (`</p>`, `</br>` inside `<svg>`) are not modelled. Only start tags are.
- The full mutant smoke was not re-run after the last small change (one run of the HTML script takes about 35 minutes). The affected survivors were re-applied by hand instead.
- Performance: a synthetic page with 2,000 SVG text nodes and 300 CSS rules audits in about 4 s with the new matcher (selector parsing, lists and specificity are cached).
- No commit, push or branch change. The earlier uncommitted files under `experiments/loop-engineering-2026-12/` were not touched. Under `experiments/skill-audit-2026-12/`, only this file and the run-2 records in `loop_guard_vrh.json` were written.
