# Fact-Checking, Evidence Ledger & Temporal Provenance Guide

Load this reference during Stage 1 (Research) and Stage 3 (Gate A / Gate D Entailment).

---

## 1. Immutable Evidence Ledger Schema (`evidence_ledger.json`)

Build `evidence_ledger.json` (or `.jsonl`) strictly from retrieved tool outputs before drafting. Every external URL and DOI in the final deliverable must exist in this ledger (`python -X utf8 -B scripts/verify_evidence_ledger.py --ledger evidence_ledger.json <report>`).

```json
{
  "sources": [
    {
      "source_id": "src-1",
      "canonical_url": "https://www.w3.org/TR/WCAG22/",
      "final_resolved_url": "https://www.w3.org/TR/WCAG22/",
      "doi": null,
      "authority_tier": 1,
      "data_period": "2023-2026",
      "published_date": "2023-10-05",
      "retrieved_utc": "2026-12-07T00:00:00Z",
      "conflict_group": null,
      "historical_baseline": false,
      "local_copy": "sources/WCAG22.html",
      "sha256": "<sha256 of the saved snapshot>",
      "verbatim_excerpts": [
        "Contrast Ratio: (L1 + 0.05) / (L2 + 0.05)"
      ]
    }
  ]
}
```

### Authority Tier Hierarchy
- **Tier 1 (Primary):** Official statutes/regulations, W3C/ISO/IETF normative specifications, statistical agencies, audited financial filings, original peer-reviewed papers/preprints, upstream official code/changelogs.
- **Tier 2 (Secondary Peer-Reviewed / Institutional):** Systematic reviews, meta-analyses, established institutional syntheses.
- **Tier 3 (Commentary / News / Blogs):** Trade press, vendor blogs, analyst commentary. Never let a Tier-3 summary override a Tier-1 primary record measuring the same population and period.

## 2. Two-Pass Claim Entailment Protocol (VeriScore Pattern)

1. **Pass 1 — Verifiable Claim Extraction:** Separate verifiable factual, quantitative, causal, and temporal statements from framing/opinion. Keep surrounding sentence context so pronouns and scope qualifiers stay attached.
2. **Pass 2 — Excerpt-Grounded Grading:** Grade each verifiable claim strictly against its `verbatim_excerpts` in `evidence_ledger.json`:
   - `ENTAILED`: Directly supported with matching scope, population, unit, and period.
   - `PARTIALLY_SUPPORTED`: Underlying direction holds, but scope, year, or caveat was overstated -> tighten wording to match the excerpt.
   - `CONTRADICTED`: Source says the opposite or gives a different number -> replace with verified figure or disclose discrepancy.
   - `UNSUPPORTED`: No retrieved excerpt backs the claim -> run targeted retrieval or remove/mark unverified.

## 3. URL & DOI Hygiene

- **Zero Redirect Wrappers:** Always resolve grounding/search redirect URLs (`vertexaisearch.cloud.google.com/grounding-api-redirect/...`, `google.com/url?...`, `bing.com/ck/a`) to their canonical destination URLs before writing the ledger or report.
- **Percent-Encode Legacy DOIs:** Some historical DOIs contain `<` or `>` characters (which break HTML `href` attributes if raw). Encode them per RFC 3986 (`%3C`, `%3E`).
- **Academic Metadata Verification:** When verifying academic DOIs with network access, confirm title/authors/year against Crossref (`https://api.crossref.org/works/{doi}`) or OpenAlex rather than trusting snippet titles.
- **Dead / Non-Resolving Links:** Distinguish verified link-rot (Wayback Machine archive exists -> cite archive clearly) from fabricated URLs (never existed -> hard delete and re-ground).

## 4. Conflicting Primary Sources & Temporal Validity

- **Conflicting Tier-1 Figures:** When two authoritative primary sources disagree (e.g., fiscal vs. calendar year, GAAP vs. non-GAAP, differing survey definitions), tag both in `evidence_ledger.json` with a shared `"conflict_group"` string and surface an explicit **Discrepancy / Methodological Delta** callout or table row showing both values and why they differ.
- **Three Distinct Dates:** Track `data_period` (when measured), `published_date` (when released), and `retrieved_utc` (when fetched).
- **No Recency Laundering:** If a 2026 article cites a 2023–2024 measurement, state the underlying measurement period (*"As of 2024, cited in a 2026 review..."*) rather than presenting it as a 2026 figure. Mark intentional historical baselines with `"historical_baseline": true`.
