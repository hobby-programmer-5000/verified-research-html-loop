"""Merge the per-repo research outputs into the stage-1 hand-off: evidence_ledger.json, spec.md and brief.md."""
from __future__ import annotations

import json
import pathlib
from collections import Counter

R = pathlib.Path(__file__).resolve().parents[1] / "loop" / "01-research"
REPOS = {"sbx": "sandbox-build-verify-loop", "perf": "perf-debug-engineering", "vrh": "verified-research-html-loop"}
FIX_LABELS = ("CONTRADICTED", "UNSUPPORTED", "PARTIALLY_SUPPORTED")


def load(name: str):
    return json.loads((R / name).read_text(encoding="utf-8"))


def one_line(s) -> str:
    return " ".join(str(s or "").split()).replace("|", "\\|")


def main() -> None:
    sources, spec, brief = [], [], []
    totals = Counter()
    spec.append("# Skill audit 2026-12: acceptance criteria for the build stage\n")
    spec.append("Every criterion comes from a finding in this folder. Bug criteria (`AC-<bug_id>`) rest on a repro "
                "under `probes/bugs_<repo>/`: the build re-runs the repro first, and a finding that does not "
                "reproduce is recorded as `NOT_REPRODUCED` and skipped. Each fixed bug gets a regression test in the "
                "repo's own suite that fails before the fix. Doc criteria (`AC-<repo>-<claim_id>`) rest on the "
                "verdicts and their verbatim ledger excerpts: the doc text is changed to what the evidence supports, "
                "or removed. `UNVERIFIED` claims are listed, not changed (user decision: mark them in the report).\n")
    spec.append("User decisions for the build: fix all bugs (low included); loop_guard checks test files created "
                "after `init` with the same AST bypass checks and locks them from the next record; a previously "
                "passing check missing from a record is a regression and an empty record is refused.\n")
    brief.append("# Skill audit 2026-12: research brief\n")
    brief.append("| Repo | Claims checked | Entailed | Partial | Contradicted | Unsupported | Unverified | Bugs (high/med/low) |")
    brief.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |")
    for short, repo in REPOS.items():
        sources += load(f"ledger_{short}.json")["sources"]
        verdicts = load(f"verdicts_{short}.json")
        claims = {c["claim_id"]: c for c in load(f"claims_{short}.json")}
        bugs = load(f"bugs_{short}.json")
        lab = Counter(v["label"] for v in verdicts)
        sev = Counter(b["severity"] for b in bugs)
        totals.update(lab)
        totals["bugs"] += len(bugs)
        brief.append(f"| `{repo}` | {len(verdicts)} | {lab['ENTAILED']} | {lab['PARTIALLY_SUPPORTED']} | "
                     f"{lab['CONTRADICTED']} | {lab['UNSUPPORTED']} | {lab['UNVERIFIED']} | "
                     f"{len(bugs)} ({sev['high']}/{sev['medium']}/{sev['low']}) |")
        spec.append(f"\n## `{repo}`\n\n### Bugs\n")
        spec.append("| AC | Where | Sev | Defect | Expected after the fix | Repro |")
        spec.append("| :--- | :--- | :-: | :--- | :--- | :--- |")
        for b in bugs:
            spec.append(f"| AC-{b['bug_id']} | `{b['file']}:{b['line']}` | {b['severity']} | {one_line(b['summary'])} "
                        f"| {one_line(b['expected'])} | `{b['repro']}` |")
        spec.append("\n### Doc claims to correct\n")
        spec.append("| AC | Where | Label | Doc says | Correction the evidence supports | Sources |")
        spec.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for v in verdicts:
            if v["label"] not in FIX_LABELS:
                continue
            c = claims.get(v["claim_id"], {})
            spec.append(f"| AC-{short}-{v['claim_id']} | `{c.get('file')}:{c.get('line')}` | {v['label']} | "
                        f"{one_line(c.get('text'))[:300]} | {one_line(v.get('suggested_fix'))} ({one_line(v.get('note'))}) "
                        f"| {', '.join(v.get('source_ids') or [])} |")
        unver = [v for v in verdicts if v["label"] == "UNVERIFIED"]
        if unver:
            spec.append("\n### Unverified (reported, doc unchanged)\n")
            for v in unver:
                c = claims.get(v["claim_id"], {})
                spec.append(f"- `{v['claim_id']}` `{c.get('file')}:{c.get('line')}`: {one_line(c.get('text'))[:200]} "
                            f"— {one_line(v.get('note'))}")
    brief.append("")
    brief.append(f"Totals: {sum(totals[k] for k in ('ENTAILED', 'PARTIALLY_SUPPORTED', 'CONTRADICTED', 'UNSUPPORTED', 'UNVERIFIED'))} "
                 f"claims, {totals['bugs']} bugs. Every cited arXiv ID resolved to a real paper on the cited topic. "
                 "Every quote in `evidence_ledger.json` is checked against a saved copy (`--check-excerpts`).\n")
    brief.append("Corpus-level counts (\"60 papers / 204 quotes\", \"59 papers\") and measured results without "
                 "artifacts (\"~1.59x\", routing 18/18 and 24/24) could not be checked: the corpora and "
                 "evaluation sets are not in the repositories. They stay `UNVERIFIED` in the final report.\n")
    brief.append("Method: one fresh-context agent per repo checked the doc claims against the papers and specs it "
                 "fetched (copies under `sources/`, git-ignored); one more agent per repo looked for bugs and kept "
                 "a repro for each; a sampled mutation sweep with extended operators marks untested code "
                 "(`probes/mutation/`). Criteria for the build are in `spec.md`.\n")
    (R / "evidence_ledger.json").write_text(json.dumps({"ledger_version": 1, "topic": "skill audit 2026-12",
                                                         "sources": sources, "conflicts": []},
                                                        ensure_ascii=False, indent=1), encoding="utf-8")
    (R / "spec.md").write_text("\n".join(spec) + "\n", encoding="utf-8")
    (R / "brief.md").write_text("\n".join(brief) + "\n", encoding="utf-8")
    print(f"ledger {len(sources)} sources; spec and brief written; totals {dict(totals)}")


if __name__ == "__main__":
    main()
