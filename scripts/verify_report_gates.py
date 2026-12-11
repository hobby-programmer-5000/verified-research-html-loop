#!/usr/bin/env python3
"""Multi-format research quality gate (Markdown, HTML, JSON):
  - Deterministic Decimal table arithmetic verification (Total/Sum rows & % composition sums)
  - Format-specific structural & citation integrity (Markdown headings/tables/anchors, strict JSON)
  - Multilingual (EN / KO / JA / ZH) density-based AI-slop & weasel-word audit with calibrated-uncertainty whitelist
  - Invisible Unicode, search-redirect URL, unencoded DOI, placeholder & optional --no-pii hygiene checks

Zero-dependency Python 3.10+ stdlib implementation.

Exit codes:
  0  All gates passed
  1  Format, citation, link, redirect, or PII failure
  2  Deterministic arithmetic / table sum failure
  3  AI-slop / unanchored-weasel density threshold exceeded (with --strict-slop)
  4  Invalid CLI usage, file not found, or text file not decodable as UTF-8
"""
from __future__ import annotations

import argparse
from decimal import Decimal, InvalidOperation
import html as html_lib
import html.parser
import importlib.util
import json
import pathlib
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

INVISIBLE_UNICODE_RX = re.compile(r"[\u200B-\u200D\u2060\u00AD\u202A-\u202E\u2066-\u2069]")
PLACEHOLDER_RX = re.compile(r"(?:\[\s*citation\s+needed\s*\]|\bTODO\b|\bTBD\b|__[A-Z0-9_]{3,}__)", re.I)
REDIRECT_DOMAINS = (
    "vertexaisearch.cloud.google.com/grounding-api-redirect",
    "google.com/url?",
    "www.google.com/url?",
    "bing.com/ck/a",
)
PII_PATTERNS = [
    ("personal_email", re.compile(r"[A-Za-z0-9._%+-]+@(?:gmail|naver|daum|kakao|yahoo|hotmail|outlook)\.com\b", re.I)),
    ("local_user_path", re.compile(r"(?:[A-Za-z]:[/\\]{1,2}Users[/\\]{1,2}|/Users/[A-Za-z0-9._-]+/)", re.I)),
    ("uuid_leak", re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)),
]

# Calibrated uncertainty / grounded evidence anchors (exempts sentence from vague-hedge penalty)
EVIDENCE_ANCHOR_RX = re.compile(
    r"(?:\d+(?:\.\d+)?\s*(?:%|pp|x|×|ms|s|GB|MB|USD|\$|€|₩|원|건|명|년)|"
    r"±|\[\d+\]|https?://|\((?:19|20)\d{2}\)|not yet published|unverified|확인할 수 없|미공개|출처 미상)",
    re.I,
)

# Multilingual structural & lexical AI-slop detectors (density-scored, never brittle 1-hit blacklists)
EN_SLOP_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("en_neg_parallel", re.compile(r"\bnot (?:only|just|merely|simply)\b[^.?!\n]{1,90}(?:,\s*|\s*—\s*)(?:but|rather|instead)\b", re.I)),
    ("en_double_hedge", re.compile(r"\b(?:may potentially|could possibly|might be able to|arguably tends to|somewhat relatively)\b", re.I)),
    ("en_cliche_lexicon", re.compile(r"\b(?:delve into|rich tapestry|stands as a testament|pivotal role|ever-evolving landscape|game-changer|unlock the full potential)\b", re.I)),
    ("en_compulsive_recap", re.compile(r"^(?:In conclusion|In summary|Ultimately|Overall|To sum up),\s", re.M | re.I)),
]
EN_WEASEL_RX = re.compile(
    r"\b(?:studies show|experts say|experts widely believe|industry reports indicate|many analysts|observers note|significantly|dramatically|exponentially)\b",
    re.I,
)

KO_SLOP_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("ko_neg_parallel", re.compile(r"뿐만\s*아니라")),
    ("ko_translationese", re.compile(r"(?:에\s*대하여|라고\s*볼\s*수\s*있습니다|중요한\s*역할을\s*(?:합니다|수행합니다)|다양한\s*측면에서|주목할\s*만합니다|심층적으로)")),
    ("ko_compulsive_recap", re.compile(r"(?:^|\n)\s*(?:결론적으로|종합해\s*보면|요약하자면)")),
]
KO_WEASEL_RX = re.compile(r"(?:많은\s*전문가들은|업계\s*관계자들은|상당히|대폭|획기적으로|급격히)")

JA_SLOP_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("ja_ai_cadence", re.compile(r"(?:重要な役割を果た|多角的な観点から|結論として|だけでなく、[^。\n]{1,40}も)")),
]
ZH_SLOP_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("zh_ai_cadence", re.compile(r"(?:不仅如此|发挥着重要作用|综上所述|值得注意的是|业内人士指出)")),
]


