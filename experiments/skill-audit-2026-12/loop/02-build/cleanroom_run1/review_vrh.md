# Clean-room review: `verified-research-html-loop` (vrh)

I reviewed the work tree from a copy (`work_vrh/`, with `.git` and `experiments/` left out) and the HEAD scripts from `git show HEAD:` (`base_vrh/`).
The repro scripts are in `rv_vrh/`. Run them as `python -X utf8 -B rv_vrh/<script> <tree>`, where `<tree>` is `work_vrh` or `base_vrh`. All paths are relative to the bundle.
The full suite (76 tests) passes on Python 3.15 and 3.10.21. Chrome was present, so the browser tests ran.

## Findings

| id | sev | file:line | what is wrong | minimal repro → observed |
| :-- | :-: | :-- | :-- | :-- |
| F1 | high | `scripts/verify_html_gates.py:702` (`set_cdata_mode`) | **AC-vrh-B7 is only partly fixed.** The override only stops `<style>` from being read as raw text inside `<svg>`/`<math>`. Current patch releases of `html.parser` (3.10.21, 3.13.15, 3.14.7, 3.15 all checked) parse `<title>` and `<textarea>` as RCDATA. So `<svg><title><img src=x onerror=…></title></svg>` and `<math><title><img …>` are never seen, while a browser runs the handler: `<svg><title>` is an HTML integration point, and in `<math>` the `<img>` breaks out. I confirmed in Chrome with `--dump-dom`, where both handlers set their body attribute. The bypass also exists at HEAD, but it is the same class of bug the AC asks to close. | `rv_vrh/p_html.py work_vrh` → `B7_svg_title: exit=0 errors=[]`, `B7_math_title: exit=0 errors=[]`. Chrome check: `rv_vrh/chk/t.html` → `<body data-svgtitle="FIRED" data-mathtitle="FIRED">` |
| F2 | high | `scripts/verify_html_gates.py:984` (`resolve_fill`) together with `:885` (`_node_style_prop`) | **New false positive from the B5 fix.** `_node_style_prop` only matches selectors of the form `tag`, `svg tag` or `.class`. Fills set by an ordinary descendant or child selector (`.axis text`, `.chart text`, `g > text`, `#chart text`) stay unresolved. The fix now treats an unresolved fill as black, so correct charts fail with exit 2. The failure appears in the light pass (dark chart background) and in the new dark pass (dark page). HEAD passed both. | `rv_vrh/p_html.py work_vrh` → `FP_axis_text_dark: exit=2 [dark] … fill #000000 on #0B1020 = 1.11:1` and `FP_chart_text_light_darkbg: exit=2 … fill #000000 on #111111`. `rv_vrh/p_html2.py work_vrh` → `svg_style_with_child_combinator: exit=2`. With `base_vrh` all three give exit 0. Suggested fix: treat a fill as black only when no CSS rule with `fill` could apply, otherwise emit `svg_fill_unresolved`. |
| F3 | medium | `scripts/verify_evidence_ledger.py:463`, `tests/test_audit_fixes.py:745` | **AC-vrh-B23 is partly fixed, and the gap breaks B22.** When Crossref returns 404 (as it does for every DataCite or arXiv DOI) and doi.org is unreachable (status 0, timeout or 5xx), the result is `doi_not_found`: an error with exit 1. That result is also **cached as definitive**, so a later run with doi.org reachable replays the error. The test pins `(404, 0)` as "not found". | `rv_vrh/p_ledger.py work_vrh` → `B23_crossref404_handle_timeout: exit=1 live_doi_not_found … doi.org returned HTTP 0`. The cache then holds `"classification": "doi_not_found"`, and `B23_rerun_handle_ok` (doi.org now 200) gives exit=1 from the cache. |
| F4 | medium | `scripts/verify_evidence_ledger.py:110` (`BLOCK_TAGS` includes `td`/`th`/`tr`), doc `references/fact-check-and-provenance.md:59` | **New false positive and a doc mismatch from the B21 fix.** The doc tells authors to use a "Discrepancy … callout or table row" and says the gate accepts "the paragraph (or table)". In HTML, each table cell is its own block, so a table row with the link in one cell and "Discrepancy: … differ" in another fails. A separate Discrepancy callout that has no links (the first half of the same doc bullet) also fails now. HEAD gave exit 0 for both. | `rv_vrh/p_ledger.py work_vrh` → `B21_html_table_disclosure: exit=2 unsurfaced_tier1_conflict` and `B21_separate_callout: exit=2`. With `base_vrh`: exit 0 for both. |
| F5 | low | `scripts/verify_evidence_ledger.py:306` (Markdown path) | AC-vrh-B19 is fixed for HTML but not for Markdown. CommonMark decodes entities in link destinations, so `[x](https&#58;//host/p)` is a live link, but it is never extracted. | `B19_md_entity: exit=0 errors=[]` (`rv_vrh/p_ledger.py work_vrh`) |
| F6 | low | `scripts/verify_html_gates.py:1259` | The B9 CSP parser ignores `script-src-elem` and `script-src-attr`, which override `script-src` for script elements and attributes. Both `default-src 'none'; script-src-elem *` and `…; script-src-attr 'unsafe-inline'` pass `--require-csp`. This is defence in depth only, because the AST already blocks `<script>` and `on*`. | `rv_vrh/p_html.py work_vrh` → `B9 "default-src 'none'; script-src-elem *" 0 []` |
| F7 | low | `scripts/verify_html_gates.py:411` | The B8 leak check still misses CSS `image-set("https://…")` and CSS-escaped `url(\68ttps://…)`. | `B8_image_set: exit=0`, `B8_css_escape: exit=0` (`rv_vrh/p_html.py work_vrh`) |
| F8 | low | `scripts/verify_html_gates.py:1503` (`expected_svgs=len(parser.svgs)`) | The static parse counts an `<svg>` inside `<template>`, but the browser does not. A valid file therefore fails `--browser-bbox` with `browser_svg_count_mismatch` (exit 2). | `python -X utf8 -B work_vrh/scripts/verify_html_gates.py --json --browser-bbox rv_vrh/tpl.html` → `2 FAIL [('browser_svg_count_mismatch', 'Browser measured 1 SVG(s) but the document has 2')]` |
| F9 | low | `scripts/verify_report_gates.py:124` | The accounting-negative parse also turns footnote-style cells such as `(1)` into −1. HEAD skipped the column; the fix now reports a mismatch. | `rv_vrh/p_report.py work_vrh` → `footnote_paren: exit=2 … reported Total=6 vs computed sum=4`. HEAD gives exit 0. |
| F10 | low | `scripts/verify_evidence_ledger.py:110` (parser has no `hidden` handling) | The docs and SKILL.md say the disclosure must be in "visible prose", but a cue in `<span hidden>differ</span>` counts. | `B21_hidden_span: exit=0` |
| F11 | low | `tests/test_audit_fixes.py` | Some changed lines have no test. Hand mutants that survived the relevant tests: M37 (removing the dark-SVG dedupe `if e["message"] not in light_svg_contrast`; the code is right, but the "reported once" case uses a fill that passes in dark), M40 (disabling `_infer_text_color`, so `currentColor` taken from the `body` color is untested), M41 (`prose = b_text`, so a cue inside a bare Markdown URL is untested), M38 (dropping `_in_head`), M27 (first `_same_document` guard; the second guard hides its removal). | `python -X utf8 -B rv_vrh/mut.py work_vrh rv_vrh/mutants` → 38 of 43 killed. Survivors: M27, M37, M38, M40, M41. |

