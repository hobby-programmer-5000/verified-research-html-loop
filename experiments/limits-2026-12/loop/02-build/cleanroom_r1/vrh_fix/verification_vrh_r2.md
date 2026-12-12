# vrh build run 2: fixes for clean-room review round 1 (`triage_r1.md`, vrh section)

Back-edge from the clean-room review. Scope from the user decision in `triage_r1.md`: every high and medium finding
fixed with a fail-before regression test; lows fixed where a few lines; the rest documented.
Gate before the fixes: `gate_before_fix.py` (sha256 `7655f522…`, identical to `scripts/verify_html_gates.py` and the
`.claude/skills` mirror at the start). Gate after: `scripts/verify_html_gates.py` = mirror (sha256 `9069a208…`).
Diff to the snapshot: +662 / −100 lines in the gate, 3 paragraphs in `references/html-svg-multiformat-gates.md`
(both copies), new test file `tests/test_cleanroom_limits_r1.py` (44 tests). No existing test was edited.

All outputs of this run are in this folder (`vrh_fix/`), new names only. Chrome: `C:\Program Files\Google\Chrome\Application\chrome.exe`
(158) `--headless=new`, throwaway profiles under this folder, local files only (127.0.0.1 servers only in the saved
fetch repros).

## 1. Findings

Test ids are in `tests/test_cleanroom_limits_r1.py`. "Fail before" = the same test file run with
`VRH_GATE_UNDER_TEST=gate_before_fix.py` (final file: `tests_before_fix_iter3b.log`, 39 of 44 tests fail; the 5 that
pass are guards or mutant-killing tests of code that was already right, named below; first version:
`tests_before_fix_iter1.log`, 27 of 31). "Pass after" = `detached/full_suite_iter3.log` (186 tests, Python 3.15.0 and
3.10.21; see §5 for two unrelated flaky tests) and `detached/full_suite_iter2b.log` (173 tests before the mutant
tests were added).
Repro re-runs with Chrome: `detached/repros_after_iter2b.log` (copies of the reviewer's repros in `rr/repros`, gate =
repo gate); before-fix runs of the same repros: `repros_before_fix_nochrome.txt`.

