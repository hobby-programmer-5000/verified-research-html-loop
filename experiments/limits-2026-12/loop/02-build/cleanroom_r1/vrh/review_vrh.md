# Clean-room review: verified-research-html-loop (run-2 delta and limits L9/L10 + perf)

Reviewer: fresh context, did not build run 2 or this run. Input: this bundle only. `current/` was not modified.

## How to run the repros

- Every repro is in `repros/` and runs with `python -X utf8 -B repros/<script>` from the bundle root (or from `repros/`). It writes HTML only to temp dirs.
- `repros/_gate.py` loads `current/scripts/verify_html_gates.py`; set `VRH_GATE=<path>` to run the same repro against another copy. `NOCHROME=1` skips the browser half.
- `repros/_chrome.py` runs headless Chrome 158 (`--headless=new`, profile in `chrome_profile/` inside the bundle, local `file://` pages only; two scripts also use a `127.0.0.1` server to see fetches).
- Older trees, rebuilt for comparison: `work/pre_limits/` = `current/` with `limits_delta.diff` reversed (applies cleanly), `work/pre_run2/` = that tree with `run2_delta.diff` reversed (`-p2`, applies cleanly).
- Hand mutants: `mut/run_mutants.py` (copies `current/` into `mut/work`, one exact text replacement per mutant, runs the 4 relevant test modules). Results in `mut/mutant_log.txt`.

Severity counts: **high 3, medium 7, low 5** (A and B together; A1/A2 are the run-2 origin of B2/B1 and are counted once, under B).

---

## Section A: run-2 delta vs `intent/run2_triage_vrh.md`

Spot checks of F1, F6, F7 (fresh inputs, `repros/a0_run2_spotchecks.py`): all behave as the triage intends (svg/math `<title>` handler found, `script-src-attr`/`script-src-elem` checked, `image-set("https://...")` found). F3 code read: a Crossref 404 plus doi.org status 0/5xx is `doi_unverified` and not cached; only a doi.org 404 is final, as intended. F5: six other CommonMark destination forms (angle brackets, reference definitions, raw `<a>`, titles) are all caught (`repros/a4_md_link_forms.py`, no finding).

### A1 (high): run 2 introduced the annotation-xml integration-point bypass; see B2
`current/scripts/verify_html_gates.py:752`. The run-1 gate flagged `<math><annotation-xml encoding=" text/html"><style><img onerror>` (exit 1); the run-2 code trims the attribute and treats it as an HTML integration point, so the handler is hidden. Repro and fix under B2 (`repros/b2_annotation_xml_encoding.py`; `VRH_GATE=work/pre_run2/scripts/verify_html_gates.py` shows the old exit 1).

### A2 (high): run 2 regressed three end-tag cases that run 1 caught; L10 did not restore them; see B1
Run 2 replaced the `_svg_depth` counter with a tree. Since then an HTML end tag pops an `<svg>` that a browser keeps open. `span_over_div`, `div_over_td` and `body_endtag` in `repros/b1_endtag_special_scope.py` give exit 1 on `work/pre_run2` and exit 0 on `current`. Chrome runs all three handlers (`repros/b1_chrome.py`). Details and fix under B1.

### A3 (medium): F7 is only partly fixed: escapes in `@import` are not decoded
- `current/scripts/verify_html_gates.py:474`: the `@import` regex runs on the raw CSS. `_css_unescape` is applied only in `_css_external_urls`, which looks for `url(` and `image-set(`, not for a bare `@import "..."` string.
- Repro: `repros/a2_css_import_escape.py`. Observed: `import_string_escaped_scheme` (`@import "\68ttps://evil.example/x.css"`) and `import_escaped_at_keyword` (`@\69mport "https://..."`) both give exit 0. The controls give exit 1.
- Browser: `repros/a2_chrome_fetch_check.py` (local server). Chrome fetched both escaped forms: `['/atkeyword_escape.css', '/string_escape.css']`.
- Fix: run the `@import` search on `_css_unescape(cleaned)`. Better: match any string token after the `import` at-keyword.

### A4 (low): F10 is only partly fixed: other ways to hide a disclosure still count
- `current/scripts/verify_evidence_ledger.py:107-114` recognises only the `hidden` attribute, `aria-hidden`, and inline `display:none`/`visibility:hidden`.
- Repro: `repros/a3_hidden_disclosure.py`. Observed: `stylesheet_class_display_none` (`<style>.sr{display:none}</style><span class="sr"> the figures differ</span>`) gives `errors=[]`, and so does `font_size_zero`. Expected: `unsurfaced_tier1_conflict`, as for the inline cases.
- Fix: apply the page's `<style>` rules to hide classes and ids, using the gate's selector matcher, and treat `font-size:0`, `opacity:0` and `clip` patterns as hidden. Or document the limit.

