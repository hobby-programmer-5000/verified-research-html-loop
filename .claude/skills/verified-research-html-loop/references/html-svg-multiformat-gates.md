# HTML, WCAG 2.2, SVG 2 Layout & Multi-Format Report Gates

Load this reference when authoring self-contained HTML/SVG reports or non-HTML formats (Markdown, PDF, DOCX, JSON).

---

## 1. Self-Contained Static HTML Security & CSP3 (`<meta>`)

`scripts/verify_html_gates.py` runs an HTML5 DOM/AST allowlist audit (not fragile regexes):
- **Zero Active Content:** Disallows `<script>`, `<foreignObject>`, `<iframe>`, `<frame>`, `<frameset>`, `<object>`, `<embed>`, `<applet>`, `<base>`, `<form>`, `<input>`, `<button>`, `<textarea>`, `<select>`, `<meta http-equiv="refresh">`, SVG SMIL (`<animate>`, `<set>`, `<animateTransform>`, `<animateMotion>`), `srcdoc`, and any `on*` inline handler.
- **Browser-Equivalent Parsing:** Elements inside `<svg>`/`<math>` are foreign content, as in the HTML parsing algorithm: their `<style>`, `<title>`, `<desc>` and `<textarea>` hold markup, not raw text, and an `<img>`-style breakout tag leaves the SVG/MathML. At HTML integration points (SVG `<foreignObject>`/`<desc>`/`<title>`, MathML `<mi>`/`<mo>`/`<mn>`/`<ms>`/`<mtext>`, `<annotation-xml encoding="text/html">`) a child `<style>`/`<title>`/`<textarea>` is an HTML element and raw text again. `<noscript>` content is raw text, as browsers with scripting read it. So an `on*` handler hidden by any of these tricks is still found (the `<noscript>` content is also audited as markup).
- **URI Hygiene:** HTML-entity-decodes and strips control characters from `href`/`xlink:href`/`src`/`data` before blocking `javascript:`, `vbscript:`, `data:text/html`, `data:image/svg+xml`, and `data:application/xhtml+xml`. Permits raster base64 images (`data:image/(png|jpeg|webp|gif);base64,...`) and internal `<use href="#id">`.
- **100% Offline Self-Containment:** Disallows any absolute or protocol-relative (`//host`) URI on an element other than a link (`<a>`/`<area>`): `<link href>`, `<img src>`/`srcset`, `<video poster>`, `<audio>`/`<source src>`, SVG `<image>`/`<use>`/`<feImage href>`, `<frame src>`, plus CSS `@import`/`url(http...)`/`url(//...)`/`image-set("http...")` in `<style>` and in `style="..."` attributes (CSS escapes such as `url(\68ttps://...)` are decoded first), so reports never track readers or hang offline renderers.
- **Recommended `<meta>` CSP (Place First Inside `<head>` After `<meta charset>`):**
  ```html
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src 'none'; script-src 'none'; object-src 'none'; connect-src 'none'; media-src 'none'; frame-src 'none'; base-uri 'none'; form-action 'none';">
  ```
  *(Per W3C CSP Level 3 §3.3, omit `report-uri`, `frame-ancestors`, and `sandbox` from `<meta>` CSP because browsers ignore them inside `<meta>`.)*
- **CSP Policy Check:** The policy is parsed. Its script policies may only hold `'none'`, `'self'`, nonces, hashes or `'report-sample'`: for `<script>` elements `script-src-elem`, for inline handlers `script-src-attr`, each falling back to `script-src` and then `default-src` (CSP3). An empty policy, a policy that leaves either kind unrestricted, or one allowing `*`, schemes, hosts or `'unsafe-*'` is an error under `--require-csp` (a warning otherwise).

## 2. WCAG 2.2 Color Contrast (+ Advisory APCA) & CSS Color 4

