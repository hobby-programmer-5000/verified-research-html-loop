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
                      An .html/.htm snapshot is compared by its rendered body text (entities decoded, tags,
                      comments, <head>, scripts and styles dropped), so markup-only text never counts as a quote.

URLs are matched with a case-insensitive scheme and host, HTML entities decoded, and protocol-relative
`//host/...` links read as https. doi.org URLs and DOIs are matched case-insensitively.

Exit codes:
  0  All cited URLs/DOIs grounded (and live checks passed when --check-live enabled)
  1  Ungrounded URL/DOI, invalid ledger entry, or likely hallucinated/non-resolving live URL/DOI
  2  Unresolved Tier-1 source conflict or stale data failure (under --max-age-years)
  4  Invalid CLI usage, file not found, or a ledger/report that is not valid UTF-8
"""
from __future__ import annotations

import argparse
import datetime as dt
import html as html_lib
import html.parser
import importlib.util
import ipaddress
import json
import pathlib
import re
import socket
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

URL_RX = re.compile(r"https?://(?:[^\s\"'<>)\]]+|\([^\s\"'<>()]*\))+", re.I)
# A DOI may contain balanced parentheses (Elsevier: 10.1016/S0140-6736(20)30183-5).
DOI_RX = re.compile(r"\b(10\.\d{4,9}/(?:[^\s\"'<>()\[\],;]|\([^\s\"'<>()]*\))+)", re.I)
MD_LINK_TARGET_RX = re.compile(r"\]\(\s*<?(//[^\s)>]+)")
DOI_HOSTS = frozenset({"doi.org", "dx.doi.org", "www.doi.org"})
DEFINITIVE_URL_CLASSES = frozenset({"ok", "ok_via_raw", "link_rot", "likely_hallucinated_url"})
DEFINITIVE_DOI_CLASSES = frozenset({"ok", "doi_not_found"})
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
    s = s.rstrip("/")
    if s.startswith("//"):
        s = "https:" + s  # protocol-relative: a browser opens it over https from a file:// or https page
    m = re.match(r"(?i)^(https?)://([^/?#]*)(.*)$", s, re.S)
    if m:
        scheme, host, rest = m.group(1).lower(), m.group(2).lower(), m.group(3)
        if host in DOI_HOSTS:
            return "https://doi.org" + rest.lower()  # DOIs are case-insensitive
        s = f"{scheme}://{host}{rest}"
    return s


class _InputNotUTF8(Exception):
    pass


def _read_text(path: pathlib.Path) -> str:
    """Read UTF-8 text; a leading BOM (PowerShell 5.1 'utf8') is allowed."""
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise _InputNotUTF8(f"{path.name}: not valid UTF-8 text: {exc}") from exc


_HIDDEN_STYLE_RX = re.compile(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse))\s*(?:!important\s*)?(?:;|$)", re.I)
_CALLOUT_CLASS_RX = re.compile(r"callout|discrepanc|admonition", re.I)


def _is_hidden_element(amap: dict[str, str]) -> bool:
    """The hidden attribute, aria-hidden="true" or an inline display:none / visibility:hidden style."""
    if "hidden" in amap or amap.get("aria-hidden", "").strip().lower() == "true":
        return True
    return bool(_HIDDEN_STYLE_RX.search(amap.get("style", "")))


class _HTMLLinkTextParser(html.parser.HTMLParser):
    """Collect link targets and the visible text of an HTML report in paragraph-level blocks.

    Besides the paragraph-level `blocks`, each <table> and each callout (<aside>, role="note", or a class
    such as "callout"/"discrepancy"/"admonition") is also kept whole in `groups` as (text, links, kind), so a
    disclosure in one table cell or a separate callout can be read together. Text inside hidden elements
    (hidden, aria-hidden="true", inline display:none / visibility:hidden) is not visible and is left out."""

    BLOCK_TAGS = frozenset(
        {"p", "li", "td", "th", "tr", "div", "section", "article", "aside", "blockquote", "figcaption", "caption",
         "h1", "h2", "h3", "h4", "h5", "h6", "dd", "dt", "table", "ul", "ol", "header", "footer", "main", "nav",
         "details", "summary", "pre", "br", "hr", "body", "figure"}
    )
    SKIP_TAGS = frozenset({"script", "style", "template", "noscript", "title"})
    URL_ATTRS = frozenset({"href", "src", "xlink:href", "poster", "cite", "data", "action"})
    VOID_TAGS = frozenset(
        {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
    )

    def __init__(self, drop_hidden: bool = True) -> None:
        super().__init__(convert_charrefs=True)
        self.drop_hidden = drop_hidden
        self.links: list[str] = []
        self.blocks: list[tuple[str, list[str]]] = []
        self.groups: list[tuple[str, list[str], str]] = []
        self._text: list[str] = []
        self._block_links: list[str] = []
        self._skip = 0
        self._in_head = False
        # open elements: [tag, hidden, group] where group is None or {"kind", "text", "links"}
        self._open: list[list[Any]] = []

    def _flush(self) -> None:
        text = "".join(self._text).strip()
        if text or self._block_links:
            self.blocks.append((text, self._block_links))
        self._text, self._block_links = [], []

    def _hidden(self) -> bool:
        return self.drop_hidden and any(el[1] for el in self._open)

    def _close_element(self, el: list[Any]) -> None:
        grp = el[2]
        if grp is not None:
            text = re.sub(r"\s+", " ", "".join(grp["text"])).strip()
            if text or grp["links"]:
                self.groups.append((text, grp["links"], grp["kind"]))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        amap = {k.lower(): (v or "") for k, v in attrs}
        if t == "head":
            self._in_head = True
        elif t == "body":
            self._in_head = False  # </head> may be omitted
        if t in self.SKIP_TAGS:
            self._skip += 1
        if t in self.BLOCK_TAGS:
            self._flush()
            for el in self._open:
                if el[2] is not None:
                    el[2]["text"].append(" ")
        for k, v in attrs:
            if v and k.lower() in self.URL_ATTRS:
                val = re.sub(r"[\x00-\x20]+", "", v)
                if re.match(r"(?i)^(?:https?:)?//", val):
                    self.links.append(val)
                    self._block_links.append(val)
                    for el in self._open:
                        if el[2] is not None:
                            el[2]["links"].append(val)
        if t in self.VOID_TAGS:
            return
        kind = ""
        if t == "table":
            kind = "table"
        elif t == "aside" or amap.get("role", "").strip().lower() in {"note", "doc-note"} or _CALLOUT_CLASS_RX.search(amap.get("class", "")):
            kind = "callout"
        self._open.append([t, _is_hidden_element(amap), {"kind": kind, "text": [], "links": []} if kind else None])

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        t = tag.lower()
        if t in self.SKIP_TAGS and self._skip:
            self._skip -= 1
        if t not in self.VOID_TAGS and self._open and self._open[-1][0] == t:
            self._close_element(self._open.pop())

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "head":
            self._in_head = False
        if t in self.SKIP_TAGS and self._skip:
            self._skip -= 1
        if t in self.BLOCK_TAGS:
            self._flush()
        for idx in range(len(self._open) - 1, -1, -1):
            if self._open[idx][0] == t:
                for el in reversed(self._open[idx:]):
                    self._close_element(el)
                del self._open[idx:]
                break

    def handle_data(self, data: str) -> None:
        if not self._skip and not self._in_head and not self._hidden():
            self._text.append(data)
            for el in self._open:
                if el[2] is not None:
                    el[2]["text"].append(data)

    def close(self) -> None:
        super().close()
        self._flush()
        for el in reversed(self._open):
            self._close_element(el)
        self._open = []


def _html_visible_text(markup: str) -> str:
    """Body text of an HTML source snapshot (hidden elements kept: an excerpt may quote collapsed text)."""
    parser = _HTMLLinkTextParser(drop_hidden=False)
    parser.feed(markup)
    parser.close()
    return "\n".join(text for text, _ in parser.blocks if text)


def _load_ledger(path: pathlib.Path) -> list[dict[str, Any]]:
    text = _read_text(path).strip()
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
    txt, urls, dois, _ = _extract_report(rp, skipped_tools)
    return txt, urls, dois


def _text_blocks(txt: str) -> list[tuple[str, list[str], str]]:
    """Paragraphs (blank-line separated) of a text report with the URLs each one cites, and their kind.

    A Markdown table is one paragraph already; a blockquote paragraph (every line starts with '>') is a
    callout."""
    blocks: list[tuple[str, list[str], str]] = []
    for para in re.split(r"\n\s*\n", txt):
        links = [m.group(0) for m in URL_RX.finditer(para)] + [m.group(1) for m in MD_LINK_TARGET_RX.finditer(para)]
        if para.strip():
            lines = [ln for ln in para.splitlines() if ln.strip()]
            kind = "callout" if lines and all(ln.lstrip().startswith(">") for ln in lines) else ""
            blocks.append((para, links, kind))
    return blocks


_MD_BACKSLASH_ESCAPE_RX = re.compile(r"\\([!-/:-@\[-`{-~])")
MD_EXTENSIONS = frozenset({".md", ".markdown", ".mdown", ".mkd", ".mdx"})


def _markdown_rendered_view(md: str) -> str:
    """Markdown text as CommonMark renders link destinations and text: backslash escapes and entity and
    numeric character references decoded, so [x](https&#58;//host/p) and https\\://host are live links."""
    return html_lib.unescape(_MD_BACKSLASH_ESCAPE_RX.sub(r"\1", md))


def _extract_report(
    rp: pathlib.Path, skipped_tools: set[str]
) -> tuple[str, list[str], list[str], list[tuple[str, list[str], str]]]:
    """Return (text, URLs, DOIs, blocks); blocks are (visible text, URLs it links, kind) for disclosure checks.

    kind is "" for a paragraph, "table" for a whole HTML table, "callout" for an aside/callout or blockquote."""
    ext = rp.suffix.lower()
    urls: list[str] = []
    dois: list[str] = []
    blocks: list[tuple[str, list[str], str]] | None = None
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
    elif ext in {".html", ".htm", ".xhtml"}:
        raw = _read_text(rp)
        parser = _HTMLLinkTextParser()
        parser.feed(raw)
        parser.close()
        # Links as the browser reads them: entities decoded (https&#58;//, &amp;), // read as https.
        urls.extend(_norm_url(u) for u in parser.links)
        blocks = [(text, links, "") for text, links in parser.blocks] + parser.groups
        txt = html_lib.unescape(raw)
    else:
        txt = _read_text(rp)
        if ext in MD_EXTENSIONS:
            txt = _markdown_rendered_view(txt)
        urls.extend(_norm_url(m.group(1)) for m in MD_LINK_TARGET_RX.finditer(txt))

    for m in URL_RX.finditer(txt):
        u = _norm_url(m.group(0))
        if u not in XML_NS_BOILERPLATE and not u.startswith("http://schemas.openxmlformats.org/"):
            urls.append(u)
    for m in DOI_RX.finditer(txt):
        dois.append(m.group(1).strip().lower().rstrip(".,;:"))
    urls = [u for u in urls if u not in XML_NS_BOILERPLATE and not u.startswith("http://schemas.openxmlformats.org/")]
    if blocks is None:
        blocks = _text_blocks(txt)
    return txt, sorted(set(urls)), sorted(set(dois)), blocks


# ---------------------------------------------------------------------------
# Optional Live URL / Wayback Machine CDX / Crossref DOI Verifier (stdlib)
# ---------------------------------------------------------------------------

FetcherFn = Callable[[str, str, float, dict[str, str]], tuple[int, str, bytes]]


class _NonPublicAddress(ValueError):
    """The host of a URL, or of a redirect target, is not a publicly routable address."""


def _require_public_host(url: str) -> None:
    """Refuse loopback, private, link-local and other non-public hosts before a live check connects to them.

    A cited URL comes from pages found during research and from model output, so it must not be able to point
    the checker at services on this machine or its network. A name that does not resolve here is left to the
    request itself: it fails there, or a configured proxy resolves it."""
    host = urllib.parse.urlsplit(url).hostname or ""
    try:
        infos = socket.getaddrinfo(host, None)
    except (OSError, UnicodeError):
        return
    for info in infos:
        addr = ipaddress.ip_address(str(info[4][0]).split("%", 1)[0])
        addr = getattr(addr, "ipv4_mapped", None) or addr
        if not addr.is_global:
            raise _NonPublicAddress(f"{host} resolves to a non-public address ({addr})")


class _PublicOnlyRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Applies the same host check to every redirect target."""

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        _require_public_host(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_LIVE_OPENER = urllib.request.build_opener(_PublicOnlyRedirectHandler)
# URLs the default fetcher refused to request; only used to word the warning.
_NON_PUBLIC_REFUSED: set[str] = set()


def _default_http_fetch(url: str, method: str, timeout: float, headers: dict[str, str]) -> tuple[int, str, bytes]:
    req = urllib.request.Request(url, method=method, headers=headers)
    try:
        _require_public_host(url)
        with _LIVE_OPENER.open(req, timeout=timeout) as resp:
            body = resp.read(65536) if method == "GET" else b""
            return int(resp.status), str(resp.geturl()), body
    except urllib.error.HTTPError as exc:
        return int(exc.code), str(exc.geturl() or url), b""
    except _NonPublicAddress:
        _NON_PUBLIC_REFUSED.add(url)
        return 0, url, b""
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
    cached = cache.get(cache_key)
    if isinstance(cached, dict) and cached.get("classification") in DEFINITIVE_URL_CLASSES:
        return dict(cached)

    headers = {"User-Agent": "verified-research-html-loop/2.1 (+https://agentskills.io)"}
    status, final_url, _ = fetcher(url, "HEAD", timeout, headers)
    if status in {0, 403, 405, 501}:
        g_headers = {**headers, "Range": "bytes=0-1023"}
        status, final_url, _ = fetcher(url, "GET", timeout, g_headers)

    result: dict[str, Any] = {"url": url, "http_status": status, "final_url": final_url, "classification": "ok"}
    if url in _NON_PUBLIC_REFUSED:
        result["non_public_address"] = True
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

    # Only definitive answers are cached; transient ones (unreachable, bot_blocked, http_error,
    # dead_wayback_unverified) must be re-checked on the next run.
    if result["classification"] in DEFINITIVE_URL_CLASSES:
        cache[cache_key] = result
    else:
        cache.pop(cache_key, None)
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
    cached = cache.get(cache_key)
    if isinstance(cached, dict) and cached.get("classification") in DEFINITIVE_DOI_CLASSES:
        # Older versions cached "not found" on a Crossref 404 alone; only a doi.org 404 is final.
        if cached.get("classification") != "doi_not_found" or cached.get("handle_status") == 404:
            return dict(cached)

    ua = "verified-research-html-loop/2.1"
    if mailto:
        ua += f" (mailto:{mailto})"
    api_url = f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='')}"
    status, _, body = fetcher(api_url, "GET", timeout, {"User-Agent": ua})
    result: dict[str, Any] = {"doi": doi, "http_status": status, "classification": "ok"}
    if status == 200 and body:
        try:
            msg = json.loads(body.decode("utf-8", errors="replace")).get("message", {})
            titles = msg.get("title") or []
            if titles:
                result["title"] = str(titles[0])[:160]
        except Exception:
            pass
    elif status != 200:
        # Crossref only knows Crossref DOIs (DataCite DOIs such as arXiv 10.48550/... are 404 there), and a
        # timeout or 429/5xx says nothing about the DOI. Ask the DOI handle system itself.
        h_url = f"https://doi.org/api/handles/{urllib.parse.quote(doi, safe='/')}"
        h_status, _, _ = fetcher(h_url, "GET", timeout, {"User-Agent": ua})
        result["handle_status"] = h_status
        if 200 <= h_status < 300:
            result["classification"] = "ok"
            result["resolved_by"] = "doi.org handle API"
        elif h_status == 404:
            # The DOI handle system is the authority for every registration agency: its 404 is final.
            result["classification"] = "doi_not_found"
        else:
            # doi.org unreachable (status 0, timeout), rate-limited or erroring: a Crossref 404 alone only
            # says the DOI is not a Crossref DOI, so existence is unverified and nothing is cached.
            result["classification"] = "doi_unverified"
    if result["classification"] in DEFINITIVE_DOI_CLASSES:
        cache[cache_key] = result
    else:
        cache.pop(cache_key, None)
    return result


def _early_failure(rc: int, category: str, gate: str, message: str) -> dict[str, Any]:
    return {
        "status": "FAIL" if rc != 4 else "ERROR",
        "exit_code": rc,
        "ledger_entries": 0,
        "cited_urls_checked": 0,
        "cited_dois_checked": 0,
        "live_check": {"enabled": False, "urls_checked": 0, "dois_checked": 0},
        "excerpt_check": {"enabled": False, "records_checked": 0, "excerpts_checked": 0, "excerpts_not_found": 0},
        "skipped_tools": [],
        "error_count": 1,
        "warning_count": 0,
        "errors": [{"category": category, "gate": gate, "message": message}],
        "warnings": [],
    }


def _parse_tier(raw: Any) -> int | None:
    """authority_tier as an int (1, 2, 3, or the string '1'); None when it is not a whole number."""
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw
    if isinstance(raw, float) and raw.is_integer():
        return int(raw)
    if isinstance(raw, str) and raw.strip().isdigit():
        return int(raw.strip())
    return None


_DISCREPANCY_CUE_RX = re.compile(
    r"(?:\b(?:discrepanc\w*|conflict\w*|differ\w*|diverg\w*|versus|vs)\b\.?|불일치|차이|상충|변동)", re.I
)
# A separate callout must name itself a discrepancy, not merely contain a cue word such as "vs".
_CALLOUT_LABEL_RX = re.compile(r"(?:\b(?:discrepanc\w*|methodological\s+delta|conflict\w*)\b|불일치|상충)", re.I)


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
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    skipped_tools: set[str] = set()
    try:
        entries = _load_ledger(ledger_path)
    except _InputNotUTF8 as exc:
        return _early_failure(4, "input", "input_not_utf8", str(exc))
    except ValueError as exc:  # JSONDecodeError is a ValueError
        return _early_failure(1, "grounding", "ledger_parse", f"{ledger_path.name}: cannot parse ledger: {exc}")

    ledger_urls: set[str] = set()
    # Normalized URL -> URL as written in the ledger: matching ignores a trailing slash, but the live check must
    # request the exact URL (some servers redirect the slash-less form, e.g. https -> http).
    ledger_url_as_written: dict[str, str] = {}
    ledger_dois: set[str] = set()
    excerpt_summary = {"enabled": check_excerpts, "records_checked": 0, "excerpts_checked": 0, "excerpts_not_found": 0}
    conflict_groups: dict[str, list[str]] = {}
    member_locators: dict[str, set[str]] = {}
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
                snap_text = snapshot.read_text(encoding="utf-8-sig", errors="replace")
                if snapshot.suffix.lower() in {".html", ".htm", ".xhtml"}:
                    # A web page's quotes are its rendered body text, not its markup, meta tags or comments.
                    snap_text = _html_visible_text(snap_text)
                views = _normalized_views(snap_text)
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
        if cg:
            tier = _parse_tier(entry.get("authority_tier", 2))
            if tier is None:
                errors.append(
                    {
                        "category": "grounding",
                        "gate": "ledger_schema",
                        "message": f"Ledger {sid}: authority_tier must be a whole number (1, 2 or 3), got {entry.get('authority_tier')!r}",
                    }
                )
            elif tier == 1:
                conflict_groups.setdefault(str(cg), []).append(sid)
        member_locators.setdefault(sid, set())
        if url:
            member_locators[sid].add(_norm_url(str(url)))
        if resolved:
            member_locators[sid].add(_norm_url(str(resolved)))
        if doi:
            d_l = str(doi).strip().lower().rstrip(".")
            member_locators[sid].update({d_l, _norm_url(f"https://doi.org/{d_l}")})

    cited_urls: set[str] = set()
    cited_dois: set[str] = set()
    report_blocks: list[tuple[str, set[str], str]] = []

    for rp in report_paths:
        try:
            txt, r_urls, r_dois, blocks = _extract_report(rp, skipped_tools)
        except _InputNotUTF8 as exc:
            errors.append({"category": "input", "gate": "input_not_utf8", "message": str(exc)})
            continue
        for b_text, b_links, b_kind in blocks:
            locs = {_norm_url(u) for u in b_links}
            locs.update(m.group(1).strip().lower().rstrip(".,;:") for m in DOI_RX.finditer(b_text))
            locs.update(_norm_url(m.group(0)) for m in URL_RX.finditer(b_text))
            # The cue must be in the prose, not inside a URL.
            prose = MD_LINK_TARGET_RX.sub("](", URL_RX.sub(" ", b_text))
            report_blocks.append((prose, locs, b_kind))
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

    # A Tier-1 conflict counts as disclosed when the paragraph (or the whole table) that cites each group member
    # also says, in its visible prose, that the figures differ, or when a separate Discrepancy callout (<aside>,
    # callout box, Markdown blockquote) is explicitly labelled as one. A callout that links sources counts only
    # for the groups whose members it links. A cue word elsewhere (CSS, markup, hidden text, an unrelated
    # paragraph) does not count.
    cue_blocks = [locs for prose, locs, _ in report_blocks if _DISCREPANCY_CUE_RX.search(prose)]
    callouts = [locs for prose, locs, kind in report_blocks if kind == "callout" and _CALLOUT_LABEL_RX.search(prose)]
    for cg, sids in conflict_groups.items():
        if len(sids) < 2:
            continue
        group_locs: set[str] = set().union(*(member_locators.get(sid, set()) for sid in sids))
        cited_members = [sid for sid in sids if any(member_locators.get(sid, set()) & locs for _, locs, _ in report_blocks)]
        if any(not locs or (locs & group_locs) for locs in callouts):
            disclosed = True
        elif cited_members:
            disclosed = all(any(member_locators.get(sid, set()) & locs for locs in cue_blocks) for sid in cited_members)
        else:
            disclosed = bool(cue_blocks)
        if not disclosed:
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
                cache = json.loads(cache_path.read_text(encoding="utf-8-sig"))
            except Exception:
                cache = {}
            if not isinstance(cache, dict):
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
                        "message": f"Live URL check returned status={res_u['http_status']}"
                                   + (" (not requested: the host or a redirect target is not a public address)"
                                      if res_u.get("non_public_address") else "")
                                   + f": {u[:100]}",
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
            if res_d["classification"] == "doi_not_found":
                errors.append(
                    {
                        "category": "grounding",
                        "gate": "live_doi_not_found",
                        "message": f"Crossref API returned HTTP {res_d['http_status']} and doi.org returned "
                                   f"HTTP {res_d.get('handle_status')} for DOI: {d}",
                    }
                )
            elif res_d["classification"] == "doi_unverified":
                warnings.append(
                    {
                        "category": "grounding",
                        "gate": "live_doi_unverified",
                        "message": f"DOI could not be checked (Crossref HTTP {res_d['http_status']}, doi.org HTTP "
                                   f"{res_d.get('handle_status')}): existence UNVERIFIED, re-check later: {d}",
                    }
                )
        if cache_path:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(cache, indent=2, ensure_ascii=False), encoding="utf-8")

    cats = {e["category"] for e in errors}
    rc = 0 if not errors else (4 if "input" in cats else (1 if "grounding" in cats else 2))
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


class _UsageExit4Parser(argparse.ArgumentParser):
    """argparse exits 2 on bad usage, which is this gate's Tier-1 conflict / stale-data code; usage errors exit 4."""

    def error(self, message: str) -> None:  # type: ignore[override]
        self.print_usage(sys.stderr)
        self.exit(4, f"{self.prog}: error: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    p = _UsageExit4Parser(
        description=(
            "Verify 100% of report URLs/DOIs (HTML/MD/JSON/DOCX/PDF) against an immutable evidence ledger, "
            "flag recency laundering & Tier-1 conflicts, and optionally run cached live HTTP/Wayback/Crossref checks. "
            "Exit codes: 0=pass, 1=ungrounded/live-404, 2=temporal/conflict, 4=bad usage, missing or non-UTF-8 file."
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
    p.add_argument(
        "--check-live", action="store_true",
        help="Enable live HTTP/Wayback/Crossref verification (opt-in). Hosts that are not public addresses "
             "(loopback, private, link-local) are not requested, also when reached through a redirect.",
    )
    p.add_argument(
        "--no-wayback", action="store_true",
        help="Skip Wayback Machine CDX lookup on 404/410 during --check-live. Without this flag, a cited URL that "
             "returns 404/410 is sent in full (query string included) to web.archive.org.",
    )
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