## Checked and fine

- **Bug criteria B1–B28.** Each fix works on the spec case. All 33 tests in `test_audit_fixes.py` fail or error against the HEAD scripts, except the no-false-positive guard `b1_dark_override…`. Every other hand mutant (38 of 43, one or more per AC) was caught.
- **B12.** Usage errors exit 4 in all four scripts, and `--help` exits 0.
- **B13.** cp949 `.md`, `.html` and `.json` exit 4 with JSON output, and a ledger with a BOM is accepted.
- **B22.** Transient URL results are not cached.
- **B14.** Exact whole-number totals are a contract change (a rounded `$M` total now needs `≈`), and SKILL.md and `math-and-anti-slop.md` document it.
- **No regressions found in these areas:**
  - B8: `<a>`/`<area>` are still allowed.
  - B19: `xmlns` URLs are still ignored.
  - B4/B3: multi-line `<tspan x dy>` labels give no warnings.
  - B7: an SVG `<style>` sheet is still applied as CSS.
  - B1: the dedupe of hard-coded pairs works in the code.
- **Tests.** No existing test was changed: the only test file in the diff is the new one. The `.claude/skills/` copy is byte-identical to the root files (`diff -rq`). The suite passes on Python 3.10.21.
- **Docs.** S-1, S-11, S-16, P-1, P-2, P-5, P-8, P-11, P-21, P-24, P-25, P-26, P-27, P-34, C-2 and C-7 are applied as the spec says. C-1 ("60") was left unchanged, as decided. No doc edit adds a number the spec does not support. The new exit-code text matches the code.

## Not checked

- The real network behaviour of `api.crossref.org` and `doi.org/api/handles` (fake fetchers only). I did not confirm the status code doi.org returns for an unknown handle.
- Behaviour on macOS or Linux, and the CI workflow.
- PDF input and DOCX `vMerge`/rowspan.
- The `probes/bugs_vrh/` repros under `experiments/`, which I was told not to read. I wrote my own minimal cases from the spec rows instead.
