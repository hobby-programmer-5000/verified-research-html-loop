---
name: verified-research-html-loop
description: Run multi-source cross-verified deep research on any topic (market, policy, science, product, finance, or tech) and execute an automated multi-iteration verification and self-correction loop (cross-source fact-check, arithmetic check, AI slop and RLAIF audit, link grounding, plus static/AAA contrast/SVG gates when outputting HTML) until all checks pass. Use when the user asks for deep research with automated fact-checking, loop-engineered research, or a self-verified report in HTML or any requested format.
---
# Verified Research HTML Loop

Execute a domain-agnostic deep research, synthesis, and bounded self-verification loop so multi-source investigations across any field ship accurate and complete without manual back-and-forth refinement.

## When to Use

- The user requests multi-source cross-research on any subject (market, industry, science, policy, product comparison, finance, or technology).

- The user asks to apply loop engineering, cross-source fact-checking, AI slop auditing, or RLAIF verification before delivering findings.

- A complex synthesis benefits from iterating up to a bounded cap (default 3 to 5 cycles) until all factual, structural, and visual checks pass.

## Steps

1. **Scope and Cross-Source Research (Parallel Fan-Out)**

   - Decompose the topic into specific sub-questions, quantitative benchmarks, primary claims, opposing viewpoints, and edge cases.
   - Run batched web searches across primary sources, official statistics, academic papers, and independent analyses.
   - Record every verbatim source URL and exact figure before drafting so every claim, date, and number is grounded in retrieved evidence.
   - Generate conceptual diagrams or illustrations only when visual structure adds clarity beyond prose and charts.

2. **Draft the Deliverable (HTML by Default, or Requested Format)**

   - Default to a self-contained static editorial HTML report (no JavaScript, open-canvas layout, inline SVG charts, clickable inline links, and a numbered Sources list) unless the user requests another format (such as PDF, Google Doc, or Markdown).
   - Explicitly surface conflicting figures across sources rather than silently picking one.

3. **Run the Bounded Verification Loop (Max 5 Iterations)**

   Run automated verification checks after each edit until all gates pass or the iteration cap is reached:

   - **Fact-Check & Cross-Source Gate:** Compare every key claim, date, and statistic against retrieved primary sources; flag and resolve discrepancies or stale figures.
   - **Link & Arithmetic Gate:** Verify 100% of cited URLs match retrieved tool outputs, confirm every inline citation appears in the Sources list, and double-check all totals, percentages, and unit conversions.
   - **AI Slop & RLAIF Audit:** Remove unsupported generalizations, inflated estimates, repetitive filler, and qualitative guesses disguised as hard metrics.
   - **HTML & Visual Gates (when outputting HTML):** Run a sandbox Python script asserting zero `<script>`/handler/form tags, WCAG AAA contrast (>= 7.0:1) on all token pairs, and rotation-aware `<svg>` `viewBox` bounds with no clipped labels.

4. **Deliver**

   - Present the verified deliverable (Canvas preview for HTML, or the requested file/document) without duplicating its contents in chat.
   - Summarize the headline finding and note which factual, arithmetic, or visual defects the verification loop caught and fixed automatically.

## Gotchas

- Never allow headless browser commands to hang on external font requests in offline sandboxes; run deterministic Python XML, regex, and contrast checks first, and use offline host-resolver flags with short timeouts if rendering screenshots.

- Always include a rotation-aware check for vertical Y-axis SVG labels (`rotate(-90)`) so they are not falsely flagged as horizontal edge overflows.

- Never exceed the agreed iteration cap (default 5); if a claim cannot be verified within the cap, mark it explicitly or omit it rather than guessing.