# ---------------------------------------------------------------------------
# 1. Table Extraction & Deterministic Decimal Arithmetic Gate
# ---------------------------------------------------------------------------

TOTAL_ROW_RX = re.compile(r"^(?:total|sum|overall\s+total|grand\s+total|합계|총계|合計|总计)\b", re.I)
SUBTOTAL_ROW_RX = re.compile(r"^(?:sub-?\s?total|소계|小計|小计)\b", re.I)
# Optional currency prefix, the number, then an optional unit suffix (%, %p, pp, USD, kg, 원, 명, 건, ...).
NUM_CELL_RX = re.compile(
    r"^[\$€£¥₩]?\s*([-+]?\d{1,3}(?:,\d{3})*(?:\.\d+)?|[-+]?\d+(?:\.\d+)?)\s*(%p|%|[A-Za-z]{1,4}|[\uAC00-\uD7A3]{1,2})?$"
)
_MD_EMPHASIS_RX = re.compile(r"^(\*\*|__|\*|_|~~|`)(.+)\1$", re.S)


def _strip_md_inline(cell: str) -> str:
    """Remove Markdown emphasis/inline-code wrappers: '**Total**' -> 'Total', '`150`' -> '150'."""
    s = cell.strip()
    while True:
        m = _MD_EMPHASIS_RX.match(s)
        if not m or not m.group(2).strip():
            return s
        s = m.group(2).strip()


class _Cell:
    """A parsed numeric table cell."""

    __slots__ = ("value", "is_pct", "places", "unit", "approx", "paren")

    def __init__(self, value: Decimal, is_pct: bool, places: int, unit: str, approx: bool, paren: bool = False) -> None:
        self.value, self.is_pct, self.places, self.unit, self.approx = value, is_pct, places, unit, approx
        self.paren = paren  # written as '(n)': an accounting negative or a footnote-style number


def _parse_cell(cell: str) -> _Cell | None:
    """Parse '1,234', '12.5%', '1,000원', '10 USD', '(20)' (accounting negative), '≈ 3,580' (approximate)."""
    s = _strip_md_inline(cell).replace("\u2212", "-")
    approx = False
    if s[:1] in {"≈", "~"}:
        approx, s = True, s[1:].strip()
    negative = False
    if len(s) > 2 and s[0] == "(" and s[-1] == ")":
        negative, s = True, s[1:-1].strip()
    if not s or s in {"-", "—", "N/A", "n/a"}:
        return None
    m = NUM_CELL_RX.match(s)
    if not m:
        return None
    raw_num = m.group(1).replace(",", "")
    unit = m.group(2) or ""
    is_pct = unit == "%"
    dec_places = len(raw_num.split(".")[1]) if "." in raw_num else 0
    try:
        value = Decimal(raw_num)
    except InvalidOperation:
        return None
    if negative:
        if value < 0:
            return None
        value = -value
    return _Cell(value, is_pct, dec_places, "" if is_pct else unit.lower(), approx, negative)


def _sum_check(cells: list[_Cell], total: _Cell) -> tuple[bool, Decimal, Decimal, Decimal]:
    """(total fits the sum?, reported, computed, tolerance) for one reading of a column."""
    computed = sum((c.value for c in cells), Decimal("0"))
    exact = not total.is_pct and not total.approx and total.places == 0 and all(c.places == 0 for c in cells)
    if exact:
        # Whole-number counts/amounts are exact: no rounding slack (mark a rounded total with '≈').
        tol = Decimal("0")
    else:
        # Each shown value may be rounded by half a unit in its last place.
        ulps = sum((Decimal("10") ** (-c.places) for c in cells), Decimal("0"))
        tol = Decimal("0.5") * (ulps + Decimal("10") ** (-total.places))
    return abs(total.value - computed) <= tol, total.value, computed, tol


def _unsigned(c: _Cell) -> _Cell:
    return _Cell(abs(c.value), c.is_pct, c.places, c.unit, c.approx) if c.paren else c


def _parse_decimal_cell(cell: str) -> tuple[Decimal, bool, int] | None:
    """Return (value, is_percent, decimal_places) or None if non-numeric (backward-compatible helper)."""
    c = _parse_cell(cell)
    return None if c is None else (c.value, c.is_pct, c.places)


def _row_kind(row: list[str]) -> str:
    """'subtotal', 'total' or '' for a table row, judged by its first cell (Markdown emphasis ignored)."""
    if not row:
        return ""
    label = _strip_md_inline(row[0])
    if SUBTOTAL_ROW_RX.search(label):
        return "subtotal"
    return "total" if TOTAL_ROW_RX.search(label) else ""