### A5 (low): an existing assertion was loosened
- `tests/test_audit_fixes.py` ("accounting" case in the run-2 diff): the wrong total `120` for rows `100` and `(20)` was replaced by `150`. `120` (the accounting reading gives 80) is now only a `table_column_unchecked` warning.
- Repro: `repros/a5_accounting_total_weakened.py`. Observed: `current: exit=0 errors=[] warnings=['table_column_unchecked']`; `pre_run2: exit=2 errors=['table_total_mismatch']`.
- The change follows F9's ambiguity rule and is commented, but it is an assertion turned from error to warning. A timeout in `TestBrowserProbe` was also raised from 20 s to 60 s.
- Fix: none needed if this is accepted. Otherwise keep `(n)` ambiguous only when n is a small footnote-like integer, or when a footnote marker exists elsewhere in the report.

---

## Section B: limits L9/L10 + perf

### Does each AC hold?

| AC | Holds? | Evidence |
| :--- | :--- | :--- |
| AC-L9-1/2/3/4/5 | yes (as written) | Tests pass. Full suite reproduced: 142 tests OK (Python 3.15, `work/suite` copy). Samples A/B/C checked. |
| AC-L9-6 | partly | font-size, text-anchor, color and rect fill rules beat attributes. But a may-match rule on a **background rect** is silently ignored (B6), although design L9 says every may-match rule over the attribute becomes an alternative. |
| AC-L9-7 | not shown as specified | Only a 3-run "indicative" A/B exists (`perf_indicative_final_attrs.json`, ratio 0.79). The required median of 5 runs is "left to the orchestrator". Keyless rule sets are 10x slower than before (B10). |
| AC-L10-1..7 | yes (as written) | Tests pass. Samples E/F/G/H/I/J behave as specified. |
| AC-L10-8 | yes, but not discriminating | 6 tracked briefs, all exit 0 with no errors before and after. None of them contains an end tag in foreign content. |
| AC-L10-9 | yes for the 28 chosen cases | `parity_run2.txt`. Other end-tag shapes diverge from Chrome (B1). |
| AC-G-1 | yes | No existing test file is touched by `limits_delta.diff`; suite green. |
| AC-G-2 | yes | `git diff --no-index` of SKILL.md, LICENSE, scripts and references against the `.claude/skills` copy: identical. |
| AC-G-3 | partly | The reference overstates two behaviours (B12). |

### B1 (high): HTML end tags still pop SVG/MathML that a browser keeps open, or keep open what it closes, so live handlers are hidden
`current/scripts/verify_html_gates.py:1049-1060` (`_close_element`, HTML rule). For any end tag other than `</p>`/`</br>`, the gate pops to the nearest open HTML element of that name. It stops only at the SVG/MathML integration points. WHATWG differs in four ways:

1. "any other end tag" stops and is ignored at an element in the HTML special category (div, p, li, table, ...);
2. `</div>`, `</li>`, `</dd>` and the like need the element "in scope", and table, td, th, object, template etc. are scope markers;
3. `</body>`/`</html>` pop nothing;
4. `</h1>` closes any open h1–h6.

The design (L10 step 2) asked for rule 1. The build left it out (claims: "Using the full HTML special category there would break optional end tags"), and the docstring lists it as "not modelled". So the gate's namespace for the following `<style>` differs from the browser's.

- Repro: `repros/b1_endtag_special_scope.py` (gate), `repros/b1_chrome.py` (gate + Chrome).
- Observed: every row is gate `exit=0 errors=[]`, Chrome `handler ran: True`:

  | Case | Markup |
  | :--- | :--- |
  | `span_over_div` | `<span><div><svg></span><style><img src=x onerror=...></style>` |
  | `div_over_td` | `<div><table><tr><td><svg></div><style><img ...>` |
  | `body_endtag` | `<svg></body><style><img ...>` |
  | `h1_closes_h2` | `<h2><svg></h1><style><a title="</style><img src=x onerror=...>">` |

