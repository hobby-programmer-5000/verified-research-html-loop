# Deterministic Arithmetic, Multilingual AI-Slop & Epistemic Calibration Guide

Load this reference before drafting and during Stage 3 (Gate B & Gate D RLAIF Critique).

---

## 1. Single-Source-of-Truth Arithmetic (`Decimal`, Never Binary `float`)

- Compute all totals, percentages, ratios, YoY growth rates, and CAGRs in Python using `decimal.Decimal(str(x))` with explicit rounding rules (`ROUND_HALF_UP` / `ROUND_HALF_EVEN`), never mental arithmetic or unrounded binary floats.
- **Table Row/Column Sums:** `scripts/verify_report_gates.py` automatically checks every HTML `<table>`, Markdown GFM table and DOCX table with a `Total`/`Sum`/`합계`/`총계` row against the exact `Decimal` sum of the preceding rows. Whole-number columns must match exactly; decimal and percentage columns allow half a unit in the last shown place for each cell and for the total. Mark a total of rounded whole numbers with `≈` (e.g. `≈ 3,580`) to give it that rounding slack. A `Subtotal`/`소계` row sums the rows since the previous (sub)total, and a grand total sums all plain rows since the previous grand total. Cells may carry Markdown emphasis (`**150**`), a unit (`1,000원`, `10 USD`, `1.5%p`) shared by the column, or an accounting negative (`(20)`); `colspan`/`gridSpan` cells keep later columns aligned. A parenthesised number is read as an accounting negative only when that reading fits the total; if the column adds up only with `(n)` read as a plain or footnote number, it gets a `table_column_unchecked` warning, and a total that fits no reading is still a mismatch. A numeric total whose column cannot be summed gets a `table_column_unchecked` warning.
- **Percentage Shares:** Exhaustive composition tables must sum to `100%` within rounding tolerance; partial rankings ("Top 5 shown") must explicitly label the subset or include an `Other / Remaining` row.
- **Relative `%` vs. Percentage Points (`pp`):** When comparing two percentages (e.g., `10%` to `15%`), state `+5 pp` (percentage points) or `+50% relative increase` unambiguously—never conflate the two.
- **Chart-to-Table-to-Prose Parity:** Verify that bar heights/widths, line coordinates, data labels, table cells, and executive-summary headline counts match the exact same underlying numbers (especially after adding/removing sources or rows during revision loops!).
- **Unit & Prefix Consistency:** Never mix binary (`GiB`/`MiB`) with decimal (`GB`/`MB`), or drop scale suffixes (`$4.2M` in a table vs. `$4.2B` in prose). Pin currency FX rate and date whenever converting currencies.

## 2. Multilingual Density-Based AI-Slop Audit (EN / KO / JA / ZH)

Single-word blacklists cause false positives on technical writing and non-native authors. `scripts/verify_report_gates.py` strips code blocks, inline code, styles, SVGs, and verbatim blockquotes first, then evaluates **structural + density signals** (per 1,000 words in EN; per 1,000 non-space characters in KO/JA/ZH):

- **English (EN):**
  - Negative-parallelism crutches (`not only/just/merely X, but Y`).
  - Stacked double-hedges (`may potentially`, `could possibly`, `might be able to`).
  - Overused editorial clichés (`delve into`, `rich tapestry`, `stands as a testament`, `ever-evolving landscape`, `pivotal role`).
  - Compulsive recap stems (`In conclusion,`, `Overall,`, `Ultimately,`) and em-dash oversaturation (`> 10` per 1k words).
  - Unanchored weasel authorities (`experts say`, `studies show`, `industry reports indicate`) or magnitude words (`significantly`, `dramatically`) lacking a number or citation in the same sentence.
- **Korean (KO):**
  - Translationese & bureaucratic AI cadence (`~뿐만 아니라`, `~에 대하여`, `~라고 볼 수 있습니다`, `중요한 역할을 합니다/수행합니다`, `다양한 측면에서`, `주목할 만합니다`, `심층적으로`, `결론적으로`, `종합해 보면`).
  - Unanchored magnitude adverbs (`상당히`, `대폭`, `획기적으로`, `급격히`) or unnamed authorities (`많은 전문가들은`) without adjacent numbers or citations.
- **Japanese / Chinese (JA / ZH):**
  - High-density formulaic frames (`重要な役割を果た`, `多角的な観点から`, `結論として`; `不仅如此`, `发挥着重要作用`, `综上所述`, `值得注意的是`, `业内人士指出`).

## 3. Calibrated Uncertainty vs. Vague Filler (Do Not Over-Strip)

Removing *all* hedging produces dangerously overconfident prose that misleads readers. Apply this strict split:

| Type | Rule | Example |
| :--- | :--- | :--- |
| **Calibrated Uncertainty (KEEP)** | Anchored to a numeric range/CI, sample/scope caveat, named source disagreement, or explicit abstention | *"Agency A (2025) estimates 2.8%–3.2%; 2026 actuals are not yet published."* |
| **Vague Filler / Weasel Hedge (REWRITE)** | Unattributed authority, stacked modals, or unanchored qualitative adjectives | ``Many analysts believe performance could potentially improve dramatically.`` |

## 4. Anti-Sycophancy Premise Check

When the user prompt contains a leading assumption (*"Explain why X completely beats Y"* or *"Prove claim Z"*):
1. Retrieve balanced primary evidence including counter-evidence and failure modes.
2. If primary sources refute or qualify the premise, open the Executive Summary with a calm, evidence-backed scope correction instead of cherry-picking quotes to agree with the prompt.
