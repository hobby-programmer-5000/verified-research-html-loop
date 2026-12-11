# Literature Frontiers (2023–2026 arXiv Cross-Analysis)

Grounded synthesis of 60 `cs.CL` / `cs.AI` arXiv papers (`verified-research-papers-4m` corpus). Use these rules to tighten Gate A (Provenance), Gate B (Metrics & Calibration), and Gate D (Two-Pass Semantic Entailment & Judge Independence).

---

## 1. Five Core Debates & Empirical Boundaries

| Debate | Key Empirical Trade-Off | Operational Rule | Key Citations |
| :--- | :--- | :--- | :--- |
| **Atomic Fact (`FActScore`) vs. Sentence Verification** | With GPT-4/GPT-3.5 as extractors, atomic-fact extraction error rates roughly double in Bengali compared to Spanish and Arabic, and grounding errors appear in medium and low-resource languages ([arXiv:2406.19415](https://arxiv.org/abs/2406.19415)); atomic decomposition ignores fact importance; annotating attributability takes `3–5x` longer than informativeness (`HAGRID`); some claims need multi-sentence context, so sentence-level labels can miss it ([arXiv:2405.02228](https://arxiv.org/abs/2405.02228)). | Use a **hierarchical pipeline**: atomic facts for candidate recall, minimal evidence sets / sentence-level checks for precision confirmation. | [arXiv:2406.19415](https://arxiv.org/abs/2406.19415), [arXiv:2402.18045](https://arxiv.org/abs/2402.18045), [arXiv:2307.16883](https://arxiv.org/abs/2307.16883), [arXiv:2404.15588](https://arxiv.org/abs/2404.15588), [arXiv:2405.02228](https://arxiv.org/abs/2405.02228) |
| **Generation-Time (`G-Cite`) vs. Post-Hoc (`P-Cite`)** | `P-Cite` yields higher coverage (`75%` vs `37%` on ALCE) and higher average answer correctness (`78%` vs `69%`); both paradigms depend heavily on retrieval quality (`+50pp` on FEVER from `27% -> 77%`, `+47pp` coverage on LongBench-Cite from `11% -> 58%`). | Track retrieval/trace completeness explicitly; run post-hoc verification against retrieved full-text excerpts rather than trusting inline citations alone. | [arXiv:2509.21557](https://arxiv.org/abs/2509.21557), [arXiv:2510.25766](https://arxiv.org/abs/2510.25766), [arXiv:2508.00838](https://arxiv.org/abs/2508.00838) |
| **NLI Entailment vs. Multi-Agent Debate** | Standalone NLI (DeBERTa) reaches only `0.3157` overall Macro-F1 and recalls `5%` of `Not Enough Evidence` claims ([arXiv:2611.03093](https://arxiv.org/abs/2611.03093)); zero-shot debate moderators suffer order sensitivity and conformity bias (defaulting to neutral `Not Enough Evidence` verdicts; dropping error-correction training lowers Llama-3.1-8B accuracy `83.4% -> 76.4%` golden / `72.8% -> 63.0%` retrieved), and naive NLI+LLM consensus fusion drops Macro-F1 by `4.0–5.4` points. | Use NLI only as a **contradiction alarm**; never auto-map NLI–LLM disagreements to `Not Enough Evidence` (LLM is right `76–78%` vs NLI `12–14%` on disagreements). | [arXiv:2611.03093](https://arxiv.org/abs/2611.03093), [arXiv:2507.19090](https://arxiv.org/abs/2507.19090), [arXiv:2508.02584](https://arxiv.org/abs/2508.02584) |
| **Abstention vs. Over-Abstention** | Semantic entropy filtering boosts accuracy (`84.4% -> 86.0%` at 5% rejection), but human audits show `45.8%` of abstentions are unnecessary, and RAG often drives abstention to `0%` while keeping high hallucination (`65.4%`). | Never evaluate abstention with a single accuracy or hallucination metric; report **`(coverage, risk)`** and calibration (`AUROC`/`ECE`/`Brier`). | [arXiv:2404.10960](https://arxiv.org/abs/2404.10960), [arXiv:2405.02228](https://arxiv.org/abs/2405.02228), [arXiv:2610.16318](https://arxiv.org/abs/2610.16318), [arXiv:2608.10008](https://arxiv.org/abs/2608.10008) |
| **LLM-as-a-Judge vs. Human Anchor** | Judge performance flips by domain (e.g., `33–50%` on spoken text) and may show self-family bias (offered as a possible explanation in [arXiv:2510.13898](https://arxiv.org/abs/2510.13898)); string-matcher/tool variance (`0.95` spread) can dwarf F1 differences (`0.25`). | Never use uncalibrated LLM judges for absolute truth rates; log judge model/prompt/bias and spot-check with stratified human anchors. | [arXiv:2510.13898](https://arxiv.org/abs/2510.13898), [arXiv:2608.10008](https://arxiv.org/abs/2608.10008), [arXiv:2502.10881](https://arxiv.org/abs/2502.10881) |

---

## 2. Gate A / B / D Upgrades

- **Gate A (`A1–A5`, Provenance & Trace Completeness):**
  - Record `trace_completeness: full | vendor_filtered | unknown` ([arXiv:2508.00838](https://arxiv.org/abs/2508.00838)).
  - Require body-text `verbatim_excerpts` (downgrade metadata-only citations to `PARTIALLY_SUPPORTED`; this skill's own rule).
  - Flag `evidence_postdates_claim` / `stale_evidence` against `claim_date` (this skill's own rule), and record source-level dispersion across conflicting Tier-1/multilingual sources ([arXiv:2602.18693](https://arxiv.org/abs/2602.18693) quantifies disagreement among sources).
- **Gate B (`B1–B5`, Math, Units, Multilingual & Calibration):**
  - Always state numerator, denominator, and exclusion rules (this skill's own rule).
  - Normalize units (this skill's own rule; [arXiv:2610.00689](https://arxiv.org/abs/2610.00689) leaves unit conversions out of scope).
  - Explicitly verify **inequality direction** (`>` vs `<`, [arXiv:2610.00689](https://arxiv.org/abs/2610.00689)).
  - Tag translated low-resource evidence as `evidence_language: translated` rather than promoting to `ENTAILED` without native checks ([arXiv:2406.19415](https://arxiv.org/abs/2406.19415)).
  - Pair confidence claims with `(coverage, risk)` or `AUROC`/`ECE`/`Brier` ([arXiv:2610.16318](https://arxiv.org/abs/2610.16318), [arXiv:2512.03107](https://arxiv.org/abs/2512.03107)).
- **Gate D (`D1–D6`, Entailment & Judge Independence):**
  - Keep `PARTIALLY_SUPPORTED` as a first-class label ([arXiv:2404.15588](https://arxiv.org/abs/2404.15588)).
  - Audit decomposition (merge/split/grounding) before stripping `UNSUPPORTED` atomic facts ([arXiv:2406.19415](https://arxiv.org/abs/2406.19415), [arXiv:2407.12425](https://arxiv.org/abs/2407.12425)).
  - Verify evidence-side numerical/inequality entailment rather than surface lexical overlap ([arXiv:2610.00689](https://arxiv.org/abs/2610.00689)).
  - Escalate NLI–LLM disagreements instead of defaulting to `NEI` ([arXiv:2611.03093](https://arxiv.org/abs/2611.03093)), decompose aggregate KPIs by subgroup, and flag `judge_family_overlap: true` when evaluator and generator share a model family ([arXiv:2510.13898](https://arxiv.org/abs/2510.13898) suggests, but does not show, same-family judge bias).