def _verify_tables(tables: list[list[list[str]]], source_label: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    for t_idx, rows in enumerate(tables, 1):
        if len(rows) < 3:
            continue
        header = rows[0]
        data_rows = rows[1:]
        # Scan all Total/Sum/합계 rows (not just data_rows[-1], so trailing footnote rows don't skip math checks).
        # A subtotal (소계/Subtotal) sums the plain rows since the previous (sub)total; a grand total sums every
        # plain row since the previous grand total, so subtotals in between never empty its body.
        grand_start = 0
        sub_start = 0
        for r_idx, row in enumerate(data_rows):
            kind = _row_kind(row)
            if not kind:
                continue
            start = sub_start if kind == "subtotal" else grand_start
            body_rows = [br for br in data_rows[start:r_idx] if not _row_kind(br)]
            sub_start = r_idx + 1
            if kind == "total":
                grand_start = r_idx + 1
            if not body_rows:
                continue
            for col in range(1, min(len(header), len(row))):
                total_cell = _parse_cell(row[col])
                if total_cell is None:
                    continue
                rep_val, rep_pct = total_cell.value, total_cell.is_pct
                cells: list[_Cell] = []
                all_parsed = True
                for br in body_rows:
                    pv = _parse_cell(br[col]) if col < len(br) else None
                    if pv is None or pv.is_pct != rep_pct or pv.unit != total_cell.unit:
                        all_parsed = False
                        break
                    cells.append(pv)
                if not all_parsed:
                    warnings.append(
                        {
                            "category": "math",
                            "gate": "table_column_unchecked",
                            "message": (
                                f"{source_label} Table {t_idx} col '{header[col].strip()}': numeric {_strip_md_inline(row[0])} "
                                f"{_strip_md_inline(row[col])!r} not checked (a body cell is not a number in the same unit)"
                            ),
                        }
                    )
                if all_parsed and cells:
                    fits, rep_val, computed, tol = _sum_check(cells, total_cell)
                    paren_cells = [c for c in cells + [total_cell] if c.paren]
                    if not fits and paren_cells:
                        # '(n)' is read as an accounting negative only when that reading fits the Total. If it
                        # fits as a plain number or as a footnote marker (cell left out) instead, the column is
                        # ambiguous: warn. A Total that fits no reading is still a mismatch.
                        alt_total = _unsigned(total_cell)
                        readings = (
                            [_unsigned(c) for c in cells],
                            [c for c in cells if not c.paren],
                        )
                        if any(r and _sum_check(r, alt_total)[0] for r in readings):
                            warnings.append(
                                {
                                    "category": "math",
                                    "gate": "table_column_unchecked",
                                    "message": (
                                        f"{source_label} Table {t_idx} col '{header[col].strip()}': "
                                        f"{len(paren_cells)} parenthesised value(s) do not add up as accounting negatives "
                                        f"(Total={rep_val} vs computed sum={computed}) but may be footnote-style numbers; "
                                        f"column not checked"
                                    ),
                                }
                            )
                            continue
                    if not fits:
                        errors.append(
                            {
                                "category": "math",
                                "gate": "table_total_mismatch",
                                "message": (
                                    f"{source_label} Table {t_idx} col '{header[col].strip()}': "
                                    f"reported Total={rep_val}{'%' if rep_pct else ''} vs computed sum={computed}{'%' if rep_pct else ''} "
                                    f"(delta={abs(rep_val - computed)}, tol={tol})"
                                ),
                            }
                        )
            # Also check 100% composition if Total is a percentage
            for col in range(1, min(len(header), len(row))):
                pt = _parse_decimal_cell(row[col])
                if kind == "total" and pt and pt[1] and Decimal("95") <= pt[0] <= Decimal("105") and abs(pt[0] - Decimal("100")) > Decimal("0.5"):
                    warnings.append(
                        {
                            "category": "math",
                            "gate": "table_percent_total_drift",
                            "message": f"{source_label} Table {t_idx} col '{header[col].strip()}': Total percentage is {pt[0]}% (not ~100%)",
                        }
                    )
    return errors, warnings


def _span_count(raw: str | None) -> int:
    try:
        n = int(str(raw).strip())
    except (TypeError, ValueError):
        return 1
    return n if 1 <= n <= 1000 else 1


class _HTMLTableAndProseParser(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[str]]] = []
        self.prose_parts: list[str] = []
        self._skip_depth = 0
        self._in_table = False
        self._cur_table: list[list[str]] = []
        self._cur_row: list[str] | None = None
        self._cur_cell: list[str] | None = None
        self._cur_span = 1

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in {"script", "style", "svg", "code", "pre", "blockquote"}:
            self._skip_depth += 1
        if t == "table":
            self._in_table = True
            self._cur_table = []
        elif t == "tr" and self._in_table:
            self._cur_row = []
        elif t in {"td", "th"} and self._cur_row is not None:
            self._cur_cell = []
            self._cur_span = _span_count(dict(attrs).get("colspan"))

    def handle_data(self, data: str) -> None:
        if self._cur_cell is not None:
            self._cur_cell.append(data)
        if self._skip_depth == 0:
            self.prose_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in {"script", "style", "svg", "code", "pre", "blockquote"} and self._skip_depth > 0:
            self._skip_depth -= 1
        if t in {"td", "th"} and self._cur_cell is not None and self._cur_row is not None:
            # A cell spanning n columns fills n column slots, so later cells stay under their headers.
            self._cur_row.append("".join(self._cur_cell).strip())
            self._cur_row.extend([""] * (self._cur_span - 1))
            self._cur_cell = None
        elif t == "tr" and self._cur_row is not None:
            if self._cur_row:
                self._cur_table.append(self._cur_row)
            self._cur_row = None
        elif t == "table" and self._in_table:
            if self._cur_table:
                self.tables.append(self._cur_table)
            self._in_table = False


