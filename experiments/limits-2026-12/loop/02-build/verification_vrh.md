# Verification: verified-research-html-loop, limits L9 and L10 (limits-2026-12 build)

**Terminal status: PARTIAL_VERIFIED.** Every functional criterion of L9 and L10 (AC-L9-1..6, AC-L10-1..9) and AC-G-1..3 is met and tested; headless Chrome agrees with the gate on all 28 parity cases. **AC-L9-7 (performance) is not met**: on the 2,000-text/300-rule page with presentation attributes the gate is 7.0x slower than before (median 11.05 s vs 1.58 s). Per the criterion, the gate goes to the perf stage. The old number is low because the old gate skipped all CSS rules for any property set by an attribute, which is the L9 defect itself; on the same page without attributes the old gate took 46.8 s and the new one 10.0 s (memoized matcher, see below).

Branch `claude/limits-2026-12`, base `9babdcd` (scripts identical to `d4a2f00`). No commit, push or branch switch. Loop ledger: `loop_guard_vrh.json` (3 iterations of 5). Iteration 3 ended with `STUCK_IDENTICAL_ERROR` (exit 10): the only failing check, the AC-L9-7 timing, was the same as in iteration 2, so the loop stops here and the timing goes to the perf stage.

## Changed files

| File | Change |
| :--- | :--- |
| `scripts/verify_html_gates.py` (+ identical `.claude/skills/verified-research-html-loop/scripts/` copy) | L9: `_parse_style_decls` keeps `!important` (marker key `!important:<prop>`), `_merge_theme_rules` keeps important declarations, `_node_style_candidates` ranks important > style attribute > rules > SVG presentation attribute > inherited. L10: `handle_endtag` calls the new `_close_element` (WHATWG foreign-content and in-body end-tag rules) with helpers `_is_scope_marker`, `_ends_foreign_breakout`, `_pop_to`, `_insert_empty_html`. Perf: per-node match memo (`_Node.match_memo`, `_match_from`, `_match_ancestor`), cached `:is()` argument split, cheaper `_match_compound`. Module docstring states what is and is not modelled. |
| `tests/test_limits_2026_12.py` (new) | 28 tests in 3 classes, each tagged with its AC id in its name or docstring. |
| `SKILL.md` (+ copy) | Foreign-content line now names the `</p>`/`</br>` end tags. |
| `references/html-svg-multiformat-gates.md` (+ copy) | End-tag rules and what is not modelled; cascade order for SVG properties, presentation attributes at specificity 0, `@layer` not modelled. |
| `README.md` | One "What's New" bullet: new behaviour and what is still not modelled. |
| `experiments/limits-2026-12/loop/02-build/vrh/*` | Evidence and the helper scripts below (new files only). |

## AC to test map