- The first three were exit 1 on the run-1 gate (A2).
- Fix, either:
  - (a) implement the in-body end-tag rules exactly: special-category stop for "any other end tag"; default scope for the block-element list, `li` with list-item scope; `</body>`/`</html>` only change mode; h1–h6 as one group. Accept the optional-end-tag tree differences, or model `td`/`tr`/`li`/`dd`/`dt`/`option` implied ends.
  - (b) conservative: whenever an end tag's handling passes over a foreign element in a way the gate does not model exactly, audit the rest of the document in both readings, as is already done for `<noscript>`, and report a handler found by either.
- Add the four rows above as tests. None of the current ACs would have caught this; see "Spec issues".

### B2 (high, run-2 regression): annotation-xml integration point is decided differently from WHATWG
`current/scripts/verify_html_gates.py:752` returns `node.attrs.get("encoding", "").strip().lower() in {...}`. WHATWG compares the attribute value ASCII case-insensitively without trimming. With duplicate attributes, the first one wins in a browser; the gate's `amap` (line 854) keeps the last.

- Repro: `repros/b2_annotation_xml_encoding.py`. Observed: `encoding_with_space` and `encoding_duplicate_attr` both give gate `exit=0 errors=[]`, Chrome `handler ran: True`.
- Fix: drop `.strip()`, and build `amap` with first-occurrence semantics (B3).
- Test gap: mutant m06 (remove `.strip()`) survives the suite.

### B3 (medium, pre-existing): duplicate attributes: the gate checks the last copy, browsers use the first
`current/scripts/verify_html_gates.py:854` (`amap = {k.lower(): v ...}`).

- Repro: `repros/b3_duplicate_attrs.py`. Observed:
  - `<a href="javascript:..." href="#x">`: exit 0. Chrome, after `click()`, ran the `javascript:` URL (`True`).
  - `<img src="https://example.invalid/a.png" src="data:image/png;base64,AAAA">`: exit 0. No `external_resource`.
- Fix: keep the first value per name (`amap.setdefault`). Also run the security checks over every `(k, v)` in the raw `attrs` list, so no copy escapes.

### B4 (medium, L9 regression): rules a browser drops now beat the presentation attribute
Before L9 the attribute won, so these rules had no effect. Now any rule the gate *thinks* applies outranks the attribute. Three ways it goes wrong:

- `_extract_css_info` (`:486-488`) applies every non-dark `@media` block (print, `max-width`, ...) unconditionally.
- A selector list with an invalid member (`text, text:hovr`) is split and its valid members applied. A browser drops the whole rule, because selector lists are not forgiving outside `:is()`/`:where()`.
- An invalid value (unitless `font-size:24` in a standards-mode page) is parsed as 24px by `_parse_px_size`.

Repros:
- `repros/b_cascade_chrome.py print_media_on_screen invalid_selector_list`. Observed: gate `light: pass`; Chrome `fill=#EEEEEE on #F5F5F5 -> FAIL`. With `VRH_GATE=work/pre_limits/...` the gate gave `light: FAIL`, which was right.
- `repros/b6_invalid_rule_values_beat_attribute.py`. Observed: gate `exit=0` (12px text taken as 24px "large" text, so it needs 4.5:1 instead of 7:1; 4.54:1 passes). Chrome computed `font-size` is `12px`. The pre-limits gate gives exit 2.

Fix:
- Treat `@media` blocks other than plain `screen`/`all` and `prefers-color-scheme` as may-match (alternatives), not as confident rules.
- Treat a selector list with an unparseable member or an unknown pseudo-class as invalid (drop it, or make it may-match).
- Validate declaration values (unitless lengths, unknown colors) before they may outrank the attribute.

### B5 (medium, pre-existing; L9 extends it to `!important`): dark-theme rules lose source order
`current/scripts/verify_html_gates.py:2154-2180` (`_merge_theme_rules`). It merges a dark rule into an earlier light rule with the same selector text, and appends all other dark rules at the end. So a dark rule written *before* an equal-specificity unconditional rule wins in the gate but loses in the browser. `@media (prefers-color-scheme: light)` rules are also kept in the dark pass.

- Repro: `repros/b_cascade_chrome.py dark_merge_same_selector_order dark_append_order_tie light_scheme_media_in_dark important_dark_order`.
- Observed for each: gate `dark: pass`; Chrome dark (`--force-dark-mode`) `fill=#EEEEEE on #F5F5F5 -> FAIL`. Light results agree.
- Fix: keep one rule list in source order, each rule tagged with its media condition. For a theme, filter by condition, never merge or reorder. Then the normal (tier, specificity, order) ranking gives the browser's answer, including `!important` ties.