# ---------------------------------------------------------------------------
# 2. Markdown Structural, Table & Citation Gate
# ---------------------------------------------------------------------------

def _slugify_heading(text: str) -> str:
    s = re.sub(r"[`*~]", "", text.strip().lower())
    s = re.sub(r"(?<!\w)_+|_+(?!\w)", "", s)  # emphasis underscores; 'max_age' keeps its '_' like GitHub
    s = re.sub(r"[^\w\s-]", "", s)
    s = re.sub(r"\s+", "-", s).strip("-")
    return s


def _strip_md_code_and_quotes(md: str) -> str:
    s = re.sub(r"```.*?```", "", md, flags=re.S)
    s = re.sub(r"`[^`\n]+`", " ", s)
    lines = [ln for ln in s.splitlines() if not ln.lstrip().startswith(">")]
    return "\n".join(lines)


def _audit_markdown(text: str, label: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[list[list[str]]], str]:
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    tables: list[list[list[str]]] = []

    lines = text.splitlines()
    in_fence = False
    headings: list[tuple[int, str, int]] = []
    slug_counts: dict[str, int] = {}
    valid_slugs: set[str] = set()
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.strip().startswith("```"):
            in_fence = not in_fence
            i += 1
            continue
        if in_fence:
            i += 1
            continue

        # Headings
        hm = re.match(r"^(#{1,6})\s+(.+?)\s*#*$", ln)
        if hm:
            lvl = len(hm.group(1))
            htxt = hm.group(2).strip()
            if headings and lvl > headings[-1][0] + 1:
                warnings.append(
                    {"category": "format", "gate": "md_heading_skip", "message": f"{label}:L{i+1}: heading jumped H{headings[-1][0]} -> H{lvl} ('{htxt[:40]}')"}
                )
            headings.append((lvl, htxt, i + 1))
            base = _slugify_heading(htxt)
            cnt = slug_counts.get(base, 0)
            slug_counts[base] = cnt + 1
            valid_slugs.add(base if cnt == 0 else f"{base}-{cnt}")
            i += 1
            continue

        # GFM tables
        if "|" in ln and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)+\|?\s*$", lines[i + 1]):
            def split_row(r: str) -> list[str]:
                r = r.strip()
                if r.startswith("|"):
                    r = r[1:]
                if r.endswith("|") and not r.endswith("\\|"):
                    r = r[:-1]
                # Split on unescaped '|' only so \| inside math/regex cells stays intact
                parts = re.split(r"(?<!\\)\|", r)
                return [c.replace("\\|", "|").strip() for c in parts]

            hdr = split_row(ln)
            sep = split_row(lines[i + 1])
            if len(hdr) != len(sep):
                errors.append(
                    {"category": "format", "gate": "md_table_columns", "message": f"{label}:L{i+1}: table header ({len(hdr)} cols) != separator ({len(sep)} cols)"}
                )
            tbl = [hdr]
            j = i + 2
            while j < len(lines) and "|" in lines[j] and lines[j].strip():
                row = split_row(lines[j])
                if len(row) != len(hdr):
                    errors.append(
                        {"category": "format", "gate": "md_table_columns", "message": f"{label}:L{j+1}: row has {len(row)} cols, expected {len(hdr)}"}
                    )
                tbl.append(row)
                j += 1
            tables.append(tbl)
            i = j
            continue
        i += 1

    # Links, redirects, unencoded chars & internal anchors (outside fenced code)
    no_code = _strip_md_code_and_quotes(text)
    for m in re.finditer(r"\[([^\]]+)\]\(([^)]+)\)", no_code):
        target = m.group(2).strip().split()[0]
        if target.startswith("#"):
            slug = target[1:]
            if slug and slug not in valid_slugs:
                errors.append({"category": "format", "gate": "md_broken_anchor", "message": f"{label}: broken internal anchor '{target}'"})
        elif any(rd in target.lower() for rd in REDIRECT_DOMAINS):
            errors.append({"category": "format", "gate": "search_redirect_url", "message": f"{label}: unresolved search-proxy redirect URL: {target[:90]}"})
        elif re.search(r"[<>\"']", target):
            errors.append({"category": "format", "gate": "unencoded_url_chars", "message": f"{label}: unencoded character in URL: {target[:90]}"})

    return errors, warnings, tables, no_code


