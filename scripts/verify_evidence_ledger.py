#!/usr/bin/env python3
"""Provenance, URL-grounding, temporal-validity, and source-conflict ledger verifier.

Checks that 100% of external URLs and DOIs cited in a research report (HTML, Markdown, or JSON)
are grounded in an immutable retrieval ledger (`evidence_ledger.json` or `.jsonl`), flags
recency laundering (published_date much newer than data_period), and checks Tier-1 conflicts.

Exit codes:
  0  All cited URLs/DOIs grounded and ledger metadata valid
  1  Ungrounded URL/DOI or invalid ledger entry
  2  Unresolved Tier-1 source conflict or stale data failure (under --max-age-years)
  4  Invalid CLI usage or file not found
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

URL_RX = re.compile(r"https?://[^\s\"'<>)\]]+")
DOI_RX = re.compile(r"\b(10\.\d{4,9}/[^\s\"'<>)\],;]+)", re.I)
YEAR_RX = re.compile(r"\b(19\d{2}|20\d{2})\b")


def _norm_url(u: str) -> str:
    return u.strip().rstrip(".,;:") .rstrip("/")


def _load_ledger(path: pathlib.Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    if path.suffix.lower() == ".jsonl":
        return [json.loads(ln) for ln in text.splitlines() if ln.strip()]
    data = json.loads(text)
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("sources"), list):
        return data["sources"]
    raise ValueError("Ledger must be a JSON array, {'sources': [...]}, or JSONL file.")


def _extract_year(val: Any) -> int | None:
    if not val:
        return None
    m = YEAR_RX.search(str(val))
    return int(m.group(1)) if m else None


def verify_ledger(
    ledger_path: pathlib.Path,
    report_paths: list[pathlib.Path],
    *,
    max_age_years: int | None = None,
    ref_year: int | None = None,
) -> dict[str, Any]:
    entries = _load_ledger(ledger_path)
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    ledger_urls: set[str] = set()
    ledger_dois: set[str] = set()
    conflict_groups: dict[str, list[str]] = {}
    cur_year = ref_year or dt.date.today().year

    for idx, entry in enumerate(entries, 1):
        if not isinstance(entry, dict):
            errors.append({"category": "grounding", "gate": "ledger_schema", "message": f"Entry #{idx} is not an object"})
            continue
        sid = str(entry.get("source_id") or entry.get("id") or f"entry-{idx}")
        url = entry.get("canonical_url") or entry.get("url")
        resolved = entry.get("final_resolved_url")
        doi = entry.get("doi")
        if url:
            ledger_urls.add(_norm_url(str(url)))
        if resolved:
            ledger_urls.add(_norm_url(str(resolved)))
        if doi:
            d_clean = str(doi).strip().lower().rstrip(".")
            ledger_dois.add(d_clean)
            ledger_urls.add(_norm_url(f"https://doi.org/{d_clean}"))
        if not url and not doi:
            errors.append({"category": "grounding", "gate": "ledger_missing_locator", "message": f"Ledger {sid}: missing canonical_url/url and doi"})

        # Temporal validity & recency-laundering check
        data_yr = _extract_year(entry.get("data_period"))
        pub_yr = _extract_year(entry.get("published_date"))
        if data_yr and pub_yr and (pub_yr - data_yr) >= 2:
            warnings.append(
                {
                    "category": "temporal",
                    "gate": "recency_laundering_risk",
                    "message": f"Ledger {sid}: published_date ({pub_yr}) is {pub_yr - data_yr}y newer than data_period ({data_yr}); cite underlying data_period in prose",
                }
            )
        if max_age_years is not None and data_yr and (cur_year - data_yr) > max_age_years and not entry.get("historical_baseline"):
            errors.append(
                {
                    "category": "temporal",
                    "gate": "stale_data_period",
                    "message": f"Ledger {sid}: data_period {data_yr} exceeds max_age_years={max_age_years} relative to {cur_year} (set historical_baseline=true if intentional)",
                }
            )

        # Track Tier-1 conflict groups
        cg = entry.get("conflict_group")
        if cg and int(entry.get("authority_tier", 2)) == 1:
            conflict_groups.setdefault(str(cg), []).append(sid)

    # Check report URLs & DOIs against ledger
    cited_urls: set[str] = set()
    cited_dois: set[str] = set()
    combined_report_text = []

    for rp in report_paths:
        txt = rp.read_text(encoding="utf-8")
        combined_report_text.append(txt)
        # Skip xmlns / w3c XML namespace boilerplate URLs in SVG tags
        for m in URL_RX.finditer(txt):
            u = _norm_url(m.group(0))
            if u in {"http://www.w3.org/2000/svg", "http://www.w3.org/1999/xlink", "http://www.w3.org/1999/xhtml"}:
                continue
            cited_urls.add(u)
            if u not in ledger_urls:
                errors.append(
                    {
                        "category": "grounding",
                        "gate": "ungrounded_url",
                        "message": f"{rp.name}: cited URL not found in evidence ledger: {u[:100]}",
                    }
                )
        for m in DOI_RX.finditer(txt):
            d = m.group(1).strip().lower().rstrip(".,;:")
            cited_dois.add(d)
            if d not in ledger_dois and _norm_url(f"https://doi.org/{d}") not in ledger_urls:
                errors.append(
                    {
                        "category": "grounding",
                        "gate": "ungrounded_doi",
                        "message": f"{rp.name}: cited DOI not found in evidence ledger: {d}",
                    }
                )

    # Check Tier-1 conflict groups are surfaced in report
    full_text = "\n".join(combined_report_text).lower()
    discrepancy_cue = re.compile(r"(?:discrepanc|conflict|differ|diverg|불일치|차이|상충|변동|vs\.?)", re.I)
    for cg, sids in conflict_groups.items():
        if len(sids) >= 2 and not discrepancy_cue.search(full_text):
            errors.append(
                {
                    "category": "temporal",
                    "gate": "unsurfaced_tier1_conflict",
                    "message": f"Conflict group '{cg}' has {len(sids)} Tier-1 sources ({sids}) but report lacks explicit discrepancy disclosure",
                }
            )

    cats = {e["category"] for e in errors}
    rc = 0 if not errors else (1 if "grounding" in cats else 2)
    return {
        "status": "PASS" if rc == 0 else "FAIL",
        "exit_code": rc,
        "ledger_entries": len(entries),
        "cited_urls_checked": len(cited_urls),
        "cited_dois_checked": len(cited_dois),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description=(
            "Verify 100% of report URLs/DOIs against an immutable evidence ledger, flag recency laundering, "
            "and check Tier-1 conflict disclosures. Exit codes: 0=pass, 1=ungrounded, 2=temporal/conflict, 4=missing."
        )
    )
    p.add_argument("--ledger", required=True, help="Path to evidence_ledger.json or .jsonl.")
    p.add_argument("reports", nargs="+", help="Report file(s) (.html, .md, .json) to audit against ledger.")
    p.add_argument("--max-age-years", type=int, help="Optional maximum allowed data_period age in years.")
    p.add_argument("--ref-year", type=int, help="Reference year for age calculations (default: current year).")
    p.add_argument("--json", action="store_true", help="Emit structured JSON to stdout.")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    lp = pathlib.Path(args.ledger)
    rps = [pathlib.Path(r) for r in args.reports]
    missing = [str(p) for p in [lp, *rps] if not p.exists()]
    if missing:
        payload = {"status": "ERROR", "exit_code": 4, "missing": missing}
        print(json.dumps(payload, indent=2) if args.json else f"[FAIL] Missing file(s): {missing}", file=sys.stderr)
        return 4

    res = verify_ledger(lp, rps, max_age_years=args.max_age_years, ref_year=args.ref_year)
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        for w in res["warnings"]:
            print(f"[WARN][{w['gate']}] {w['message']}", file=sys.stderr)
        for e in res["errors"]:
            print(f"[FAIL][{e['gate']}] {e['message']}", file=sys.stderr)
        if res["exit_code"] == 0:
            print(
                f"[PASS] Grounded {res['cited_urls_checked']} URL(s) and {res['cited_dois_checked']} DOI(s) "
                f"against {res['ledger_entries']} ledger record(s) ({res['warning_count']} warning(s))."
            )
    return int(res["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