| AC | Test(s) in `tests/test_limits_2026_12.py` | Other evidence |
| :--- | :--- | :--- |
| AC-L9-1 | `test_ac_l9_1_sample_a_css_rule_beats_dark_attribute` | parity A |
| AC-L9-2 | `test_ac_l9_2_samples_b_and_c_rule_beats_light_attribute` (B, C, `*`) | parity B, C, universal |
| AC-L9-3 | `test_ac_l9_3_inline_beats_rule_beats_attribute_beats_inheritance`, `test_ac_l9_3_candidate_ranking_unit`, `test_ac_l9_3_attribute_counts_only_on_svg_elements` | parity group_rule_beats_group_attr |
| AC-L9-4 | `test_ac_l9_4_important_declarations`, `test_ac_l9_4_important_survives_the_dark_theme_merge`, `test_ac_l9_4_parse_style_decls_keeps_values_plain`, `test_ac_l9_4_value_with_colon_is_kept_whole` | parity important_* (4 cases), dark_media_normal_vs_important (Chrome with `--force-dark-mode`, `prefers-color-scheme: dark` confirmed) |
| AC-L9-5 | `test_ac_l9_5_may_match_rule_over_winning_attribute_is_unresolved`, `test_ac_l9_5_specificity_zero_may_match_rule_still_outranks_attribute_and_inline` | parity where_has_rule_over_attr_first_in_sheet |
| AC-L9-6 | `test_ac_l9_6_font_size_rule_beats_attribute`, `test_ac_l9_6_text_anchor_and_color_rules_beat_attributes`, `test_ac_l9_6_background_rect_fill_rule_beats_attribute` | parity rect_rule_beats_rect_attr |
| AC-L9-7 | `TestSelectorMatcherAfterMemo` (3 tests: the memoized matcher gives the same answers in any query order, structural pseudo-classes and sibling combinators, no recursion limit on deep nesting) | `vrh/bench_l9_run2.json`, `vrh/bench_l9_run2_noattrs.json` (**not met**, see top) |
| AC-L10-1 | `test_ac_l10_1_samples_e_and_g_p_end_tag_breaks_out` (E, G, E in `<g><g>`, E in `<math>`, E inside an open `<p>`) | parity E, G, math_p_endtag_then_style |
| AC-L10-2 | `test_ac_l10_2_sample_f_br_end_tag_makes_title_rcdata` | parity F |
| AC-L10-3 | `test_ac_l10_3_parser_tree_after_breakout`, `test_ac_l10_3_html_p_and_br_end_tags`, `test_ac_l10_3_inserted_elements_carry_line_and_template_flag`, `test_ac_l10_3_bare_fragment_without_html_or_body` | parity AC3_p_then_text, AC3_br_then_text, html_p_in_button, html_p_button_scope_keeps_outer_p, html_div_endtag_across_button |
| AC-L10-4 | `test_ac_l10_4_p_end_tag_inside_svg_desc`, `test_ac_l10_4_p_end_tag_inside_mathml_text_integration_point` | parity I, AC4_mi_p, mi_p_endtag_then_style |
| AC-L10-5 | `test_ac_l10_5_foreign_end_tag_pops_to_foreign_match_and_sample_h` | parity H, AC5_g_closes_rect |
| AC-L10-6 | `test_ac_l10_6_html_end_tag_does_not_pop_past_integration_point`, `test_ac_l10_6_svg_end_tag_inside_foreignobject_html_is_ignored` | parity J, AC6_svg_endtag_ignored_in_fo_div |
| AC-L10-7 | `TestForeignContent` in `tests/test_review_fixes.py`, unchanged, passes (it includes the run with `RCDATA_CONTENT_ELEMENTS` removed) | full suite logs |
| AC-L10-8 | (corpus check, not a unit test) | `vrh/regress_corpus_iter2.txt`: 6 of 6 tracked `brief.html` files identical (exit code, error and warning gates) |
| AC-L10-9 | (browser check, not a unit test) | `vrh/parity_run2.txt`: 28 cases, 0 mismatches |
| AC-G-1 | all 98 pre-existing tests pass unchanged; no existing test file touched | suite logs |
| AC-G-2 | CI copy check (`git diff --no-index --exit-code` for SKILL.md, LICENSE, scripts, references): all identical | |
| AC-G-3 | docstrings of `_close_element`, `_node_style_candidates`, `_parse_style_decls`, `_merge_theme_rules`, module docstring; SKILL.md, README, reference | |

Extra fix found while building L10 (AC-L10-6 test): `</svg>` at an HTML element inside `<foreignObject>` used to close the whole SVG; Chrome ignores it (foreignObject is in the special category), so a later `<style>` after `</div></foreignObject>` is an SVG style whose markup is live. The old gate missed that handler (a third false negative); the new one finds it, and Chrome runs it (parity AC6_svg_endtag_ignored_in_fo_div).

## Tests that failed before the change

`vrh/tests_before_change.log` (first 21 tests, against the unchanged code) and `vrh/tests_before_change_iter2.log` (the 25 L9/L10 tests run in a `git archive HEAD` export): 24 of 25 L9/L10 tests fail on HEAD. The one that passes is `test_ac_l10_5_foreign_end_tag_pops_to_foreign_match_and_sample_h`: AC-L10-5 says the existing behaviour ("still gives `inline_handler`") must be kept, so it is a regression guard by design. The 3 `TestSelectorMatcherAfterMemo` tests also pass on HEAD: they pin answers the perf change must not alter.

## Gate commands and results

