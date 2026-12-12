# verified-research-html-loop

> **Domain-agnostic, model-agnostic AI agent skill (v2.2.0) for cross-source deep research, immutable evidence-ledger grounding (with Gate A1–A5 provenance & optional cached live HTTP/Wayback/Crossref checks), `Decimal` arithmetic auditing, multilingual AI-slop/epistemic calibration, and WCAG 2.2 (+ APCA) / SVG 2 / CSP3 self-verified reports across HTML, Markdown, JSON, native DOCX, and PDF.**

`verified-research-html-loop` automates multi-source deep research across any field and wraps deliverable production in a bounded, 5-iteration verification loop. Built on the [Agent Skills open specification](https://agentskills.io/specification) with progressive disclosure (`SKILL.md` + on-demand `references/` + zero-dependency Python 3.10+ `scripts/`), it operates **100% standalone** without model or plugin lock-in.

## What's New in v2.2.0

- **2023–2026 Literature Frontiers (`references/literature_frontiers_2026.md`):** Synthesis of 60 `cs.CL`/`cs.AI` arXiv papers covering `G-Cite` vs `P-Cite`, NLI vs multi-agent debate, `(coverage, risk)` abstention reporting, and judge self-family bias.
- **Gate A1–A5 Provenance & Ledger Hardening (`scripts/verify_evidence_ledger.py`):** Enforces `trace_completeness`, `excerpt_scope=metadata_only`, `evidence_postdates_claim`, `evidence_language=translated`, and `--strict-provenance`; blocks leaked search-proxy redirects inside the ledger itself; fixes balanced-parenthesis URL extraction (e.g., Wikipedia links).
- **Browser Cascade & End-Tag Parsing (`scripts/verify_html_gates.py`):** An SVG presentation attribute (`fill="..."`, `font-size="..."`) now loses to every author CSS rule, `!important` included, as in browsers (SVG 2 gives it specificity 0); `</p>` and `</br>` inside `<svg>`/`<math>` break out of foreign content as the WHATWG parser does, so a handler hidden behind `<svg></p><style>` is found and one inside `<svg></br><title>` is no longer a false alarm. Still not modelled: `@layer` order, HTML insertion modes (tables, `<select>`), end tags implied by start tags and the adoption agency algorithm.
- **CSS4 / SVG 2 / Multi-Format & CDP Bug Fixes:** Fixes SVG percentage/unit coordinates (`<text x="50%" y="50%">`), CSS4 `grad` angle parsing, nested `var(--a, var(--b, rgb(...)))` fallbacks, `content: "}"` CSS string block parsing, SVG `--contrast-policy wcag22+apca` parity, escaped `\|` Markdown cells, mid-table `Total` rows, double HTML unescaping, and RFC 6455 fragmented WebSocket CDP frames (`scripts/browser_bbox_probe.py`).

## Highlights from v2.1.0

- **Optional Live URL / Wayback / Crossref Verification (`scripts/verify_evidence_ledger.py --check-live`):** Adds opt-in cached HTTP verification, Wayback Machine CDX `link_rot` vs hallucinated-URL classification on `404`/`410`, Crossref REST DOI checks, and native DOCX/optional PDF locator extraction while preserving zero-network deterministic offline defaults.
- **Light/Dark `@media` CSS Parsing, Pluggable APCA Policy & Live DOM BBox (`scripts/verify_html_gates.py` + `scripts/browser_bbox_probe.py`):** Separates base (`light`) and `@media (prefers-color-scheme: dark)` CSS tokens for independent contrast audits, adds `--contrast-policy wcag22|wcag22+apca`, and adds opt-in `--browser-bbox` for pixel-exact offline Chromium/Edge `getBBox()+getCTM()` confirmation.
- **Native Stdlib DOCX & Auto-Detected PDF Gates (`scripts/verify_report_gates.py`):** Parses `.docx` OOXML (`zipfile` + XML) with zero external dependencies for table `Decimal` totals, hyperlinks, heading outline, and image alt-text; auto-detects `pypdf`/`PyPDF2` for `.pdf` with honest `skipped_tools` reporting.

## Highlights from v2.0.0

- **Upgraded HTML / CSS4 / WCAG 2.2 / SVG 2 Gate (`scripts/verify_html_gates.py`):**
  - **Bug Fixes & Batch Diagnostics:** Fixed the line-24 raw-string quote bug, replaced fail-fast single-assert crashes with full-document multi-defect collection (`--json` + distinct exit codes), and wired WCAG contrast verification directly into the gate (previously dead code).
  - **W3C WCAG 2.2 + CSS Color 4 + Advisory APCA:** Uses the `0.04045` sRGB linearization constant (from the informative note in WCAG 2.2's relative-luminance definition), resolves `:root` custom properties (`var(--token, fallback)`), parses `#hex`, `rgb/rgba`, `hsl/hsla`, `oklab()`, and `oklch()` with alpha compositing, enforces AAA (`7.0:1` normal / `4.5:1` large) or AA (`--level aa`), and reports advisory polarity-aware APCA `Lc`.
  - **Accurate SVG 2 Layout Engine:** Parses inline `<svg>` via HTML5 DOM (not fragile regexes), honors `viewBox` `(min_x, min_y, w, h)` with spaces or commas, accumulates 3×3 affine CTM transforms (`translate`/`scale`/`rotate(a[,cx,cy])`/`skew`/`matrix`), evaluates `<tspan>` chunks per line, estimates multilingual widths via Unicode UAX #11 (`unicodedata.east_asian_width`) + proportional Latin metrics, and flags pairwise text-label overlaps.
  - **AST Security, CSP3 & Link Hygiene:** Blocks `<script>`, `<foreignObject>`, SMIL `<animate>`/`<set>`, `on*`, HTML-entity-obfuscated `javascript:`/`data:text/html`/`data:image/svg+xml`, external CSS/font/image leakage; checks `<meta http-equiv="Content-Security-Policy">`, broken `#anchor` links, leaked search-proxy redirects, unencoded DOI characters (`<`/`>`), invisible Unicode, placeholders, `[data-lang]` parity, and optional `--no-pii`.
- **Multi-Format Arithmetic & Multilingual Anti-Slop Gate (`scripts/verify_report_gates.py`):**
  - Supports **Markdown**, **HTML**, and **JSON** deliverables.
  - Recomputes `Total`/`Sum`/`합계` table rows with exact `decimal.Decimal` arithmetic.
  - Validates Markdown heading hierarchy, GFM table column counts, `#anchor` slugs, and strict JSON (`NaN`/`Infinity` rejected).
  - Density-based EN/KO/JA/ZH AI-slop & weasel-word audit that strips code/blockquotes and **whitelists calibrated uncertainty** (numeric ranges, sample caveats, named citations, explicit abstentions).
- **Evidence Ledger & Temporal Grounding Gate (`scripts/verify_evidence_ledger.py`):**
  - Asserts 100% of cited report URLs and DOIs exist in `evidence_ledger.json`/`.jsonl` (preventing hallucinated links).
  - Flags recency laundering (`published_date` significantly newer than `data_period`), stale datasets (`--max-age-years`), and unsurfaced Tier-1 source conflicts.

## Installation (Agent Skills Open Standard)

Clone or copy this folder into any [Agent Skills](https://agentskills.io/specification)-compatible workspace or global skills directory (such as `.agents/skills/verified-research-html-loop/` for project-level use, or your agent's global skills/plugins directory):

```bash
git clone https://github.com/hobby-programmer-5000/verified-research-html-loop.git .agents/skills/verified-research-html-loop
```

> **Format Scope Note:** Despite its historical `-html-` slug, this skill supports **HTML** (default self-contained editorial output), **Markdown**, **JSON**, native stdlib **DOCX**, and auto-detected **PDF** (`pypdf`) deliverables. All core verification scripts require **Python 3.10+ standard library only**; live `--check-live` HTTP checks and `--browser-bbox` DOM probes are strictly opt-in.

## Quick Verification

```bash
# Run HTML security, WCAG 2.2 contrast, SVG 2 bounds & link gates
python -X utf8 -B scripts/verify_html_gates.py --json --level aaa report.html

# Run multi-format table arithmetic, Markdown/JSON & multilingual slop gates
python -X utf8 -B scripts/verify_report_gates.py --json report.md

# Verify 100% URL/DOI grounding against an immutable evidence ledger
python -X utf8 -B scripts/verify_evidence_ledger.py --ledger evidence_ledger.json --json report.html

# Run the bundled self-test suite
python -X utf8 -B -m unittest discover -s tests -v
```

## Repository Structure

```text
verified-research-html-loop/             # main files (.claude/, .github/ and experiments/ not shown)
├── SKILL.md                              # Core deep-research & verification skill (v2.2.0)
├── scripts/
│   ├── verify_html_gates.py              # AST security, CSP3, WCAG 2.2/APCA, light/dark CSS4, SVG 2 CTM/UAX#11 & link gate
│   ├── browser_bbox_probe.py             # Optional offline Chromium/Edge DOM getBBox()+getCTM() probe
│   ├── verify_report_gates.py            # Multi-format (MD/HTML/JSON/DOCX/PDF) Decimal math & multilingual slop gate
│   └── verify_evidence_ledger.py         # URL/DOI provenance (Gate A1-A5), temporal validity, Tier-1 conflicts & opt-in --check-live
├── references/
│   ├── fact-check-and-provenance.md      # Evidence ledger schema, 2-pass entailment & conflict hierarchy
│   ├── math-and-anti-slop.md             # Decimal math, multilingual slop density & calibrated uncertainty
│   ├── html-svg-multiformat-gates.md     # WCAG 2.2/APCA, CSP3, SVG 2 layout & non-HTML format checklists
│   └── literature_frontiers_2026.md      # 2023-2026 arXiv cross-analysis (60 cs.CL/cs.AI papers)
├── tests/
│   ├── test_research_gates.py            # Unit & integration tests for the bundled scripts
│   ├── test_audit_fixes.py               # Regression tests for the 2026-12 audit fixes
│   ├── test_loop_state.py                # loop-engineering stage ledger tests
│   ├── test_regate.py                    # loop-engineering re-gate tests
│   └── test_run_detached.py              # loop-engineering detached-run tests
├── CONTRIBUTORS.md                       # Human-AI role division
├── LICENSE                               # MIT License
└── README.md
```

## Contributors

| Role | Contributor | Scope |
| :--- | :--- | :--- |
| **Project Owner & Research Loop Architect** | `@hobby-programmer-5000` | Loop design, domain & model-agnostic policy, verification standards, final sign-off |
| **AI Co-Author & Verification Gate Engineer** | **Gemini** (`@gemini-code-assist-user`) | `SKILL.md` v1–v2.2, 2026 literature pack, Gate A1–A5 provenance, `verify_html_gates.py` (WCAG 2.2, CSS4, APCA, CSP3, SVG 2 CTM), `verify_report_gates.py` (Decimal tables, multilingual slop, DOCX/PDF), `verify_evidence_ledger.py` (provenance, `--check-live`), `browser_bbox_probe.py`, references, tests, CI & install guide |
| **AI Co-Author & Loop Engineering Implementer** | **Claude** (`@claude`) | `.claude/skills` copies + sync CI, `loop-engineering` orchestrator (`loop_state.py`, `regate.py`, `run_detached.py`), `--check-excerpts`, the `experiments/loop-engineering-2026-12` runs and fixes |

## License

Released under the [MIT License](./LICENSE).