# ---------------------------------------------------------------------------
# 3. Multilingual AI-Slop & Epistemic Calibration Audit
# ---------------------------------------------------------------------------

def _audit_slop_and_epistemic(prose: str, label: str, strict_slop: bool) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    en_words = re.findall(r"[A-Za-z]{2,}", prose)
    cjk_chars = re.findall(r"[\uAC00-\uD7A3\u3040-\u30FF\u4E00-\u9FFF]", prose)
    en_k = max(len(en_words) / 1000.0, 0.25)
    cjk_k = max(len(cjk_chars) / 1000.0, 0.25)

    hits: dict[str, int] = {}
    for name, rx in EN_SLOP_RULES + KO_SLOP_RULES + JA_SLOP_RULES + ZH_SLOP_RULES:
        cnt = len(rx.findall(prose))
        if cnt:
            hits[name] = cnt

    # Em-dash density (English prose only)
    em_dashes = prose.count("—")
    em_per_1k = em_dashes / en_k if len(en_words) >= 150 else 0.0

    # Unanchored weasel / quantifier check (whitelist sentences containing concrete numbers/citations/abstentions)
    unanchored_weasels = 0
    for sent in re.split(r"(?<=[.!?。\n])\s+", prose):
        s = sent.strip()
        if not s:
            continue
        if (EN_WEASEL_RX.search(s) or KO_WEASEL_RX.search(s)) and not EVIDENCE_ANCHOR_RX.search(s):
            unanchored_weasels += 1

    en_total = sum(v for k, v in hits.items() if k.startswith("en_"))
    cjk_total = sum(v for k, v in hits.items() if k.startswith(("ko_", "ja_", "zh_")))
    en_density = round(en_total / en_k, 2) if len(en_words) >= 80 else 0.0
    cjk_density = round(cjk_total / cjk_k, 2) if len(cjk_chars) >= 80 else 0.0

    metrics = {
        "en_words": len(en_words),
        "cjk_chars": len(cjk_chars),
        "en_slop_per_1k_words": en_density,
        "cjk_slop_per_1k_chars": cjk_density,
        "em_dash_per_1k_en_words": round(em_per_1k, 2),
        "unanchored_weasel_sentences": unanchored_weasels,
        "pattern_hits": hits,
    }

    target_list = errors if strict_slop else warnings
    if en_density > 8.0:
        target_list.append(
            {"category": "slop", "gate": "en_slop_density", "message": f"{label}: EN AI-slop density {en_density}/1k words (> 8.0 threshold): {hits}"}
        )
    if cjk_density > 10.0:
        target_list.append(
            {"category": "slop", "gate": "cjk_slop_density", "message": f"{label}: CJK/KO AI-slop/translationese density {cjk_density}/1k chars (> 10.0 threshold): {hits}"}
        )
    if em_per_1k > 10.0:
        warnings.append(
            {"category": "slop", "gate": "em_dash_density", "message": f"{label}: high em-dash density ({em_per_1k:.1f}/1k EN words)"}
        )
    if unanchored_weasels > 3:
        target_list.append(
            {
                "category": "slop",
                "gate": "unanchored_weasel",
                "message": f"{label}: {unanchored_weasels} sentence(s) contain unanchored weasel/magnitude claims without numeric or citation grounding",
            }
        )
    return errors, warnings, metrics


# ---------------------------------------------------------------------------
# 3B. Native Stdlib DOCX & Auto-Detected PDF Parsers
# ---------------------------------------------------------------------------