| Gate | Command | Result |
| :--- | :--- | :--- |
| Unit suite, Python 3.15.0 | `python -X utf8 -B -m unittest discover -s tests -v` | final (iter 3): 126 tests OK in 101 s (`vrh/suite_py315_iter3.log`); iter 2: 123 OK |
| Unit suite, Python 3.10 | `C:/Users/ckstn/AppData/Roaming/uv/python/cpython-3.10-windows-x86_64-none/python.exe -X utf8 -B -m unittest discover -s tests -v` | final (iter 3): 126 tests OK in 174 s (`vrh/suite_py310_iter3.log`); iter 2: 123 OK. Iter 1 had 1 failure + 1 error under heavy machine load in files this run did not touch: `test_loop_state.test_order_violation_and_full_pass` (STALE_EVIDENCE mtime race; it also failed 1 of 3 times on a clean `git archive HEAD` export with 3.10) and a 30 s subprocess timeout in `test_research_gates.test_evidence_ledger_grounding_and_recency_warning` (passed on rerun, `vrh/suite_py310_iter1_rerun2.log`). |
| CI copy check | `for p in SKILL.md LICENSE scripts references; do git diff --no-index --exit-code "$p" ".claude/skills/verified-research-html-loop/$p"; done` | all identical |
| CI docs gate | `python -X utf8 -B scripts/verify_report_gates.py --strict-slop --no-pii SKILL.md README.md CONTRIBUTORS.md references/fact-check-and-provenance.md references/math-and-anti-slop.md references/html-svg-multiformat-gates.md references/literature_frontiers_2026.md` | 7 PASS, 0 warnings (`vrh/ci_docs_gate_iter2.log`) |
| Static gate | `python -X utf8 -B C:/Users/ckstn/gemini-skills/sandbox-build-verify-loop/scripts/run_static_gates.py --strict-security <7 changed .py files>` | PASS, 0 errors (`vrh/static_gate_iter2.log`) |
| Regression corpus (AC-L10-8) | `python -X utf8 -B vrh/regress_corpus.py <HEAD verify_html_gates.py> scripts/verify_html_gates.py HEAD` | 6 tracked HTML files, 0 differ |
| Wider corpus (extra) | same with `--disk C:/Users/ckstn/gemini-skills` | iter 1: 112 HTML files on disk (36 fetched spec pages incl. the WHATWG parsing page, 52 run-1 probe pages, samples), only the 6 L9/L10 research samples differ, each in the browser-matching direction (`vrh/regress_corpus_disk_iter1.txt`). Iter 2 also scanned this run's own parity pages; the additional differences are all parity samples where Chrome sides with the new gate (`vrh/regress_corpus_disk_iter2.txt`). |
| Browser parity (AC-L10-9, L9) | `python -X utf8 -B vrh/parity_chrome.py scripts/verify_html_gates.py vrh/parity_run2` | Chrome 158 (`C:\Program Files\Google\Chrome\Application\chrome.exe`): 28 cases, 0 mismatches (element tree with namespaces under `<body>`, handler run vs `inline_handler`, computed fill vs `svg_wcag_aaa`). The same harness on the old gate: 23 of 28 mismatch (`vrh/parity_before_gate_run1.txt`). |
| Performance (AC-L9-7) | `python -X utf8 -B vrh/bench_l9.py <HEAD gate> scripts/verify_html_gates.py 5 [--no-attrs]` (fresh process per run, alternating) | with attributes: before median 1.58 s, after 11.05 s (ratio 7.0, **fails** the 20% bound); without attributes: before 46.8 s, after 10.0 s (ratio 0.21). First measurement before the matcher memo: after 51.8 s (ratio 34.6, `vrh/bench_l9_run1.json`). The run-2 page was not kept; `bench_l9.py` rebuilds one (20 SVGs x 100 labels, 300 rules: class, descendant, `:nth-child`, `:is()`, `:where()`, `:has()`). Other agents' jobs ran on the machine at the same time; before/after runs alternate so both see the same load. |
| Mutant smoke | see next section | |

## Mutant smoke

`mutant_smoke.py` cannot restrict mutation sites, so `vrh/mutant_changed.py` wraps it and keeps every site inside the changed functions (no sampling): `_is_important, _parse_style_decls, _merge_theme_rules, _node_style_candidates, _is_scope_marker, _ends_foreign_breakout, _pop_to, _insert_empty_html, _close_element, _match_from, _match_ancestor, _match_from_uncached, _match_compound, _match_pseudo`. Operators: `--extended-operators`. Test command: `python -X utf8 -B -m unittest -f tests.test_limits_2026_12 tests.test_review_fixes.TestForeignContent tests.test_review_fixes.TestSvgFillCascade tests.test_audit_fixes.TestHtmlSvg tests.test_audit_fixes.TestHtmlSecurity tests.test_audit_fixes.TestHtmlThemes`.

- Run 1 (iteration-1 code, 9 functions): 83 mutants, 45 killed (`vrh/mutant_changed_run1.json`). Tests were added for the killable survivors.
- Run 2 (final code, 14 functions): 168 mutants, 114 killed (`vrh/mutant_changed_run2.json`).
- Run 3: the 54 survivors of run 2, re-run after adding `TestSelectorMatcherAfterMemo` and the run-1 follow-up tests: 54 tested, 21 killed (`vrh/mutant_changed_run3_survivors.json`). The source was not changed between runs 2 and 3, so the ids are the same. Totals over the 168 mutants: 135 killed, 33 survivors, all judged equivalent below.

Survivors judged equivalent (no input can tell them apart):