### B6 (medium): a may-match rule on a background rect is ignored without a warning
`current/scripts/verify_html_gates.py:1794` and `:1849-1861`. The canvas rect uses `_node_style_prop` (alternatives dropped), and local rects use `cur_fill` without `cur_alts`. Design L9 and the reference say a `:has()` rule that could override the attribute makes the result `svg_fill_unresolved`.

- Repro: `repros/b_cascade_chrome.py rect_has_rule_ignored` (`svg:has(text) rect{fill:#FFFFFF}`, rect `fill="#111111"`, text `#EEEEEE`).
- Observed: gate `pass`, no warning (`warnings=['missing_csp_meta']` only). Chrome `fill=#EEEEEE on #FFFFFF -> FAIL`.
- Fix: keep the rect alternatives and judge the text against every possible background; warn when the verdicts disagree.

### B7 (high, pre-existing tokenizer gap, outside the L10 delta): self-closing raw-text elements and `<![CDATA[` in HTML
- html.parser does not switch to raw text for `<style/>`, `<title/>`, `<noscript/>` or `<xmp/>`, but a browser ignores the `/` on non-void HTML elements.
- html.parser reads `<![CDATA[ ... ]]>` in HTML content as one section. A browser reads it as a bogus comment ending at the first `>`.
- Code: `current/scripts/verify_html_gates.py:976-984` (`handle_startendtag`); no CDATA handling.
- Repro: `repros/b7_selfclosing_rawtext_and_cdata.py`. Observed: all 5 cases give gate `exit=0 errors=[]`, Chrome `handler ran: True` (same on Python 3.10.21 and on `work/pre_run2`).
- Fix:
  - In `handle_startendtag`, for an HTML-namespace element in the CDATA/RCDATA sets, behave like `handle_starttag` followed by `set_cdata_mode`, with no auto-close.
  - Handle `<![` declarations: in HTML content end at the first `>` and parse the rest as markup. In foreign content keep the CDATA section, or conservatively audit its content as markup too.

### B8 (medium, pre-existing, L9-adjacent): network URLs in SVG presentation attributes are not reported
`current/scripts/verify_html_gates.py:888-945` checks URI attributes and `style`, but not presentation attributes that take `url()`.

- Repro: `repros/b4_presentation_attr_fetch.py`. Observed: gate `exit=0 errors=[]` for `fill`, `stroke`, `mask`, `clip-path`, `marker-start`, `filter` and `cursor` set to `url(https://evil.example/...)`. Chrome fetched `clip-path`, `fill`, `marker-start`, `mask` and `stroke` from a local server.
- Fix: run `_css_external_urls` on every attribute value of SVG-namespace elements, or on a list of presentation attributes.

### B9 (medium): test gaps: mutants that survive the L9/L10/perf tests
`mut/run_mutants.py`, 20 hand mutants: 17 killed, 3 survived (`mut/mutant_log.txt`).

| Mutant | Line | Change | Input that kills it |
| :--- | :--- | :--- | :--- |
| **m04** | `:1043-1048` | the foreign "any other end tag" walk does not stop at the first HTML element | `repros/b5_mutant_m04_input.py`: `<div><svg><desc><svg><g></div><style><img onerror>`. Current gate: exit 1 (`inline_handler`). Mutant (`VRH_GATE=work/m04/...`): exit 0. Chrome runs the handler. |
| m06 | `:752` | drop `.strip()` | This is the fix for B2. No test pins the integration-point rule either way. |
| m01 | `:770` | drop the HTML scope markers from the button scope of `</p>` | `repros/b9_mutant_m01_input.py`: `<p><table><tbody><tr><td></p>x`. Current gate puts an empty `p` in the `td` (as Chrome does). Mutant m01 puts none (the `td` is left without children). |

m04 is the serious one: a security bypass that passes the whole suite. The builders' own mutant runs reported 33 + 23 equivalent survivors. I spot-checked the arguments for ids 854/856, 1142/1143, 1155, 1260 and 1261 against the code, and they hold.

Fix: add the three inputs as tests.