def _audit_docx(fp: pathlib.Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[list[list[str]]], str]:
    """Zero-dependency OOXML (.docx) parser checking tables, hyperlinks, headings & image alt-text."""
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    tables: list[list[list[str]]] = []
    prose_parts: list[str] = []
    label = fp.name

    try:
        zf = zipfile.ZipFile(fp)
    except zipfile.BadZipFile as exc:
        errors.append({"category": "format", "gate": "docx_invalid_zip", "message": f"{label}: invalid DOCX zip: {exc}"})
        return errors, warnings, tables, ""

    with zf:
        rels: dict[str, str] = {}
        if "word/_rels/document.xml.rels" in zf.namelist():
            rels_root = ET.fromstring(zf.read("word/_rels/document.xml.rels"))
            for rel in rels_root:
                rid = rel.attrib.get("Id", "")
                target = rel.attrib.get("Target", "")
                if rid and target:
                    rels[rid] = target
                    if target.startswith(("http://", "https://")):
                        if any(rd in target.lower() for rd in REDIRECT_DOMAINS):
                            errors.append({"category": "format", "gate": "search_redirect_url", "message": f"{label}: unresolved search-proxy redirect in DOCX hyperlink: {target[:90]}"})
                        if re.search(r"[\s<>\"']", target):
                            errors.append({"category": "format", "gate": "unencoded_url_chars", "message": f"{label}: unencoded character in DOCX hyperlink: {target[:90]}"})

        if "word/document.xml" not in zf.namelist():
            errors.append({"category": "format", "gate": "docx_missing_document_xml", "message": f"{label}: missing word/document.xml"})
            return errors, warnings, tables, ""

        doc_root = ET.fromstring(zf.read("word/document.xml"))
        headings: list[int] = []

        def _text_of(el: ET.Element) -> str:
            return "".join(ch.text for ch in el.iter() if ch.tag.endswith("}t") and ch.text)

        # Inspect top-level body children (paragraphs & tables)
        body = next((el for el in doc_root.iter() if el.tag.endswith("}body")), doc_root)
        for child in body:
            if child.tag.endswith("}p"):
                # Detect Heading1..6 styles
                for pstyle in child.iter():
                    if pstyle.tag.endswith("}pStyle"):
                        sval = next((v for k, v in pstyle.attrib.items() if k.endswith("}val") or k == "val"), "")
                        hm = re.match(r"Heading(\d)$", sval, re.I)
                        if hm:
                            lvl = int(hm.group(1))
                            if headings and lvl > headings[-1] + 1:
                                warnings.append({"category": "format", "gate": "docx_heading_skip", "message": f"{label}: DOCX heading jumped H{headings[-1]} -> H{lvl}"})
                            headings.append(lvl)
                ptxt = _text_of(child).strip()
                if ptxt:
                    prose_parts.append(ptxt)
            elif child.tag.endswith("}tbl"):
                tbl_rows: list[list[str]] = []
                for tr in child:
                    if not tr.tag.endswith("}tr"):
                        continue
                    row_cells: list[str] = []
                    for tc in tr:
                        if tc.tag.endswith("}tc"):
                            row_cells.append(_text_of(tc).strip())
                            span_el = next((el for el in tc.iter() if el.tag.endswith("}gridSpan")), None)
                            if span_el is not None:
                                span = _span_count(next((v for k, v in span_el.attrib.items() if k.endswith("}val") or k == "val"), None))
                                row_cells.extend([""] * (span - 1))
                    if row_cells:
                        tbl_rows.append(row_cells)
                if tbl_rows:
                    tables.append(tbl_rows)

        # Check embedded image alt-text (wp:docPr/@descr)
        for el in doc_root.iter():
            if el.tag.endswith("}docPr"):
                descr = (el.attrib.get("descr") or "").strip()
                name = (el.attrib.get("name") or "image").strip()
                if not descr:
                    warnings.append({"category": "format", "gate": "docx_missing_alt_text", "message": f"{label}: embedded object '{name}' is missing wp:docPr alt text (descr)"})

    return errors, warnings, tables, "\n".join(prose_parts)