- **WCAG 2.2 Formula:** Linearize sRGB using threshold **`0.04045`** (from the informative note in WCAG 2.2's "relative luminance" definition; WCAG text before May 2021 used `0.03928`), compute `L = 0.2126*R + 0.7152*G + 0.0722*B`, and contrast ratio `(L1 + 0.05) / (L2 + 0.05)`. A translucent background is first composited over the page background, then the foreground over the result.
- **Thresholds:**
  - **Level AAA (Default Target):** Normal text `>= 7.0:1`; Large text (`>= 24px` normal or `>= 18.66px` bold) `>= 4.5:1`.
  - **Level AA (`--level aa`):** Normal text `>= 4.5:1`; Large text `>= 3.0:1`.
  - **SC 1.4.11 Non-Text / Graphical Objects:** Meaningful chart bars, lines, plot markers, and axis borders `>= 3.0:1` against adjacent fill.
- **CSS Color 4 Support:** `verify_html_gates.py` resolves `:root` CSS custom properties (`var(--token, fallback)`) and parses `#rgb`/`#rrggbb`/`#rrggbbaa`, named colors, `rgb()`/`rgba()`, `hsl()`/`hsla()`, `oklab()`, and `oklch()` via W3C CSS4 matrices.
- **Pluggable Contrast Policy (`--contrast-policy`):** Default `wcag22` enforces the WCAG 2.2 ratios and emits advisory APCA `Lc`; `wcag22+apca` additionally enforces `|Lc| >= 75` for WCAG normal-size text and `>= 60` for WCAG large text to catch dark-mode perceptual readability traps. This is a simplification: APCA Bronze simple mode keys thresholds to use, not to WCAG size classes (Lc 75 for body text no smaller than 18px/400, 16px/500 or 14px/700; Lc 60 for content text that is not body text; Lc 45 for fonts larger than 36px). APCA is the candidate contrast method for the future WCAG 3, not a W3C standard.
- **Light & Dark Theme Separation:** Brace-stack CSS parsing separates base (`light`) tokens/rules from `@media (prefers-color-scheme: dark)` overrides and verifies contrast on both themes. The dark pass re-checks the unconditional rules with the dark token values (dark rules for the same selector win), takes the page background from the dark tokens or the `body`/`html` rule before falling back to `#0F172A`, and re-checks inline SVG text with the dark theme.

## 3. Accurate SVG 2 Text Bounds & Anti-Clipping Rules

- Always set an explicit numeric `viewBox="minX minY width height"` (`width > 0`, `height > 0`) and explicit `font-size` on `<text>` or its parent `<g>`/`<svg>` so width estimation does not fall back to generic defaults.
- `verify_html_gates.py` applies:
  - Full cumulative `3×3` affine CTM stack (`translate`, `scale`, `rotate(a[,cx,cy])`, `skewX`, `skewY`, `matrix`) across nested `<g>` and `<text>`.
  - Per-`<tspan>` chunk layout (`x`, `y`, `dx`, `dy` including `em` and negative offsets) so multi-line SVG labels are bounded per line; a `<tspan>` without its own `x`/`y` continues the line after the previous text, and `text-anchor` applies to the whole line.
  - SVG text contrast uses the SVG default fill (black) when no fill is set and resolves `fill="currentColor"` from the CSS `color`. CSS fills are resolved with selector matching (type, class, id and attribute selectors, descendant/child/sibling combinators, classes and ids on ancestors outside the SVG, structural pseudo-classes) and specificity. A fill that cannot be resolved (e.g. a gradient), or one where a rule the gate cannot evaluate statically (e.g. `:has()`) would change the verdict, is a `svg_fill_unresolved` warning, not an error.
  - Unicode UAX #11 East Asian Width (`W`/`F` Hangul/Han/Kana `~0.98 * fs`) combined with proportional Latin ratios (`0.34–0.80 * fs`) and bold scaling.
  - 4-corner transformed bounding-box checks against `[minX, minX+W]` and `[minY, minY+H]` (supporting `0°`, `-90°`, `-45°`, `45°`, `90°` labels accurately), plus pairwise text-overlap warnings (`> 4px` overlap).
- **Optional Live DOM Confirmation (`--browser-bbox`):** Pass `--browser-bbox` to invoke [scripts/browser_bbox_probe.py](../scripts/browser_bbox_probe.py), which serves the HTML on `127.0.0.1:0`, waits until the tab has loaded the report (not the initial `about:blank`), and measures exact rendered `el.getBBox()` + `el.getCTM()` via offline headless Chromium/Edge (`--host-resolver-rules="MAP * ~NOTFOUND , EXCLUDE 127.0.0.1"`), gracefully falling back with `skipped_tools` if no browser is installed. A browser that never loads the report (`browser_cdp_timeout`, `browser_document_timeout`) or measures fewer SVGs than the document renders (`browser_svg_count_mismatch`; an `<svg>` inside `<template>` is not rendered and not counted) is an SVG error (exit `2`), never a pass; `--browser-timeout` sets the wait (default `12` s).

## 4. Non-HTML Deliverable Checklists

- **Markdown (`.md`):** `scripts/verify_report_gates.py` checks heading hierarchy, GFM table column alignment, GitHub-style `#anchor` links, `Decimal` table totals, redirect URLs, invisible Unicode, and multilingual slop density.
- **DOCX (`.docx`):** `scripts/verify_report_gates.py` and `scripts/verify_evidence_ledger.py` parse OOXML natively via Python stdlib (`zipfile` + XML) to verify table `Decimal` sums, hyperlink URL grounding & redirect hygiene, Heading 1–6 structure, and `wp:docPr/@descr` image alt-text.
- **PDF (`.pdf`):** Auto-detects `pypdf`/`PyPDF2` when installed to check `/URI` link annotations, blank pages, text hygiene, and ledger grounding; reports `skipped_tools` honestly when absent instead of faking a pass.
- **JSON (`.json`):** Strict JSON parsing (rejecting `NaN`/`Infinity`) and `claims[].source_ids -> sources[]` referential integrity.
