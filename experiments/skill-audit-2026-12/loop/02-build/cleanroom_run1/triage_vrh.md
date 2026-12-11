# Triage of review_vrh.md (orchestrator re-runs)

Re-run 2026-12-11 with the reviewer's probes (`rv_vrh/p_*.py <root>`) against the current working tree and against
HEAD (`base_vrh/`), plus my own files in `orchestrator_repro/`.

| Finding | Re-run | Current | HEAD | Verdict |
| :--- | :--- | :--- | :--- | :--- |
| F1 high, B7 partial | `B7_svg_title`, `B7_math_title`, `orchestrator_repro/f1.html` | exit 0 | exit 0 | CONFIRMED (not fixed) |
| F2 high, B5 false positive | `FP_axis_text_dark`, `FP_chart_text_light_darkbg`, `svg_style_with_child_combinator`, `f2.html` | exit 2 | exit 0 | CONFIRMED (regression) |
| F3 medium, B23/B22 | `B23_crossref404_handle_timeout`, `B23_rerun_handle_ok` | exit 1, cached `doi_not_found` | same | CONFIRMED |
| F4 medium, B21 false positive | `B21_html_table_disclosure`, `B21_separate_callout` | exit 2 | exit 0 | CONFIRMED (regression; the callout is the documented form) |
| F5 low, B19 Markdown entity | `B19_md_entity` | exit 0 | exit 0 | CONFIRMED |
| F6 low, CSP elem/attr | `B9 script-src-elem`, `script-src-attr` | exit 0 | exit 0 | CONFIRMED |
| F7 low, image-set / CSS escape | `B8_image_set`, `B8_css_escape` | exit 0 | exit 0 | CONFIRMED |
| F8 low, `<template>` SVG | `--browser-bbox rv_vrh/tpl.html` (`orchestrator_repro/f8.json`) | exit 2 `browser_svg_count_mismatch` | n/a | CONFIRMED |
| F9 low, `(1)` footnote | `footnote_paren` | exit 2 | exit 0 | CONFIRMED (regression) |
| F10 low, hidden disclosure | `B21_hidden_span` | exit 0 | exit 0 | CONFIRMED |
| F11 low, test gaps | hand mutants in the review | n/a | n/a | ACCEPTED (add tests with the fixes) |

Probed by the reviewer but intended behavior, not findings: `rounded_money_no_marker` and `sub_total_space` fail on
purpose (whole-number totals are exact unless marked with `≈`, AC-vrh-B14; `Sub total` is a subtotal row).
