# HTML, WCAG 2.2, SVG 2 Layout & Multi-Format Report Gates

Load this reference when authoring self-contained HTML/SVG reports or non-HTML formats (Markdown, PDF, DOCX, JSON).

---

## 1. Self-Contained Static HTML Security & CSP3 (`<meta>`)

`scripts/verify_html_gates.py` runs an HTML5 DOM/AST allowlist audit (not fragile regexes):
- **Zero Active Content:** Disallows `<script>`, `<foreignObject>`, `<iframe>`, `<object>`, `<embed>`, `<applet>`, `<base>`, `<form>`, `<input>`, `<button>`, `<textarea>`, `<select>`, `<meta http-equiv="refresh">`, SVG SMIL (`<animate>`, `<set>`, `<animateTransform>`, `<animateMotion>`), `srcdoc`, and any `on*` inline handler.
- **URI Hygiene:** HTML-entity-decodes and strips control characters from `href`/`xlink:href`/`src`/`data` before blocking `javascript:`, `vbscript:`, `data:text/html`, `data:image/svg+xml`, and `data:application/xhtml+xml`. Permits raster base64 images (`data:image/(png|jpeg|webp|gif);base64,...`) and internal `<use href="#id">`.
- **100% Offline Self-Containment:** Disallows external `<link rel="stylesheet" href="http...">`, `<img src="http...">`, `<image href="http...">`, `<use href="http...">`, and CSS `@import`/`url(http...)` so reports never track readers or hang offline renderers.
- **Recommended `<meta>` CSP (Place First Inside `<head>` After `<meta charset>`):**
  ```html
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src 'none'; script-src 'none'; object-src 'none'; connect-src 'none'; media-src 'none'; frame-src 'none'; base-uri 'none'; form-action 'none';">
  ```
  *(Per W3C CSP Level 3 §3.3, omit `report-uri`, `frame-ancestors`, and `sandbox` from `<meta>` CSP because browsers ignore them inside `<meta>`.)*

## 2. WCAG 2.2 Color Contrast (+ Advisory APCA) & CSS Color 4

- **Normative Formula (W3C WCAG 2.2 / IEC 61966-2-1):** Linearize sRGB using threshold **`0.04045`** (not legacy `0.03928`), compute `L = 0.2126*R + 0.7152*G + 0.0722*B`, and contrast ratio `(L1 + 0.05) / (L2 + 0.05)` after alpha-compositing foreground over background.
- **Thresholds:**
  - **Level AAA (Default Target):** Normal text `>= 7.0:1`; Large text (`>= 24px` normal or `>= 18.66px` bold) `>= 4.5:1`.
  - **Level AA (`--level aa`):** Normal text `>= 4.5:1`; Large text `>= 3.0:1`.
  - **SC 1.4.11 Non-Text / Graphical Objects:** Meaningful chart bars, lines, plot markers, and axis borders `>= 3.0:1` against adjacent fill.
- **CSS Color 4 Support:** `verify_html_gates.py` resolves `:root` CSS custom properties (`var(--token, fallback)`) and parses `#rgb`/`#rrggbb`/`#rrggbbaa`, named colors, `rgb()`/`rgba()`, `hsl()`/`hsla()`, `oklab()`, and `oklch()` via W3C CSS4 matrices.
- **Pluggable Contrast Policy (`--contrast-policy`):** Default `wcag22` enforces W3C WCAG 2.2 normatively and emits advisory APCA `Lc`; `wcag22+apca` additionally enforces APCA `|Lc| >= 75` (normal) / `>= 60` (large) to catch dark-mode perceptual readability traps while keeping the policy cleanly swappable once WCAG 3.0 finalizes.
- **Light & Dark Theme Separation:** Brace-stack CSS parsing separates base (`light`) tokens/rules from `@media (prefers-color-scheme: dark)` overrides and verifies contrast on both themes independently.

## 3. Accurate SVG 2 Text Bounds & Anti-Clipping Rules

- Always set an explicit numeric `viewBox="minX minY width height"` (`width > 0`, `height > 0`) and explicit `font-size` on `<text>` or its parent `<g>`/`<svg>` so width estimation does not fall back to generic defaults.
- `verify_html_gates.py` applies:
  - Full cumulative `3×3` affine CTM stack (`translate`, `scale`, `rotate(a[,cx,cy])`, `skewX`, `skewY`, `matrix`) across nested `<g>` and `<text>`.
  - Per-`<tspan>` chunk layout (`x`, `y`, `dx`, `dy` including `em`) so multi-line SVG labels are bounded per line.
  - Unicode UAX #11 East Asian Width (`W`/`F` Hangul/Han/Kana `~0.98 * fs`) combined with proportional Latin ratios (`0.34–0.80 * fs`) and bold scaling.
  - 4-corner transformed bounding-box checks against `[minX, minX+W]` and `[minY, minY+H]` (supporting `0°`, `-90°`, `-45°`, `45°`, `90°` labels accurately), plus pairwise text-overlap warnings (`> 4px` overlap).
- **Optional Live DOM Confirmation (`--browser-bbox`):** Pass `--browser-bbox` to invoke [scripts/browser_bbox_probe.py](../scripts/browser_bbox_probe.py), which serves the HTML on `127.0.0.1:0` and measures exact rendered `el.getBBox()` + `el.getCTM()` via offline headless Chromium/Edge (`--host-resolver-rules="MAP * ~NOTFOUND , EXCLUDE 127.0.0.1"`), gracefully falling back with `skipped_tools` if no browser is installed.

## 4. Non-HTML Deliverable Checklists

- **Markdown (`.md`):** `scripts/verify_report_gates.py` checks heading hierarchy, GFM table column alignment, GitHub-style `#anchor` links, `Decimal` table totals, redirect URLs, invisible Unicode, and multilingual slop density.
- **DOCX (`.docx`):** `scripts/verify_report_gates.py` and `scripts/verify_evidence_ledger.py` parse OOXML natively via Python stdlib (`zipfile` + XML) to verify table `Decimal` sums, hyperlink URL grounding & redirect hygiene, Heading 1–6 structure, and `wp:docPr/@descr` image alt-text.
- **PDF (`.pdf`):** Auto-detects `pypdf`/`PyPDF2` when installed to check `/URI` link annotations, blank pages, text hygiene, and ledger grounding; reports `skipped_tools` honestly when absent instead of faking a pass.
- **JSON (`.json`):** Strict JSON parsing (rejecting `NaN`/`Infinity`) and `claims[].source_ids -> sources[]` referential integrity.