| Finding | Fix | Tests (fail before → pass after) | Repro + Chrome after |
| :--- | :--- | :--- | :--- |
| **B1 / A2** (high) end tags vs special elements and foreign content | `_close_element` / new `_html_end_tag` / `_adoption_agency`: an end tag that reaches HTML content from SVG/MathML is handled by the "in body" rules: `</body>`, `</html>` pop nothing; `</p>` button scope; block end tags (`address`…`ul`, `applet`, `marquee`, `object`, `dd`, `dt`, `li`) need the element in default / list-item scope; `</h1>`–`</h6>` close any open heading in scope; table end tags use table scope; `</form>` removes only the form; `</template>` pops to the template; formatting end tags (`a b big code em font i nobr s small strike strong tt u`) run the adoption agency algorithm (outer loop ≤ 8, inner counter 3, clones of formatting elements, reparenting under the furthest block); any other end tag pops to an HTML element of its name unless a special element comes first (then ignored). From foreign content, a walk that reaches an HTML `<template>` ignores the token unless it is `</template>`. `/>` on a non-void HTML element is ignored (the element stays open). | `test_cr1_b1_any_other_end_tag_stops_at_special_element`, `_block_end_tag_needs_element_in_scope`, `_body_and_html_end_tags_pop_nothing`, `_heading_end_tag_closes_any_open_heading`, `_formatting_end_tags_run_the_adoption_agency_stack_steps`, `_form_end_tag_removes_only_the_form`, `_template_end_tag_from_foreign_content`, `test_cr1_b7_selfclosing_html_element_stays_open` (all fail before). Guards (pass before and after): `_scoped_end_tags_close_through_foreign_content`, `_optional_end_tags_still_close` (`<td>a<td>b</tr>`, `<li>a<li>b<span>c</ul>`). | `b1_endtag_special_scope`, `b1_chrome`: all 4 payloads exit 1 `inline_handler`, Chrome ran all 4; control `b_over_div_adoption` exit 0, Chrome did not run it. |
| **B2 / A1** (high) `annotation-xml` encoding | Exact ASCII-case-insensitive match (`str.translate` on A–Z only, no trimming); first duplicate attribute wins. | `test_cr1_b2_annotation_xml_encoding_is_not_trimmed`, `_first_encoding_attribute_wins` | `b2_annotation_xml_encoding`: both exit 1; Chrome ran both. |
| **B3** (medium) duplicate attributes | `handle_starttag` builds the attribute map with `setdefault` (first wins) for every check (URIs, handlers, ids, styles). | `test_cr1_b3_duplicate_attributes_first_one_counts` | `b3_duplicate_attrs`: `dangerous_uri` / `external_resource`; Chrome ran the `javascript:` href. |
| **B7** (high) self-closing raw text, `<![CDATA[` in HTML | `handle_startendtag`: HTML `<style/>`, `<xmp/>`, `<noscript/>`, `<noembed/>`, `<noframes/>` stay open and switch the tokenizer to raw text. `<title/>`, `<textarea/>`: closed at once as before (pinned by `test_rv_vrh_f1_same_result_on_html_parser_without_rcdata`, see §2) **and** the browser's reading is audited: the markup after the matching `</title>` / `</textarea>` is parsed by a second parser (shared budget of 8 readings; past it, security error `unaudited_rcdata_reading`) and its findings are reported with their own line numbers. `parse_html_declaration`: `<![CDATA[` when the current node is HTML is a bogus comment that ends at the first `>`; in SVG/MathML it stays a CDATA section. | `test_cr1_b7_selfclosing_raw_text_elements_start_raw_text`, `_selfclosing_rcdata_elements_audit_the_browser_reading`, `_rcdata_second_readings_have_a_budget`, `_cdata_in_html_content_is_a_bogus_comment` | `b7_selfclosing_rawtext_and_cdata`: all 5 exit 1 `inline_handler`; Chrome ran all 5. |
| **A3** (medium) CSS escapes in `@import` | `@import` is searched in the CSS after escape decoding (`_css_unescape`), and an escaped at-keyword (`@\69mport`, `@\6d edia`) is decoded before the at-rule is classified. | `test_cr1_a3_escaped_import_string_and_at_keyword`, `_escaped_media_at_keyword` | `a2_css_import_escape`: both escaped forms exit 1 `external_css_resource`; `a2_chrome_fetch_check`: Chrome fetched both (unchanged evidence). |
| **B4** (medium) dropped rules beat the attribute | New per-theme media evaluation (`_media_matches`: `print` and unknown media types false, `screen`/`all` true, `prefers-color-scheme` per theme, other features "may match", `not`/`only`/`and`/lists). Selector lists with an invalid member are dropped (`_selector_list_status`: unknown non-prefixed pseudo-class, also inside `:not()`/`:has()`); a member the gate cannot parse or a vendor-prefixed unknown pseudo makes the rule "may match". Invalid declaration values are dropped in the cascade (`_valid_decl_value` for `fill`, `stroke`, `color`, `font-size`, `font-weight`, `text-anchor`; `var()`/`env()` kept). | `test_cr1_b4_print_media_rule_does_not_apply_on_screen`, `_undecidable_media_rule_only_may_apply`, `_selector_list_with_an_invalid_selector_is_dropped`, `_invalid_declaration_values_are_dropped` | `b6_invalid_rule_values_beat_attribute`: unitless rule exit 2 (Chrome font-size 12px); `b_cascade_chrome` print/invalid list: gate FAIL = Chrome FAIL. |
| **B5** (medium) dark theme source order | `_extract_css_themes` keeps every rule with its light/dark applicability in source order; the dark SVG cascade uses all rules that apply in dark (`dark_all`), so an earlier dark rule loses to a later unconditional rule of equal or higher specificity, and `prefers-color-scheme: light` rules are not applied in dark. | `test_cr1_b5_earlier_dark_rule_loses_to_later_rule`, `_light_scheme_rules_do_not_apply_in_dark` | `b_cascade_chrome`: 4 dark cases gate dark FAIL = Chrome dark FAIL. |
| **B6** (medium) `:has()` on background rect | The canvas and local background `<rect>` fills keep their "may match" alternatives; text is judged against every fill × background pair; disagreement gives `svg_fill_unresolved` ("contrast on #111111 or #FFFFFF not confirmed"), all-fail stays an error. | `test_cr1_b6_may_match_rule_on_canvas_rect_is_reported`, `_on_local_rect_is_reported` | `b_cascade_chrome` `rect_has_rule_ignored`: exit 0 + `svg_fill_unresolved` warning (Chrome FAIL; the gate cannot evaluate `:has()`, so a warning, as for text fills). |
| **B8** (medium) network `url()` in SVG presentation attributes | On SVG elements, `fill`, `stroke`, `mask`, `clip-path`, `marker`, `marker-start/mid/end`, `filter`, `cursor` are entity-decoded and scanned like CSS (`_css_external_urls`, escapes decoded) → `external_css_resource`. | `test_cr1_b8_network_urls_in_svg_presentation_attributes` | `b4_presentation_attr_fetch`: exit 1; Chrome fetched 5 (unchanged evidence). |
| **B9** (medium) surviving mutants m01/m04/m06 | Tests added (and class `TestMutantSurvivorsRun1` for this run's own mutant survivors, §6; `test_cr1_b9_mut_startendtag_flag_resets` passes before too). The reviewer's mutants were re-expressed on the new code (`b9_hand_mutants.py`, results `b9_hand_mutants.txt`): **m01 killed** by `test_cr1_b9_m01_html_scope_markers_stop_p_end_tag`, **m04 killed** by the B1 tests, **m06 killed** by `test_cr1_b2_annotation_xml_encoding_is_not_trimmed`. | `test_cr1_b9_m01_…` and `test_cr1_b9_m04_…` pass before and after (they kill mutants of code that was already right, so they cannot fail before); m06 test fails before. | `b5_mutant_m04_input`: exit 1, Chrome ran it. `b9_mutant_m01_input`: gate tree keeps the empty `<p>` in the `<td>`, as Chrome (Chrome's outer `<p>` is closed by `<table>`, an implied end tag, not modelled; documented). |
| **B11** (low) CSS-wide keywords | `inherit`, `unset` (inherited properties), `revert` → inherited value; `initial` → initial value (fill and color black, font-size 16px, font-weight normal, text-anchor start, dominant-baseline auto) for fill, color, font-size, font-weight, font-family, text-anchor, dominant-baseline. | `test_cr1_b11_inherit_unset_initial_from_a_rule` | `b_cascade_chrome` 3 keyword cases: gate FAIL = Chrome FAIL. |
| **B12** (low) docs overstate | `references/html-svg-multiformat-gates.md` (and mirror): the end-tag paragraph now lists what is modelled and names the unmodelled parts as a known bypass class; theme paragraph explains media evaluation, dropped rules, and the two dark merges; cascade paragraph covers CSS-wide keywords, skipped `@container`/`@scope`, and background rects. Module docstring updated. | (docs) CI docs gate passes (`ci_docs_gate_iter2.txt`). | — |
| **A4** (low) hidden disclosure | Documented, not changed (out of the HTML gate's verdict logic; triage: lows only if a few lines). `a3_hidden_disclosure` unchanged: `display:none` by class and `font-size:0` still not seen. | — | — |
| **A5** (low) accounting total error → warning | Documented, not changed: the run-2 F9 rule made the ambiguous total a warning on purpose (`table_column_unchecked`); triage marks it "record decision". | — | `a5_accounting_total_weakened`: current warning; its `pre_run2` comparison copy is not in the bundle (script error, expected). |
| **B10** (low) keyless rule sets slower | Documented, no change (§7 timings). | — | `b_perf_keyless` not re-run (perf scope belongs to the perf stage). |

## 2. Pinned behaviour: two conflicts, both resolved without editing a test

1. `tests/test_review_fixes.py::test_rv_vrh_f1_same_result_on_html_parser_without_rcdata` pins that `<textarea/><p id=x>`
   keeps `x` in `all_ids` (the gate must give the same result on Python builds whose `html.parser` lacks RCDATA).
   Making `<title/>`/`<textarea/>` enter RCDATA broke it. Resolution: both elements still close at once (pinned
   behaviour kept), and the browser reading is audited as a second reading (B7 row). Effect: findings are a superset
   of both readings; ids after `<title/>` still count as present.
2. `tests/test_audit_fixes.py::test_ac_vrh_b1_dark_override_of_same_selector_wins` pins that, for the **page-level**
   dark pair check (`_audit_theme`), a dark `.callout{background:#000}` placed *before* the unconditional
   `.callout{… background:var(--card)}` still wins. The B5 source-order fold broke it. Resolution: the page-level dark
   pass keeps the pinned per-selector merge (`_merge_theme_rules(shared_rules, dark_rules)`; light-scheme-only and
   print rules now excluded), and source order applies to the SVG text cascade only.
   **Chrome disagrees with the pinned expectation** (`pinned_ac_vrh_b1/chrome_result.txt`: dark `.callout` is
   `rgb(238,238,238)` on `rgb(255,255,255)`, 1.16:1, a fail). So the page-level check still has the B5 defect for
   this ordering. Fixing it needs the test changed, which is the caller's/user's decision (open item 1).

## 3. Browser parity

- `vrh/parity_chrome.py` (the 28 L9/L10 cases) on the fixed gate: **28 cases, 0 mismatches** (`parity28_iter2/`, log
  `detached/parity_iter2b.log`).
- New `parity_chrome_r2.py`: **67 cases, 0 mismatches** in the final run (`parity_r2_iter6/parity_r2_results.json`,
  `parity_r2_iter6.txt`; the gate was unchanged since iteration 2, which had 51 cases, 0 mismatches). 50 parser cases
  compare Chrome's element tree (name + namespace) and whether the handler ran; 17 cascade cases compare Chrome's
  computed fill/font-size and background per theme (light; dark via `--force-dark-mode`, checked by `matchMedia`) with
  the gate's per-theme `svg_wcag_aaa`. Six parser cases compare the handler only, because their trees differ for
  implied end tags (`<td>`→`</tr>` cell closing, `<style/>`/`<title/>`/`<noscript/>` in body text, `<p><table>`);
  the handler verdict matches in all six.
- Iteration 1 of the new harness (`parity_r2_iter1/`, `parity_r2_iter1.txt`) had 2 tree mismatches, both from my
  case choice, not the gate: `<i>`/`<b>` used as "ordinary" inline elements are formatting elements (Chrome
  reconstructs them), and `<p><table>` closes the `<p>` in Chrome (implied end tag). Cases changed to `<abbr>`/`<sup>`,
  m01 marked handler-only plus a new `<p><marquee></p>` case; iteration 2 matches.
- Iterations 3-6 added 16 cases for the mutant tests (§6) and the `<template>` rule. Iteration 3 showed one tree
  mismatch from the harness: the tree reader walked `children`, and a `<template>`'s children live in `.content`.
  The reader now walks `(e.content||e).children`; iteration 4 matched.
- Confirmed in Chrome: from foreign content, `</template>` closes the template and `</div>` reaching an HTML
  `<template>` is ignored (`b1_template_endtag_from_svg_desc`, `b1_div_endtag_ignored_at_template`); the adoption agency
  trees (`aaa_*`, `mut_aaa_*`: one and four formatting elements between, 10 nested blocks = 8 outer-loop passes, a
  clone that stays open and holds an `<svg>`), `</form>`, `</template>`, `</b>` at the current node and one up,
  `</td>` ignored in a `<caption>`, list item scope at `<ul>`, and `<![CDATA[` in SVG text vs inside an HTML `<span>`
  in an SVG `<desc>` all match Chrome's trees and handler runs.

## 4. Verdict regression

- Tracked HTML (`regress_corpus.py gate_before_fix.py scripts/verify_html_gates.py HEAD`): **6 files, 0 differ**
  (`corpus_tracked_iter2.txt`).
- Disk (`--disk C:/Users/ckstn/gemini-skills`): **446 files, 70 differ** (`corpus_disk_iter2.txt`). All 70 are this
  run's own attack pages under `vrh_fix/parity_r2_iter1/` and `vrh_fix/parity_r2_iter2/` (the gate and Chrome copies
  of the payloads above), each now giving the finding Chrome confirms (`inline_handler`, `svg_wcag_aaa`, or the B6
  `svg_fill_unresolved` warning). No other file changed verdict. (The gate did not change after this run; the later
  parity folders `parity_r2_iter3..6/` hold more payload pages of the same kind.)

## 5. Gates

| Gate | Result | Log |
| :--- | :--- | :--- |
| Static gate `run_static_gates.py --strict-security` (snapshot copy of the sandbox-build-verify-loop scripts, `sbvl_scripts_snapshot/`) on the gate, the new test file and 6 helper scripts of this folder | PASS, 8 files, 0 errors | `static_gate_iter3.txt` (`static_gate_iter2.txt`: 4 files) |
| Full suite Python 3.15.0 (`unittest discover -s tests`, as CI) | iter 2: 173 OK. Final (186 tests): 185 OK, 1 error in `test_run_detached` (`wait` printed nothing) | `detached/full_suite_iter2b.log`, `detached/full_suite_iter3.log` |
| Full suite Python 3.10.21 | iter 2: 173 OK. Final: 185 OK, 1 failure in `test_loop_state` (`STALE_EVIDENCE`, an mtime race) | same |
| Re-run of the two failing modules (`test_run_detached`, `test_loop_state`), both Pythons | 14 tests OK on each | `rerun_unrelated_iter3.txt` |
| CI docs gate (`verify_report_gates.py --strict-slop --no-pii …`) | PASS | `ci_docs_gate_iter2.txt` |
| CI copy check (`git diff --no-index` SKILL.md, LICENSE, scripts, references vs `.claude/skills/...`) | identical; LF only | — |
| loop_guard (`loop_guard_vrh.json`, run 3) | iter 1 CONTINUE (pinned-test conflict), iter 2 VERIFIED_PASS (warning: 4 files > 2-file scope cap), iter 3 VERIFIED_PASS (mutant tests) | `loop_guard_iter1.log` .. `loop_guard_iter3.log` |

## 6. Mutants

Wrapper `03-perf/perf_mutant_changed.py` with a snapshot of `mutant_smoke.py` (`sbvl_scripts_snapshot/`),
`--extended-operators`, every site in the 26 changed functions (`mutant_functions_run1.txt`; not `_audit_svg`,
`audit_html_file`, `handle_starttag`, whose changes are small parts of long functions). Test command:
`tests.test_cleanroom_limits_r1 tests.test_limits_2026_12 tests.test_review_fixes` plus the `TestHtmlSvg`,
`TestHtmlSecurity`, `TestHtmlThemes` classes of `tests.test_audit_fixes`.

| Run | Mutants | Killed | Timed out | Log |
| :--- | ---: | ---: | ---: | :--- |
| 1 (all sites) | 290 | 161 | 4 | `detached/mutants_run1.log`, survivors `mutants_run1_survivors.txt` |
| 2 (the 125 survivors, after 13 tests in `TestMutantSurvivorsRun1`) | 125 | 50 | 1 | `detached/mutants_run2.log` |
| 3 (10 survivors, after tightening: `assertIs` for three-valued results, a dark-only rule, html.parser patched without RCDATA, a clone left open) | 10 | 10 | 0 | `detached/mutants_run3.log` |

**Total: 221 of 290 killed, 5 hang (639, 643, 951, 1070, 1073: timeouts, a detected change), 64 survivors, all argued
equivalent below.** The reviewer's m01/m04/m06, re-expressed on the new code, are all killed (`b9_hand_mutants.txt`).

| Survivors | Why equivalent |
| :--- | :--- |
| 542, 543, 544 | `_VALID_VALUE_CACHE` size bound: only changes when the cache is cleared. |
| 538, 655, 666, 937, 941 | Same value: `float(m.group(0))` = `float(m.group(1))` when there is no unit; `m.group(0)` = `m.group(1)` for `(and\|or)\b`; `queries[-1]` = `queries[0]` and `_alt_budget[-1]` = `_alt_budget[0]` on one-element lists. |
| 641, 642 | `_matching_paren` returns -1 or an index > i ≥ 0, so `j < 0`, `j <= 0`, `j < 1` agree. |
| 696 | `r[3] is not False` in the `shared_rules` filter is redundant: `_theme_rules(..., dark=True)` drops dark-False rules itself (692/693, which drop the `r[2]` test, are killed). |
| 920, 922, 997, 999 | Stack-length guards: after a non-void start tag the stack holds the root and the element (≥ 2); the `</p>`/`</br>` breakout loop always stops at the root or `<html>`, both HTML nodes. |
| 1007, 1019, 1020, 1029, 1030, 1041, 1053, 1054, 1064, 1065 | Lower bound of `range(len(stack) - 1, 0, -1)` moved to include the root (`document`: never a tag name, scope marker or special element) or to exclude `<html>` (a scope marker and special element; stopping there or after it gives the same result: token ignored, or an empty `<p>` inserted). |
| 1072 | Furthest-block search starting at the formatting element itself: a formatting element is never special. |
| 989-993 | Sources-container bookkeeping in `_remove_open` is unreachable: it only removes a `<form>` or non-special elements, and every sources container (`section`, `div`, `ol`, `ul`, `footer`) is special. Kept as a guard. |
| 930 | The RCDATA end-tag search starting `len(text)` before `<title/>` can only find an end tag right before it; the second reading from there re-parses the markup the main parse already reads (findings deduplicated by gate, line, message). |
| 952-962, 964 (12) | Bogus-comment internals for `<![CDATA[` in HTML: `find(">")` from i+1..i+3 (those characters are `![C`); `pos < 0` vs `<= 0`/`< 1` (pos ≥ i+2); the comment text (no `handle_comment` override, never read); resuming at `>` or one character before it (adds a text character, never markup). 956/958 (`pos < -1`, `return 0`) differ only when no `>` follows anywhere in the input; checked by hand that the gate then reports nothing, as Chrome (bogus comment to end of file). |
| 1538-1547, 1551-1558, 1570, 1571 (20) | Cascade rank keys: tiers 0 (attribute), 1 (rule), 2 (style), 3 (important rule), 4 (important style) differ in the first element, so the specificity and order parts of attribute/style keys never decide; tier 0→-1 and 4→5 keep the order; `>=` vs `>` only differ between two selectors of one rule (same order index, same value). The one non-equivalent constant (1539, attribute tier 0→1 hiding a may-match first rule) is killed by `test_cr1_b9_mut_first_rule_may_match_over_attribute`. |

## 7. Indicative timing (3 runs, not the final A/B)

`vrh/bench_l9.py` (2,000 SVG texts, 300 rules), 3 runs each, one fresh process per timing, medians in seconds.
**Indicative only:** the machine was shared with other agents (CPU load ~57% with one job running; the full suite
just before took 4x its usual time). JSON `timing_*.json`, log `detached/timing_iter3.log`, runner `run_timing.py`.

| Before | Page | Median before | Median after (fixed gate) | After / before |
| :--- | :--- | ---: | ---: | ---: |
| `03-perf/gate_head_snapshot.py` (HEAD) | attributes | 1.627 | 1.426 | 0.88 |
| HEAD | `--no-attrs` | 34.60 | 0.603 | 0.017 |
| `gate_before_fix.py` (perf-stage gate) | attributes | 0.794 | 0.631 | 0.79 |
| `gate_before_fix.py` | `--no-attrs` | 0.437 | 0.491 | 1.12 |

No sign of a large regression. The last row (+12% median; ranges 0.42-0.49 s vs 0.43-0.54 s) may be noise or the
added declaration validation and selector-list checks (both cached); the final 5-run A/B will tell.

## 8. Documented limits (not fixed this round)

- HTML insertion modes other than "in body": in table (foster parenting), in select, after body; end tags implied by
  start tags (`<p><table>`, `<li><li>`, `<td><td>`, `<p><div>`); the list of active formatting elements (the gate
  runs only the stack part of the adoption agency algorithm and never reconstructs formatting elements); `<template>`
  content namespaces. Listed in the reference as a known bypass class.
- `<title/>`/`<textarea/>` close at once in the tree (pinned); the browser reading is audited separately, at most 8
  readings per file (then `unaudited_rcdata_reading`).
- CSS: `@layer` order, `@container`, `@scope` (skipped), quirks-mode unitless lengths, `revert-layer`, value
  validation only for the properties the contrast checks read. Custom-property tokens from a "may match" media block
  still apply (as before); print-only tokens are now excluded.
- Page-level dark pair check keeps the pinned per-selector merge (§2.2).
- A4, A5, B10 as in §1.

## 9. Open items

1. Decide on `test_ac_vrh_b1_dark_override_of_same_selector_wins`: Chrome contradicts it (§2.2). If the test is
   updated to Chrome's result, the page-level dark pass can use `_merge` in source order like the SVG pass.
2. The final 5-run A/B timing belongs to the caller.
3. The final full suite had two unrelated failures under heavy machine load (`test_run_detached`, `test_loop_state`,
   both timing/mtime sensitive); both modules passed when re-run on both Pythons (`rerun_unrelated_iter3.txt`). Worth
   one more full run on an idle machine with the A/B.
4. Mutant smoke did not cover `_audit_svg`, `audit_html_file` and `handle_starttag` (long functions, small changes);
   their changed lines are covered by the B3/B5/B6/B8/B11 tests and Chrome parity.

## 10. Iterations 4-5: page-level dark check in source order (user decision on open item 1)

User decision, relayed by the coordinator: "Chrome에 맞게 수정 (Recommended)", i.e. change the pinned test to Chrome's
result. Done in loop_guard run 3, iterations 4 and 5. Gate before this change: `gate_before_iter4.py`; after:
`scripts/verify_html_gates.py` = mirror (sha256 `eb0f320b16f8d2b4…`).

**Change.** New `_fold_same_selector`: one block per selector, merged in source order (a later declaration wins, a
normal one never replaces an `!important` one). The page-level dark pass (`_audit_theme("dark", …)`,
`_infer_text_color` in dark) now reads `_fold_same_selector(css_themes["dark_all"])`: every rule of the dark theme in
source order, light-scheme and print rules excluded, like the SVG text cascade (B5). The per-selector override merge
(`_merge_theme_rules`) is no longer used by the audit (kept for its API callers and pinned tests). Reference
paragraph on light and dark themes updated (both copies).

**Pinned test changed (the only edit to an existing test).**
`tests/test_audit_fixes.py::test_ac_vrh_b1_dark_override_of_same_selector_wins` now expects exit 2 with exactly
`css_rule_dark_wcag22` and the message part `(#EEEEEE on #FFFFFF)`, with a comment citing
`vrh_fix/pinned_ac_vrh_b1/chrome_result.txt` and the user decision. No other existing test was touched.

**New tests** (`TestPageLevelDarkOrder` in `tests/test_cleanroom_limits_r1.py`, now 46 tests):
- `test_cr1_b5_page_dark_rule_before_unconditional_rule_loses`: fails on `gate_before_iter4.py` and on
  `gate_before_fix.py` (`tests_before_iter4.log`), passes after. Includes the later-dark-rule control and the
  earlier `!important` dark rule that still wins.
- `test_cr1_b5_page_light_scheme_rule_not_applied_in_dark`: guard; passes before too (the light-scheme exclusion for
  page-level rules came with iteration 2's `shared_rules`).

**Chrome.** New `parity_chrome_page_r2.py` (computed `color`/`background-color` of the paragraph per theme vs the
gate's `css_rule_<theme>_wcag22`): **5 cases, 0 mismatches** (`parity_page_iter7.txt`, `parity_page_iter7/`): dark
rule first loses, dark rule last wins, earlier `!important` dark rule wins, light-scheme rule not in dark, and the
pinned test's page. Re-runs on the final gate: `vrh/parity_chrome.py` **28 cases, 0 mismatches** (`parity28_iter7/`),
`parity_chrome_r2.py` **67 cases, 0 mismatches** (`parity_r2_iter7/`).

**Checks on the final gate** (sequential runner `run_iter5_checks.py`, log `detached/checks_iter5.log`):

| Check | Result |
| :--- | :--- |
| Full suite Python 3.15.0 | 188 tests OK (117 s) |
| Full suite Python 3.10.21 | 188 tests OK (278 s) |
| Tracked corpus | 6 files, 0 differ (`corpus_tracked_iter5.txt`) |
| Disk corpus | 1,305 files, 431 differ (`corpus_disk_iter5.txt`); every difference is a payload page of this run under `vrh_fix/` (parity and repro pages); no file outside `vrh_fix/` differs |
| Static gate (gate, both test files touched, 2 new scripts) | PASS, 5 files (`static_gate_iter5.txt`) |
| CI docs gate | PASS (`ci_docs_gate_iter5b.txt`, after the reference edit) |
| CI copy check | identical; LF only |
| Mutant smoke `_fold_same_selector` (`--extended-operators`) | 5 mutants, 4 killed; survivor 1812 (`not` dropped in `if not prop.startswith(IMPORTANT_KEY_PREFIX)`) is equivalent: it only stops copying the may-match marker, which the page-level checks never read, and copies `!important:` markers that the same block's `_is_important` branch sets anyway (`mutants_fold_iter5.json`) |

**loop_guard.** The installed `~/.claude/skills/sandbox-build-verify-loop/scripts/loop_guard.py` has no `--reason`;
the snapshot of the repo version (`sbvl_scripts_snapshot/loop_guard.py`) has it and was used for iterations 4-5
(ledger backed up first: `loop_guard_vrh_before_iter4.json`).
- Iteration 4 (`loop_guard_iter4.log`): `--allow-test-update --reason` (user decision + `chrome_result.txt`) accepted,
  `tampered_tests: []`; decision `REGRESSION_DETECTED` only because this guard version counts previously passing checks
  that the record leaves out as regressions (none failed).
- Iteration 5 (`loop_guard_iter5.log`): all checks re-run and recorded, `chrome_parity_25` (superseded by the 28-case
  run) and `full_report_parity_disk_bench` (the perf stage's benchmark check, for the coordinator's final A/B) retired
  with a reason: **VERIFIED_PASS**, no regressions, no missing checks. This was the last iteration of the cap (5).

Open items 1 and 3 of §9 are closed (open item 3: both Pythons ran the full suite without failures on the quieter
machine). Open items 2 (final A/B) and 4 (mutant coverage of the long functions) remain.