def _audit_pdf(fp: pathlib.Path, skipped_tools: set[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[list[list[str]]], str]:
    """Auto-detected PDF parser using pypdf/PyPDF2 when installed, else explicit skipped_tools."""
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    label = fp.name
    mod_name = "pypdf" if importlib.util.find_spec("pypdf") else ("PyPDF2" if importlib.util.find_spec("PyPDF2") else None)
    if not mod_name:
        skipped_tools.add("pypdf/PyPDF2")
        warnings.append({"category": "format", "gate": "pdf_parser_missing", "message": f"{label}: install 'pypdf' to enable full PDF text & /URI annotation checks"})
        return errors, warnings, [], ""

    mod = __import__(mod_name)
    try:
        reader = mod.PdfReader(str(fp))
    except Exception as exc:
        errors.append({"category": "format", "gate": "pdf_parse", "message": f"{label}: {exc}"})
        return errors, warnings, [], ""

    pages_txt: list[str] = []
    for pidx, pg in enumerate(reader.pages, 1):
        ptxt = (pg.extract_text() or "").strip()
        if not ptxt:
            warnings.append({"category": "format", "gate": "pdf_empty_page", "message": f"{label}: page {pidx} has no extractable text"})
        pages_txt.append(ptxt)
        for annot_ref in pg.get("/Annots") or []:
            try:
                annot = annot_ref.get_object()
                uri = (annot.get("/A") or {}).get("/URI")
                if uri:
                    u = str(uri)
                    if any(rd in u.lower() for rd in REDIRECT_DOMAINS):
                        errors.append({"category": "format", "gate": "search_redirect_url", "message": f"{label}: page {pidx} unresolved redirect URL: {u[:90]}"})
                    if re.search(r"[\s<>\"']", u):
                        errors.append({"category": "format", "gate": "unencoded_url_chars", "message": f"{label}: page {pidx} unencoded char in URL: {u[:90]}"})
            except Exception:
                pass
    return errors, warnings, [], "\n".join(pages_txt)


# ---------------------------------------------------------------------------
# 4. Main Dispatcher
# ---------------------------------------------------------------------------

def audit_report(path: str, *, strict_slop: bool = False, no_pii: bool = False) -> dict[str, Any]:
    fp = pathlib.Path(path)
    ext = fp.suffix.lower()
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    skipped_tools: set[str] = set()
    tables: list[list[list[str]]] = []
    prose = ""
    raw = ""

    if ext == ".docx":
        d_err, d_warn, tables, prose = _audit_docx(fp)
        errors.extend(d_err)
        warnings.extend(d_warn)
        raw = prose
    elif ext == ".pdf":
        p_err, p_warn, tables, prose = _audit_pdf(fp, skipped_tools)
        errors.extend(p_err)
        warnings.extend(p_warn)
        raw = prose
    else:
        try:
            raw = fp.read_text(encoding="utf-8-sig")  # a leading UTF-8 BOM is allowed
        except UnicodeDecodeError as exc:
            return {
                "file": str(fp),
                "format": ext.lstrip(".") or "text",
                "status": "ERROR",
                "exit_code": 4,
                "tables_checked": 0,
                "skipped_tools": [],
                "slop_metrics": {},
                "error_count": 1,
                "warning_count": 0,
                "errors": [{"category": "input", "gate": "input_not_utf8", "message": f"{fp.name}: not valid UTF-8 text: {exc}"}],
                "warnings": [],
            }

    # Common invisible Unicode & placeholder hygiene
    for m in INVISIBLE_UNICODE_RX.finditer(raw):
        ln = raw.count("\n", 0, m.start()) + 1
        errors.append({"category": "format", "gate": "invisible_unicode", "message": f"{fp.name}:L{ln}: invisible Unicode U+{ord(m.group(0)):04X}"})

    if ext in {".docx", ".pdf"}:
        pass
    elif ext == ".json":
        def _reject_const(c: str) -> Any:
            raise ValueError(f"Non-standard JSON constant disallowed: {c}")

        try:
            obj = json.loads(raw.lstrip("\ufeff"), parse_constant=_reject_const)
        except Exception as exc:
            errors.append({"category": "format", "gate": "json_strict", "message": f"{fp.name}: {exc}"})
            obj = None
        if isinstance(obj, dict):
            # Gate D6 (arXiv:2510.13898): flag judge-generator family overlap if declared in JSON audit metadata
            if obj.get("judge_family_overlap") is True:
                warnings.append(
                    {
                        "category": "format",
                        "gate": "judge_family_overlap",
                        "message": f"{fp.name}: evaluator and generator share a model family (judge_family_overlap=true); cross-check with independent model or human anchor",
                    }
                )
            if isinstance(obj.get("claims"), list) and isinstance(obj.get("sources"), list):
                src_ids = {s.get("id") or s.get("source_id") for s in obj["sources"] if isinstance(s, dict)}
                for idx, cl in enumerate(obj["claims"], 1):
                    if not isinstance(cl, dict):
                        continue
                    for sid in cl.get("source_ids", []):
                        if sid not in src_ids:
                            errors.append(
                                {"category": "format", "gate": "json_missing_source_id", "message": f"{fp.name}: claim #{idx} references unknown source_id '{sid}'"}
                            )
        prose = ""
    elif ext in {".html", ".htm"}:
        p = _HTMLTableAndProseParser()
        p.feed(raw)
        p.close()
        tables = p.tables
        # _HTMLTableAndProseParser already sets convert_charrefs=True; avoid double-unescaping literal entities
        prose = "\n".join(p.prose_parts)
    else:
        m_err, m_warn, tables, prose = _audit_markdown(raw, fp.name)
        errors.extend(m_err)
        warnings.extend(m_warn)

    # Placeholders in prose
    for m in PLACEHOLDER_RX.finditer(prose):
        errors.append({"category": "format", "gate": "unresolved_placeholder", "message": f"{fp.name}: unresolved placeholder {m.group(0)!r}"})

    # Table arithmetic checks
    math_err, math_warn = _verify_tables(tables, fp.name)
    errors.extend(math_err)
    warnings.extend(math_warn)

    # Slop & epistemic calibration checks
    slop_err, slop_warn, slop_metrics = _audit_slop_and_epistemic(prose, fp.name, strict_slop)
    errors.extend(slop_err)
    warnings.extend(slop_warn)

    # Optional PII check
    if no_pii:
        for label, rx in PII_PATTERNS:
            for m in rx.finditer(raw):
                ln = raw.count("\n", 0, m.start()) + 1
                errors.append({"category": "format", "gate": f"pii_{label}", "message": f"{fp.name}:L{ln}: potential PII ({label}): {m.group(0)[:60]!r}"})

    cats = {e["category"] for e in errors}
    if not errors:
        rc = 0
    elif "format" in cats:
        rc = 1
    elif "math" in cats:
        rc = 2
    else:
        rc = 3

    return {
        "file": str(fp),
        "format": ext.lstrip(".") or "text",
        "status": "PASS" if rc == 0 else "FAIL",
        "exit_code": rc,
        "tables_checked": len(tables),
        "skipped_tools": sorted(skipped_tools),
        "slop_metrics": slop_metrics,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


class _UsageExit4Parser(argparse.ArgumentParser):
    """argparse exits 2 on bad usage, which is this gate's arithmetic failure code; usage errors exit 4."""

    def error(self, message: str) -> None:  # type: ignore[override]
        self.print_usage(sys.stderr)
        self.exit(4, f"{self.prog}: error: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    p = _UsageExit4Parser(
        description=(
            "Multi-format research report gate (Markdown, HTML, JSON, DOCX, optional PDF): table Decimal arithmetic, "
            "citation/anchor integrity, multilingual AI-slop & calibrated uncertainty, and PII guard. "
            "Exit codes: 0=pass, 1=format/link/PII, 2=math, 3=slop(--strict-slop), 4=bad usage, missing or non-UTF-8 file."
        )
    )
    p.add_argument("files", nargs="+", help="Report file(s) (.md, .html, .json, .docx, .pdf) to verify.")
    p.add_argument("--strict-slop", action="store_true", help="Fail (exit 3) when AI-slop/weasel density exceeds threshold.")
    p.add_argument("--no-pii", action="store_true", help="Fail on personal emails, local user paths, or UUIDs.")
    p.add_argument("--json", action="store_true", help="Emit structured JSON to stdout.")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    reports: list[dict[str, Any]] = []
    worst_rc = 0
    def _rc_rank(code: int) -> int:
        # Preserve priority: missing-file(4) > format(1) > math(2) > slop(3) > pass(0)
        return {0: 0, 3: 1, 2: 2, 1: 3, 4: 4}.get(code, 4)

    for f in args.files:
        fp = pathlib.Path(f)
        if not fp.exists():
            reports.append({"file": f, "status": "ERROR", "exit_code": 4, "errors": [{"gate": "file_exists", "message": "File not found"}]})
            if _rc_rank(4) > _rc_rank(worst_rc):
                worst_rc = 4
            continue
        rep = audit_report(str(fp), strict_slop=args.strict_slop, no_pii=args.no_pii)
        reports.append(rep)
        if _rc_rank(rep["exit_code"]) > _rc_rank(worst_rc):
            worst_rc = rep["exit_code"]

    if args.json:
        print(json.dumps({"status": "PASS" if worst_rc == 0 else "FAIL", "exit_code": worst_rc, "reports": reports}, indent=2, ensure_ascii=False))
    else:
        for rep in reports:
            for w in rep.get("warnings", []):
                print(f"[WARN][{w['gate']}] {w['message']}", file=sys.stderr)
            for e in rep.get("errors", []):
                print(f"[FAIL][{e['gate']}] {e['message']}", file=sys.stderr)
            if rep["exit_code"] == 0:
                print(
                    f"[PASS] {rep['file']} ({rep['format']}): {rep['tables_checked']} table(s), "
                    f"math, citations & hygiene verified ({rep['warning_count']} warning(s))."
                )
    return worst_rc


if __name__ == "__main__":
    raise SystemExit(main())