### B10 (low): perf: keyless rule sets are 10x slower than before L9; AC-L9-7 is not shown as specified
- Repro: `repros/b_perf_keyless.py`. It uses the run's own bench page with the 300 rules replaced by `[attr]`, `:not() > :nth-child()`, `*:where([..])` and `~` selectors, which the key pre-filter cannot prune. 3 fresh-process runs each.
- Observed: median `pre_limits 0.51 s`, `current 5.24 s` (ratio 10.3).
- The claims say this case is not sped up. But no bound covers it, and AC-L9-7's 5-run median was never run (only `perf_indicative_*`, 3 runs).
- Fix: memoise `_match_pseudo` structural results per node (sibling index and type lists are rebuilt per call). Compute each node's matched entries once for all properties (already partly done). Run the 5-run A/B the AC asks for.
- The perf rewrite itself is correct as far as I can tell:
  - `repros/fuzz_prefilter_memo.py` compares the pre-filtered `_node_style_candidates` with the same function with the filter off, and the memoised matcher with the pre-limits (unmemoised) matcher, on random trees with random rule lists. Nodes are queried in random order, so the caches are shared.
  - Seeds 1–8: ~400k queries, **0 mismatches** (`repros/fuzz_out.txt` plus 2 inline runs).
  - Hand mutants m12–m19 of the pre-filter and memo were all killed.

### B11 (low): CSS-wide keywords from a rule now override the attribute and leave contrast unchecked
`_node_style_candidates` returns `inherit` / `initial` / `unset` literally.

- Repro: `repros/b_cascade_chrome.py rule_inherit_beats_attr rule_initial_beats_attr rule_unset_beats_attr`.
- Observed: gate exit 0 with `svg_fill_unresolved` ("fill 'inherit' could not be resolved; contrast not checked"). Chrome computes `#EEEEEE` on `#F5F5F5` (FAIL) and `#000000` on `#111111` (FAIL).
- Before L9 the attribute won (also wrong, but checked).
- Fix: resolve `inherit`/`unset` to the parent's value (fill and color inherit) and `initial` to black / the initial value.

### B12 (low, AC-G-3): docs overstate the gate
`references/html-svg-multiformat-gates.md:11` says "an `on*` handler hidden by any of these tricks is still found", which B1/B2 contradict. Line 38 says a `:has()` rule that could change the verdict gives `svg_fill_unresolved`, which is not true for background rects (B6). The module docstring says the same.

- Repro: B1, B2 and B6 repros.
- Fix: list the unmodelled end-tag rules as a known bypass class until B1 is fixed, and correct the rect sentence.

### Spec issues (contradictory or not testable as written)

- **AC-L9-7 compares against the defect.** The "before" time comes from the L9 bug: attributes returned early and skipped rule matching. A correct cascade must do more work, so the 20% bound was met only through a pre-filter tuned to the bench page's selector mix (B10). The bound says nothing about rule sets without keys.
- **The L10 ACs do not encode design L10 step 2's special-category rule.** So B1 passes every AC, and the build could drop the rule (with a note) and still be "all functional criteria met".
- **AC-L10-8's corpus is clean HTML only** (6 briefs, exit 0, no foreign end tags). It cannot detect a change in L10 behaviour in either direction.
- **AC-L9-5 makes "unresolved" a warning (exit 0).** Combined with B11, a growing set of cases ends unchecked at exit 0. If that is intended, it should be a documented risk.

### Logs vs claims

- **Reproduced:** 142 tests OK on Python 3.15. Mirror copies identical. Parity log shows 28 cases, 0 mismatches. Corpus log shows 6 files, 0 differ.
- **Accurate as stated:**
  - The build claim "24 of 25 L9/L10 tests fail on HEAD" (log present).
  - The perf claims admit the final A/B was not run.
- **Equivalent-mutant arguments:** spot-checked, plausible.
- **Unsupported claim:** "Every functional criterion of L9 and L10 is met". It holds only for the AC texts; B1/B2/B4/B6 are functional divergences within L9/L10's stated aim of browser parity.

---

## What I could not check

- Chrome only (158, Windows); no Firefox or Safari parity. No Linux/WSL or CI runs (AC-L11). Python 3.10 was used only for spot runs of the probe scripts, not the full suite.
- The run-1 reviewer's probe files (`rv_vrh/p_*.py`) are not in the bundle. Section A uses my own inputs. F4 (table/callout disclosure), F8 (`--browser-bbox` with `<template>`) and F11 were only read, not probed beyond the existing tests.
- `verify_report_gates.py` and `browser_bbox_probe.py` from the run-2 delta were reviewed only around F9/F8. Live HTTP paths (F3) were checked by reading code only.
- Chrome's dark mode was forced with `--force-dark-mode` plus `--blink-settings=preferredColorScheme=0`. I did not check it separately via `matchMedia`; the builder's harness did.
- The perf numbers are single-machine and 3 runs, taken while other jobs may have been running.
