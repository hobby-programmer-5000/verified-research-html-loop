# verified-research-html-loop

> **Domain-agnostic AI agent skill for cross-source deep research, RLAIF/AI-slop auditing, fact-checking, and self-verified editorial HTML reports.**

`verified-research-html-loop` automates multi-source deep research across any domain (market, policy, science, finance, product, or engineering) and wraps report generation in a bounded 5-cycle verification loop. Every claim, citation, calculation, contrast ratio, and inline SVG label is audited before delivery.

## Verification Gates

1. **Cross-Source Fact-Check Gate:** Reconciles dates, statistics, and conflicting primary vs. secondary sources explicitly.
2. **Link & Arithmetic Gate:** Ensures 100% of inline URLs come from retrieved sources, match the numbered `Sources` list, and pass arithmetic checks.
3. **AI Slop & RLAIF Audit:** Strips ungrounded hype, vague filler, and qualitative guesses disguised as hard metrics.
4. **Static HTML, WCAG AAA & SVG Bounds Gate:** Enforces static security (zero JS/forms), `>= 7.0:1` text contrast, and rotation-aware `<svg>` `viewBox` label bounds.

## Repository Structure

```text
verified-research-html-loop/
├── SKILL.md                     # Core deep-research & verification skill
├── scripts/
│   └── verify_html_gates.py     # Static HTML, WCAG AAA & SVG bounds checker
├── CONTRIBUTORS.md              # Human-AI role division
├── LICENSE                      # MIT License
└── README.md
```

## Contributors

| Role | Contributor | Scope |
| :--- | :--- | :--- |
| **Project Owner & Research Loop Architect** | `@hobby-programmer-5000` | Loop design, cross-domain scope, verification standards, final sign-off |
| **AI Co-Author & Verification Gate Engineer** | **Gemini** (`@gemini-code-assist-user`) | `SKILL.md` authoring, HTML/AAA/SVG gate script, documentation |

## License

Released under the [MIT License](./LICENSE).
