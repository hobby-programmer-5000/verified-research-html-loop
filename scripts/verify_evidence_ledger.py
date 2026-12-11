#!/usr/bin/env python3
"""Provenance, URL/DOI grounding, temporal-validity, source-conflict, and optional live link verifier.

Checks that 100% of external URLs and DOIs cited in a research report (HTML, Markdown, JSON, DOCX,
or optional PDF) are grounded in an immutable retrieval ledger (`evidence_ledger.json` or `.jsonl`),
flags recency laundering (`published_date - data_period >= 2y`), checks Tier-1 conflict disclosures,
and optionally performs cached live HTTP / Wayback Machine CDX / Crossref DOI checks (`--check-live`).

Ledger record extensions:
  verbatim_excerpts   list of body-text quotes (canonical); a single string `verbatim_excerpt` is also accepted.
  local_copy          path (relative to the ledger file) of the retrieved snapshot, with optional `sha256`.
  source_type         "local_probe" for evidence produced locally (a script's output): needs `local_path`
                      (relative to the ledger) instead of canonical_url/doi; `sha256` is checked when given.
  --check-excerpts    verifies every excerpt occurs in its local_copy / local_path, after whitespace
                      normalization, also with source-code comment markers (//, #, *) stripped per line.

Exit codes:
  0  All cited URLs/DOIs grounded (and live checks passed when --check-live enabled)
  1  Ungrounded URL/DOI, invalid ledger entry, or likely hallucinated/non-resolving live URL/DOI
  2  Unresolved Tier-1 source conflict or stale data failure (under --max-age-years)
  4  Invalid CLI usage or file not found
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from typing import Any, Callable

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

URL_RX = re.compile(r"https?://(?:[^\s\"'<>)\]]+|\([^\s\"'<>()]*\))+")
DOI_RX = re.compile(r"\b(10\.\d{4,9}/[^\s\"'<>)\],;]+)", re.I)
YEAR_RX = re.compile(r"\b(19\d{2}|20\d{2})\b")
REDIRECT_DOMAINS = (
    "vertexaisearch.cloud.google.com/grounding-api-redirect",
    "google.com/url?",
    "www.google.com/url?",
    "bing.com/ck/a",
)
VALID_TRACE_COMPLETENESS = frozenset({"full", "vendor_filtered", "unknown"})

XML_NS_BOILERPLATE = frozenset(
    {
        "http://www.w3.org/2000/svg",
        "http://www.w3.org/1999/xlink",
        "http://www.w3.org/1999/xhtml",
        "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    }
)


def _norm_url(u: str) -> str:
    s = u.strip().rstrip(".,;:")
    # Strip unbalanced trailing ')' from markdown links like [x](https://en.wikipedia.org/wiki/A_(B))
    while s.endswith(")") and s.count(")") > s.count("("):
        s = s[:-1]
    return s.rstrip("/")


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


def _excerpts(entry: dict[str, Any]) -> list[str]:
    """Body-text quotes of a ledger record: `verbatim_excerpts` (list) or the single-string `verbatim_excerpt`."""
    out: list[str] = []
    many = entry.get("verbatim_excerpts")
    if isinstance(many, list):
        out += [str(x).strip() for x in many if str(x).strip()]
    elif isinstance(many, str) and many.strip():
        out.append(many.strip())
    for key in ("verbatim_excerpt", "excerpt"):
        one = entry.get(key)
        if isinstance(one, str) and one.strip():
            out.append(one.strip())
    return out


_WS_RX = re.compile(r"\s+")
_COMMENT_RX = re.compile(r"(?m)^[ \t]*(?://+|#+|/?\*+/?)[ \t]?")


def _normalized_views(text: str) -> tuple[str, str]:
    """Whitespace-normalized text, and the same with leading comment markers stripped from each line."""
    return _WS_RX.sub(" ", text), _WS_RX.sub(" ", _COMMENT_RX.sub("", text))


def _sha256_file(path: pathlib.Path) -> str:
    import hashlib

    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _extract_year(val: Any) -> int | None:
    if not val:
        return None
    m = YEAR_RX.search(str(val))
    return int(m.group(1)) if m else None


def _extract_report_text_and_urls(rp: pathlib.Path, skipped_tools: set[str]) -> tuple[str, list[str], list[str]]:
    """Extract prose text, external URLs, and DOIs from HTML, MD, JSON, DOCX (stdlib), or PDF (optional)."""
    ext = rp.suffix.lower()
    urls: list[str] = []
    dois: list[str] = []
    if ext == ".docx":
        text_parts: list[str] = []
        with zipfile.ZipFile(rp) as zf:
            if "word/_rels/document.xml.rels" in zf.namelist():
                rels_root = ET.fromstring(zf.read("word/_rels/document.xml.rels"))
                for rel in rels_root:
                    target = rel.attrib.get("Target", "")
                    if target.startswith(("http://", "https://")):
                        urls.append(_norm_url(target))
            if "word/document.xml" in zf.namelist():
                doc_root = ET.fromstring(zf.read("word/document.xml"))
                for el in doc_root.iter():
                    if el.tag.endswith("}t") and el.text:
                        text_parts.append(el.text)
        txt = " ".join(text_parts)
    elif ext == ".pdf":
        if importlib.util.find_spec("pypdf") or importlib.util.find_spec("PyPDF2"):
            mod_name = "pypdf" if importlib.util.find_spec("pypdf") else "PyPDF2"
            mod = __import__(mod_name)
            reader = mod.PdfReader(str(rp))
            pages_txt = []
            for pg in reader.pages:
                pages_txt.append(pg.extract_text() or "")
                annots = pg.get("/Annots") or []
                for annot_ref in annots:
                    try:
                        annot = annot_ref.get_object()
                        action = annot.get("/A") or {}
                        uri = action.get("/URI")
                        if uri and str(uri).startswith(("http://", "https://")):
                            urls.append(_norm_url(str(uri)))
                    except Exception:
                        pass
            txt = "\n".join(pages_txt)
        else:
            skipped_tools.add("pypdf/PyPDF2")
            txt = ""
    else:
        txt = rp.read_text(encoding="utf-8")

    for m in URL_RX.finditer(txt):
        u = _norm_url(m.group(0))
        if u not in XML_NS_BOILERPLATE and not u.startswith("http://schemas.openxmlformats.org/"):
            urls.append(u)
    for m in DOI_RX.finditer(txt):
        dois.append(m.group(1).strip().lower().rstrip(".,;:"))
    return txt, sorted(set(urls)), sorted(set(dois))


# ---------------------------------------------------------------------------
# Optional Live URL / Wayback Machine CDX / Crossref DOI Verifier (stdlib)
# ---------------------------------------------------------------------------

FetcherFn = Callable[[str, str, float, dict[str, str]], tuple[int, str, bytes]]


def _default_http_fetch(url: str, method: str, timeout: float, headers: dict[str, str]) -> tuple[int, str, bytes]:
    req = urllib.request.Request(url, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(65536) if method == "GET" else b""
            return int(resp.status), str(resp.geturl()), body
    except urllib.error.HTTPError as exc:
        return int(exc.code), str(exc.geturl() or url), b""
    except Exception:
        return 0, url, b""


BOT_BLOCK_STATUSES = frozenset({401, 403, 429})
_GITHUB_BLOB_RX = re.compile(r"^https://github\.com/([^/]+)/([^/]+)/blob/(.+)$")


def _github_raw_url(url: str) -> str | None:
    """github.com/<owner>/<repo>/blob/<ref>/<path> -> raw.githubusercontent.com/<owner>/<repo>/<ref>/<path>."""
    m = _GITHUB_BLOB_RX.match(url.split("#", 1)[0])
    return f"https://raw.githubusercontent.com/{m.group(1)}/{m.group(2)}/{m.group(3)}" if m else None


def _live_check_url(
    url: str,
    *,
    timeout: float,
    check_wayback: bool,
    cache: dict[str, Any],
    fetcher: FetcherFn,
) -> dict[str, Any]:
    cache_key = f"url:{url}"
    if cache_key in cache:
        return dict(cache[cache_key])

    headers = {"User-Agent": "verified-research-html-loop/2.1 (+https://agentskills.io)"}
    status, final_url, _ = fetcher(url, "HEAD", timeout, headers)
    if status in {0, 403, 405, 501}:
        g_headers = {**headers, "Range": "bytes=0-1023"}
        status, final_url, _ = fetcher(url, "GET", timeout, g_headers)

    result: dict[str, Any] = {"url": url, "http_status": status, "final_url": final_url, "classification": "ok"}
    # A redirect from https to plain http is worth a warning even when the page loads.
    if url.lower().startswith("https://") and str(final_url).lower().startswith("http://"):
        result["downgraded_to_http"] = True
    if 200 <= status < 400:
        result["classification"] = "ok"
    elif status in BOT_BLOCK_STATUSES:
        # The site refused an automated client; that says nothing about whether the page exists.
        result["classification"] = "bot_blocked"
        raw = _github_raw_url(url)
        if raw:
            r_status, _, _ = fetcher(raw, "GET", timeout, {**headers, "Range": "bytes=0-1023"})
            result["raw_fallback_url"] = raw
            result["raw_fallback_status"] = r_status
            if 200 <= r_status < 400:
                result["classification"] = "ok_via_raw"
    elif status in {404, 410}:
        archived = False
        wayback_answered = False
        if check_wayback:
            cdx_url = (
                "https://web.archive.org/cdx/search/cdx?url="
                + urllib.parse.quote(url, safe="")
                + "&output=json&limit=1&fl=timestamp,statuscode"
            )
            c_status, _, c_body = fetcher(cdx_url, "GET", timeout, headers)
            if c_status == 200 and c_body:
                try:
                    rows = json.loads(c_body.decode("utf-8", errors="replace"))
                    if isinstance(rows, list):
                        wayback_answered = True
                        if len(rows) >= 2:
                            archived = True
                            result["wayback_timestamp"] = rows[1][0]
                except Exception:
                    pass
            result["wayback_status"] = c_status
        if archived:
            result["classification"] = "link_rot"
        elif check_wayback and not wayback_answered:
            # Wayback timed out or failed: the URL may or may not have existed. Unverified, not "hallucinated".
            result["classification"] = "dead_wayback_unverified"
        else:
            result["classification"] = "likely_hallucinated_url"
    elif status == 0:
        result["classification"] = "unreachable"
    else:
        result["classification"] = "http_error"

    cache[cache_key] = result
    return result


def _live_check_doi(
    doi: str,
    *,
    timeout: float,
    mailto: str | None,
    cache: dict[str, Any],
    fetcher: FetcherFn,
) -> dict[str, Any]:
    cache_key = f"doi:{doi}"
    if cache_key in cache:
        return dict(cache[cache_key])

    ua = "verified-research-html-loop/2.1"
    if mailto:
        ua += f" (mailto:{mailto})"
    api_url = f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='')}"
    status, _, body = fetcher(api_url, "GET", timeout, {"User-Agent": ua})
    result: dict[str, Any] = {"doi": doi, "http_status": status, "classification": "ok" if status == 200 else "doi_not_found"}
    if status == 200 and body:
        try:
            msg = json.loads(body.decode("utf-8", errors="replace")).get("message", {})
            titles = msg.get("title") or []
            if titles:
                result["title"] = str(titles[0])[:160]
        except Exception:
            pass
    cache[cache_key] = result
    return result


def verify_ledger(
    ledger_path: pathlib.Path,
    report_paths: list[pathlib.Path],
    *,
    max_age_years: int | None = None,
    ref_year: int | None = None,
    strict_provenance: bool = False,
    check_excerpts: bool = False,
    check_live: bool = False,
    check_wayback: bool = True,
    live_timeout: float = 6.0,
    crossref_mailto: str | None = None,
    cache_path: pathlib.Path | None = None,
    http_fetcher: FetcherFn | None = None,
) -> dict[str, Any]:
    entries = _load_ledger(ledger_path)
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    skipped_tools: set[str] = set()

    ledger_urls: set[str] = set()
    # Normalized URL -> URL as written in the ledger: matching ignores a trailing slash, but the live check must
    # request the exact URL (some servers redirect the slash-less form, e.g. https -> http).
    ledger_url_as_written: dict[str, str] = {}
    ledger_dois: set[str] = set()
    excerpt_summary = {"enabled": check_excerpts, "records_checked": 0, "excerpts_checked": 0, "excerpts_not_found": 0}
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
            u_norm = _norm_url(str(url))
            ledger_urls.add(u_norm)
            ledger_url_as_written.setdefault(u_norm, str(url).strip())
            if any(rd in u_norm.lower() for rd in REDIRECT_DOMAINS):
                errors.append(
                    {
                        "category": "grounding",
                        "gate": "ledger_redirect_url",
                        "message": f"Ledger {sid}: unresolved search-proxy redirect URL stored in ledger: {u_norm[:100]}",
                    }
                )
        if resolved:
            r_norm = _norm_url(str(resolved))
            ledger_urls.add(r_norm)
            ledger_url_as_written.setdefault(r_norm, str(resolved).strip())
            if any(rd in r_norm.lower() for rd in REDIRECT_DOMAINS):
                errors.append(
                    {
                        "category": "grounding",
                        "gate": "ledger_redirect_url",
                        "message": f"Ledger {sid}: unresolved search-proxy redirect in final_resolved_url: {r_norm[:100]}",
                    }
                )
        if doi:
            d_clean = str(doi).strip().lower().rstrip(".")
            ledger_dois.add(d_clean)
            ledger_urls.add(_norm_url(f"https://doi.org/{d_clean}"))
        is_probe = str(entry.get("source_type", "")).strip().lower() == "local_probe"
        snapshot_rel = entry.get("local_path") if is_probe else entry.get("local_copy")
        snapshot = (ledger_path.parent / str(snapshot_rel)) if snapshot_rel else None
        if is_probe:
            if not snapshot_rel:
                errors.append({"category": "grounding", "gate": "local_probe_missing_path", "message": f"Ledger {sid}: source_type=local_probe needs local_path"})
            elif not snapshot.is_file():
                errors.append({"category": "grounding", "gate": "local_probe_missing_file", "message": f"Ledger {sid}: local_path not found: {snapshot_rel}"})
                snapshot = None
        elif not url and not doi:
            errors.append({"category": "grounding", "gate": "ledger_missing_locator", "message": f"Ledger {sid}: missing canonical_url/url and doi"})
        if snapshot is not None and snapshot_rel and not is_probe and not snapshot.is_file():
            errors.append({"category": "grounding", "gate": "local_copy_missing_file", "message": f"Ledger {sid}: local_copy not found: {snapshot_rel}"})
            snapshot = None
        if snapshot is not None and entry.get("sha256"):
            actual = _sha256_file(snapshot)
            if actual != str(entry["sha256"]).strip().lower():
                errors.append(
                    {
                        "category": "grounding",
                        "gate": "snapshot_hash_mismatch",
                        "message": f"Ledger {sid}: sha256 of {snapshot_rel} is {actual[:16]}..., ledger says {str(entry['sha256'])[:16]}...",
                    }
                )
        if check_excerpts:
            quotes = _excerpts(entry)
            if quotes and snapshot is None:
                warnings.append(
                    {
                        "category": "grounding",
                        "gate": "excerpt_unverifiable",
                        "message": f"Ledger {sid}: {len(quotes)} excerpt(s) but no local_copy/local_path to check them against",
                    }
                )
            elif quotes:
                excerpt_summary["records_checked"] += 1
                views = _normalized_views(snapshot.read_text(encoding="utf-8", errors="replace"))
                for q in quotes:
                    excerpt_summary["excerpts_checked"] += 1
                    nq = _WS_RX.sub(" ", q).strip()
                    if not any(nq in v for v in views):
                        excerpt_summary["excerpts_not_found"] += 1
                        errors.append(
                            {
                                "category": "grounding",
                                "gate": "excerpt_not_in_source",
                                "message": f"Ledger {sid}: excerpt not found verbatim in {snapshot_rel}: {nq[:90]!r}",
                            }
                        )

        data_yr = _extract_year(entry.get("data_period"))
        pub_yr = _extract_year(entry.get("published_date"))
        claim_yr = _extract_year(entry.get("claim_date"))
        if data_yr and pub_yr and (pub_yr - data_yr) >= 2:
            warnings.append(
                {
                    "category": "temporal",
                    "gate": "recency_laundering_risk",
                    "message": f"Ledger {sid}: published_date ({pub_yr}) is {pub_yr - data_yr}y newer than data_period ({data_yr}); cite underlying data_period in prose",
                }
            )
        if claim_yr and pub_yr and pub_yr > claim_yr:
            warnings.append(
                {
                    "category": "temporal",
                    "gate": "evidence_postdates_claim",
                    "message": f"Ledger {sid}: evidence published_date ({pub_yr}) postdates claim_date ({claim_yr}); verify temporal validity",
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

        # Gate A1–A5 literature provenance checks (arXiv:2508.00838, 2405.02228, 2406.19415)
        tc = entry.get("trace_completeness")
        if tc is not None:
            tc_s = str(tc).strip().lower()
            if tc_s not in VALID_TRACE_COMPLETENESS:
                warnings.append(
                    {
                        "category": "grounding",
                        "gate": "invalid_trace_completeness",
                        "message": f"Ledger {sid}: trace_completeness={tc!r} not in {sorted(VALID_TRACE_COMPLETENESS)}",
                    }
                )
            elif tc_s == "vendor_filtered":
                warnings.append(
                    {
                        "category": "grounding",
                        "gate": "vendor_filtered_trace",
                        "message": f"Ledger {sid}: retrieval trace is vendor_filtered; verify coverage against full primary text",
                    }
                )
        excerpt = " ".join(_excerpts(entry))
        if str(entry.get("excerpt_scope", "")).strip().lower() == "metadata_only":
            warnings.append(
                {
                    "category": "grounding",
                    "gate": "metadata_only_citation",
                    "message": f"Ledger {sid}: metadata-only citation must be downgraded to PARTIALLY_SUPPORTED until body text is verified",
                }
            )
        elif strict_provenance and not excerpt:
            warnings.append(
                {
                    "category": "grounding",
                    "gate": "missing_verbatim_excerpt",
                    "message": f"Ledger {sid}: missing body-text verbatim_excerpts under --strict-provenance",
                }
            )
        if str(entry.get("evidence_language", "")).strip().lower() == "translated" and not entry.get("native_verified"):
            warnings.append(
                {
                    "category": "grounding",
                    "gate": "translated_evidence_unverified",
                    "message": f"Ledger {sid}: translated low-resource evidence without native_verified=true should not be promoted to ENTAILED",
                }
            )

        cg = entry.get("conflict_group")
        if cg and int(entry.get("authority_tier", 2)) == 1:
            conflict_groups.setdefault(str(cg), []).append(sid)

    cited_urls: set[str] = set()
    cited_dois: set[str] = set()
    combined_report_text: list[str] = []

    for rp in report_paths:
        txt, r_urls, r_dois = _extract_report_text_and_urls(rp, skipped_tools)
        combined_report_text.append(txt)
        for u in r_urls:
            cited_urls.add(u)
            if u not in ledger_urls:
                errors.append(
                    {
                        "category": "grounding",
                        "gate": "ungrounded_url",
                        "message": f"{rp.name}: cited URL not found in evidence ledger: {u[:100]}",
                    }
                )
        for d in r_dois:
            cited_dois.add(d)
            if d not in ledger_dois and _norm_url(f"https://doi.org/{d}") not in ledger_urls:
                errors.append(
                    {
                        "category": "grounding",
                        "gate": "ungrounded_doi",
                        "message": f"{rp.name}: cited DOI not found in evidence ledger: {d}",
                    }
                )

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

    live_summary: dict[str, Any] = {"enabled": check_live, "urls_checked": 0, "dois_checked": 0}
    if check_live:
        fetcher = http_fetcher or _default_http_fetch
        cache: dict[str, Any] = {}
        if cache_path and cache_path.exists():
            try:
                cache = json.loads(cache_path.read_text(encoding="utf-8"))
            except Exception:
                cache = {}
        for u in sorted(cited_urls):
            if u.startswith("https://doi.org/"):
                continue
            res_u = _live_check_url(ledger_url_as_written.get(u, u), timeout=live_timeout, check_wayback=check_wayback, cache=cache, fetcher=fetcher)
            live_summary["urls_checked"] += 1
            cls = res_u["classification"]
            if cls == "likely_hallucinated_url":
                errors.append(
                    {
                        "category": "grounding",
                        "gate": "live_url_hallucinated_or_404",
                        "message": f"Live URL returned HTTP {res_u['http_status']} with no Wayback archive record: {u[:100]}",
                    }
                )
            elif cls == "link_rot":
                warnings.append(
                    {
                        "category": "grounding",
                        "gate": "live_url_link_rot",
                        "message": f"Live URL returned HTTP {res_u['http_status']} but Wayback archive exists ({res_u.get('wayback_timestamp')}): {u[:100]}",
                    }
                )
            elif cls == "dead_wayback_unverified":
                warnings.append(
                    {
                        "category": "grounding",
                        "gate": "live_url_dead_wayback_unverified",
                        "message": f"Live URL returned HTTP {res_u['http_status']} and Wayback could not be reached "
                                   f"(status={res_u.get('wayback_status')}): existence UNVERIFIED, re-check later: {u[:100]}",
                    }
                )
            elif cls == "bot_blocked":
                warnings.append(
                    {
                        "category": "grounding",
                        "gate": "live_url_bot_blocked",
                        "message": f"Site refused the automated check (HTTP {res_u['http_status']})"
                                   + (f"; raw copy also failed (status={res_u.get('raw_fallback_status')})" if res_u.get("raw_fallback_url") else "")
                                   + f": existence UNVERIFIED, not evidence of a dead link: {u[:100]}",
                    }
                )
            elif cls == "ok_via_raw":
                warnings.append(
                    {
                        "category": "grounding",
                        "gate": "live_url_bot_blocked_raw_ok",
                        "message": f"github.com blocked the page (HTTP {res_u['http_status']}) but the raw copy loads "
                                   f"({res_u.get('raw_fallback_url', '')[:100]}): {u[:100]}",
                    }
                )
            elif cls in {"unreachable", "http_error"}:
                warnings.append(
                    {
                        "category": "grounding",
                        "gate": f"live_url_{cls}",
                        "message": f"Live URL check returned status={res_u['http_status']}: {u[:100]}",
                    }
                )
            if res_u.get("downgraded_to_http"):
                warnings.append(
                    {
                        "category": "grounding",
                        "gate": "live_url_https_downgrade",
                        "message": f"https URL redirected to plain http ({str(res_u.get('final_url'))[:100]}); "
                                   f"cite a URL that stays on https: {u[:100]}",
                    }
                )
        for d in sorted(cited_dois):
            res_d = _live_check_doi(d, timeout=live_timeout, mailto=crossref_mailto, cache=cache, fetcher=fetcher)
            live_summary["dois_checked"] += 1
            if res_d["classification"] != "ok":
                errors.append(
                    {
                        "category": "grounding",
                        "gate": "live_doi_not_found",
                        "message": f"Crossref API returned HTTP {res_d['http_status']} for DOI: {d}",
                    }
                )
        if cache_path:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(cache, indent=2, ensure_ascii=False), encoding="utf-8")

    cats = {e["category"] for e in errors}
    rc = 0 if not errors else (1 if "grounding" in cats else 2)
    return {
        "status": "PASS" if rc == 0 else "FAIL",
        "exit_code": rc,
        "ledger_entries": len(entries),
        "cited_urls_checked": len(cited_urls),
        "cited_dois_checked": len(cited_dois),
        "live_check": live_summary,
        "excerpt_check": excerpt_summary,
        "skipped_tools": sorted(skipped_tools),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description=(
            "Verify 100% of report URLs/DOIs (HTML/MD/JSON/DOCX/PDF) against an immutable evidence ledger, "
            "flag recency laundering & Tier-1 conflicts, and optionally run cached live HTTP/Wayback/Crossref checks. "
            "Exit codes: 0=pass, 1=ungrounded/live-404, 2=temporal/conflict, 4=missing file."
        )
    )
    p.add_argument("--ledger", required=True, help="Path to evidence_ledger.json or .jsonl.")
    p.add_argument("reports", nargs="+", help="Report file(s) (.html, .md, .json, .docx, .pdf).")
    p.add_argument("--max-age-years", type=int, help="Optional maximum allowed data_period age in years.")
    p.add_argument("--ref-year", type=int, help="Reference year for age calculations (default: current year).")
    p.add_argument("--strict-provenance", action="store_true", help="Warn on ledger entries missing body-text verbatim_excerpts.")
    p.add_argument(
        "--check-excerpts", action="store_true",
        help="Verify each excerpt occurs verbatim (whitespace/comment-marker normalized) in the record's local_copy or local_path.",
    )
    p.add_argument("--check-live", action="store_true", help="Enable live HTTP/Wayback/Crossref verification (opt-in).")
    p.add_argument("--no-wayback", action="store_true", help="Skip Wayback Machine CDX lookup on 404/410 during --check-live.")
    p.add_argument("--timeout", type=float, default=6.0, help="Per-request live HTTP timeout in seconds (default: 6).")
    p.add_argument("--cache-file", help="Optional JSON cache file to avoid repeat live HTTP/Crossref requests.")
    p.add_argument("--crossref-mailto", help="Optional contact identifier for Crossref polite pool User-Agent.")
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

    res = verify_ledger(
        lp,
        rps,
        max_age_years=args.max_age_years,
        ref_year=args.ref_year,
        strict_provenance=args.strict_provenance,
        check_excerpts=args.check_excerpts,
        check_live=args.check_live,
        check_wayback=not args.no_wayback,
        live_timeout=args.timeout,
        crossref_mailto=args.crossref_mailto,
        cache_path=pathlib.Path(args.cache_file) if args.cache_file else None,
    )
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        for w in res["warnings"]:
            print(f"[WARN][{w['gate']}] {w['message']}", file=sys.stderr)
        for e in res["errors"]:
            print(f"[FAIL][{e['gate']}] {e['message']}", file=sys.stderr)
        if res["exit_code"] == 0:
            live_note = (
                f", live={res['live_check']['urls_checked']} URLs/{res['live_check']['dois_checked']} DOIs"
                if res["live_check"]["enabled"]
                else ""
            )
            ex = res["excerpt_check"]
            excerpt_note = (
                f", excerpts={ex['excerpts_checked']} verified in {ex['records_checked']} local cop(ies)"
                if ex["enabled"]
                else ""
            )
            print(
                f"[PASS] Grounded {res['cited_urls_checked']} URL(s) and {res['cited_dois_checked']} DOI(s) "
                f"against {res['ledger_entries']} ledger record(s){live_note}{excerpt_note} ({res['warning_count']} warning(s))."
            )
    return int(res["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