| Ids (run 2/3) | Line | Mutant | Why it is equivalent |
| :--- | :--- | :--- | :--- |
| 854, 856 | `while len(stack) > 1 and not _ends_foreign_breakout(stack[-1])` | `>=1`, `>0` | With only the root left, `stack[-1]` is the root, an HTML-namespace node, so the loop stops on the second condition anyway. (`>2` was killed by the bare-fragment test.) |
| 864 | foreign walk `range(len(stack) - 1, 0, -1)` | stop at `-1` | Index 0 is the root, an HTML node: the walk breaks there before comparing names. (stop at `1` was killed.) |
| 1084, 1085, 1087, 1088, 1165, 1166 | `next((k for ... if sib is node), 0)` (pre-existing lines) | default `0` to `1`/`-1` | The default is never used: every node is in its parent's `children` (or is the root, whose sibling list is `[node]`). |
| 1142, 1143 | `_match_ancestor` key `(id(parts), -1 - i)` | `-2 - i`, `0 - i` | `-2 - i` is still negative and distinct per `i`. `0 - i` equals the `_match_from` key only for `i = 0`, and compound 0 of one selector is reached either through a descendant combinator (this function) or through `>`/`+`/`~` (`_match_from`), never both, because only one combinator follows it. (`-1 + i`, which collides for `i >= 1`, was killed by `test_ac_l9_7_descendant_chains_in_any_order`.) |
| 1155 | `rest: bool \| None = False` (pre-existing line) | `True` | Every combinator branch (`>`, ` `, `+`, `~`) assigns `rest`; the parser produces no other combinator. |
| 1160 | `... if node.parent is not None else False` (pre-existing line) | `else True` | Only the root has no parent, and `_match_compound` returns False for the root first, so this branch is not reached. |
| 1233-1241 | attribute key `(0, (0, 0, 0), 0)` | tier `0` to `-1`; specificity and order `0` to `+-1` | The attribute only competes with keys of tier 1 or more (rules, style attribute), so the tier decides and the other two fields never matter; tier `-1` is still the lowest. (Tier `0` to `1`, which ties with specificity-0 rules, was killed by `test_ac_l9_5_specificity_zero_may_match_rule_still_outranks_attribute_and_inline`.) |
| 1242, 1246-1253 | style-attribute key `(4 or 2, (0, 0, 0), 0)` | important tier `4` to `5`; specificity and order `0` to `+-1` | Tier 4 (5) is still the highest; the style attribute competes only with other tiers, so its specificity and order fields never decide. (Normal tier `2` to `3` and rule tiers were killed.) |
| 1260 | `key >= best_key` for confident rules | `>` | Two different rules never have equal keys (their `order` differs); equal keys come from two selectors of one rule, which give the same value. |
| 1261 | `key > best_key` for alternatives | `>=` | An equal key is a may-match selector of the same rule as the winner, so the extra alternative is the winning value itself and every verdict is unchanged (same gate; for an unparseable fill only the warning text differs). |

## Existing tests changed

None. No file under `tests/` other than the new `tests/test_limits_2026_12.py` was touched. The loop ledger records iteration 2 with `--allow-test-update` because the new test file itself (locked at `init`) gained tests in iterations 2 and 3 (the installed `loop_guard.py` has no `--reason` flag; the reason is this line).

## Assumptions and open items

- **AC-L9-7 not met: hand to the perf stage.** The cost is inherent to the fix: every element now matches the rules for each property it shows. Profile (`cProfile`, after the memo): the time is in `_node_style_candidates` -> `_selector_match` -> `_match_from_uncached`/`_match_compound`, about 600k (element, rule) pairs on the bench page. Ideas not tried: index rules by property and by the rightmost compound's tag/class/id; compute an element's matched rules once for all properties.
- **Plain-HTML end tags (design scope note).** `</p>` (button scope) and `</br>` follow the WHATWG rule everywhere, also outside SVG/MathML. Any other end tag still closes the nearest open element of its name, except that it never closes anything above an SVG `foreignObject`/`desc`/`title` or a MathML `mi`/`mo`/`mn`/`ms`/`mtext`/`annotation-xml`. Using the full HTML "special" category there would break optional end tags such as `<td>a<td>b</tr>`, which this parser does not close implicitly. The tracked corpus is unchanged.
- **Still not modelled** (documented in the reference, README and docstrings): HTML insertion modes (tables, `<select>`, after `</body>`), end tags implied by start tags, the adoption agency algorithm, `<template>` content namespaces, `@layer` order and the user/user-agent origins.
- L11 (WSL and CI runs) and L12 (clean-room review) are not part of this build agent's task.
- Chrome is the only browser checked (158.0.8127.109, Windows), as in the research.
