"""Self-tests for verified-research-html-loop v2.0 deterministic verification scripts."""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
import zipfile

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
HTML_GATES = SCRIPTS_DIR / "verify_html_gates.py"
REPORT_GATES = SCRIPTS_DIR / "verify_report_gates.py"
LEDGER_GATES = SCRIPTS_DIR / "verify_evidence_ledger.py"

sys.path.insert(0, str(SCRIPTS_DIR))
import verify_evidence_ledger as vel  # noqa: E402
import verify_html_gates as vhg  # noqa: E402


def _py(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-B", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )


class TestColorAndWCAG(unittest.TestCase):
    def test_wcag22_color_spaces_and_apca(self) -> None:
        self.assertAlmostEqual(vhg.contrast_ratio("#000000", "#FFFFFF"), 21.0, places=4)
        self.assertAlmostEqual(vhg.contrast_ratio("rgb(0, 0, 0)", "hsl(0 0% 100%)"), 21.0, places=4)
        # CSS Color 4 oklch black vs white
        cr_oklch = vhg.contrast_ratio("oklch(0.2 0.02 250)", "oklch(0.99 0 0)")
        self.assertGreater(cr_oklch, 15.0)
        # Alpha compositing reduces contrast
        cr_alpha = vhg.contrast_ratio("rgba(0, 0, 0, 0.5)", "#FFFFFF")
        self.assertLess(cr_alpha, 6.0)
        self.assertGreater(vhg.apca_lc("#111827", "#FFFFFF"), 90.0)


class TestHTMLGates(unittest.TestCase):
    def test_valid_html_with_csp_oklch_svg2_ctm_and_cjk_passes(self) -> None:
        doc = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src 'none'; script-src 'none'; object-src 'none'; connect-src 'none'; media-src 'none'; frame-src 'none'; base-uri 'none'; form-action 'none';">
  <style>
    :root {
      --paper: #FFFFFF;
      --ink: oklch(0.22 0.02 260);
      --accent: #0F4C81;
    }
    body { background: var(--paper); color: var(--ink); }
    .badge { color: #FFFFFF; background-color: #0F4C81; font-size: 14px; }
  </style>
</head>
<body>
  <main>
    <p>See <a href="#src-1">[1]</a> and <a href="https://example.org/spec">Spec</a>.</p>
    <svg viewBox="0,0,600,260" role="img" aria-label="Sample">
      <rect x="0" y="0" width="600" height="260" fill="#FFFFFF" />
      <g transform="translate(40, 20)">
        <text x="260" y="20" text-anchor="middle" font-size="14" fill="#111827">
          <tspan x="260" dy="0">Line One Title</tspan>
          <tspan x="260" dy="18">한국어 보조 라벨</tspan>
        </text>
        <text x="12" y="110" text-anchor="middle" font-size="12" fill="#111827" transform="rotate(-90 12 110)">Y-Axis Metric</text>
        <text x="510" y="200" text-anchor="end" font-size="11" fill="#0F4C81">155.0x (9.53x FPS)</text>
      </g>
    </svg>
    <section id="sources">
      <ol>
        <li id="src-1"><a href="https://example.org/spec">Example Specification</a></li>
      </ol>
    </section>
  </main>
</body>
</html>"""
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "good.html"
            p.write_text(doc, encoding="utf-8")
            res = _py(str(HTML_GATES), "--json", "--require-csp", "--no-pii", str(p))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            rep = json.loads(res.stdout)["reports"][0]
            self.assertEqual(rep["status"], "PASS")
            self.assertGreaterEqual(rep["min_contrast_ratio"], 7.0)

    def test_collects_all_security_contrast_svg_and_link_defects_in_one_pass(self) -> None:
        bad = """<!doctype html>
<html><head><style>
  :root { --paper: #FFFFFF; --muted: #999999; }
  @import url("https://fonts.googleapis.com/css2?family=Inter");
</style></head>
<body>
  <a href="&#106;avascript:alert(1)">xss</a>
  <a href="https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc">redir</a>
  <a href="https://doi.org/10.1000/a<b">raw-doi</a>
  <a href="#missing-anchor">broken</a>
  <svg viewBox="0 0 120 100">
    <foreignObject><p>bad</p></foreignObject>
    <animate attributeName="x" to="10" />
    <text x="115" y="50" font-size="16" fill="#CCCCCC">OverflowingText</text>
  </svg>
  <p>TODO finish\u200b</p>
</body></html>"""
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "bad.html"
            p.write_text(bad, encoding="utf-8")
            res = _py(str(HTML_GATES), "--json", "--require-csp", str(p))
            self.assertEqual(res.returncode, 1)  # Security takes priority
            rep = json.loads(res.stdout)["reports"][0]
            gates = {e["gate"] for e in rep["errors"]}
            self.assertIn("dangerous_uri", gates)
            self.assertIn("disallowed_tag", gates)
            self.assertIn("external_css_resource", gates)
            self.assertIn("missing_csp_meta", gates)
            self.assertIn("css_token_light_wcag22", gates)
            self.assertIn("svg_horizontal_clip", gates)
            self.assertIn("svg_wcag_aaa", gates)
            self.assertIn("search_redirect_url", gates)
            self.assertIn("unencoded_url_chars", gates)
            self.assertIn("broken_internal_anchor", gates)
            self.assertIn("invisible_unicode", gates)
            self.assertIn("unresolved_placeholder", gates)


class TestReportAndLedgerGates(unittest.TestCase):
    def test_markdown_decimal_table_math_and_broken_anchor(self) -> None:
        md_bad = """# Report

See [Missing](#does-not-exist).

| Region | Share | Count |
| :--- | ---: | ---: |
| North | 40.5% | 10 |
| South | 50.0% | 15 |
| Total | 100.0% | 30 |
"""
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "r.md"
            p.write_text(md_bad, encoding="utf-8")
            res = _py(str(REPORT_GATES), "--json", str(p))
            self.assertEqual(res.returncode, 1)
            gates = {e["gate"] for e in json.loads(res.stdout)["reports"][0]["errors"]}
            self.assertIn("md_broken_anchor", gates)
            self.assertIn("table_total_mismatch", gates)

    def test_calibrated_uncertainty_whitelisted_vs_unanchored_weasels(self) -> None:
        md_good = """# Calibrated Analysis

Agency A (2025) estimates growth of 2.8% to 3.2% [1]; 2026 actuals are not yet published.
Experts say latency dropped 18.4% (p < 0.01) across 40 trials [2].
"""
        md_slop = """# Slop Draft

Experts say performance may potentially improve dramatically.
Studies show teams could possibly benefit significantly.
Many analysts believe results might be able to scale exponentially.
Observers note adoption is dramatically transforming everything.
"""
        with tempfile.TemporaryDirectory() as td:
            pg = pathlib.Path(td) / "cal.md"
            ps = pathlib.Path(td) / "slop.md"
            pg.write_text(md_good, encoding="utf-8")
            ps.write_text(md_slop, encoding="utf-8")

            rg = _py(str(REPORT_GATES), "--json", "--strict-slop", str(pg))
            self.assertEqual(rg.returncode, 0, rg.stdout)
            self.assertEqual(json.loads(rg.stdout)["reports"][0]["slop_metrics"]["unanchored_weasel_sentences"], 0)

            rs = _py(str(REPORT_GATES), "--json", "--strict-slop", str(ps))
            self.assertEqual(rs.returncode, 3, rs.stdout)
            self.assertGreaterEqual(json.loads(rs.stdout)["reports"][0]["slop_metrics"]["unanchored_weasel_sentences"], 4)

    def test_evidence_ledger_grounding_and_recency_warning(self) -> None:
        ledger = {
            "sources": [
                {
                    "source_id": "s1",
                    "canonical_url": "https://example.org/primary",
                    "doi": "10.1000/xyz123",
                    "authority_tier": 1,
                    "data_period": "2023",
                    "published_date": "2026-01-10",
                    "retrieved_utc": "2026-12-07T00:00:00Z",
                }
            ]
        }
        with tempfile.TemporaryDirectory() as td:
            lp = pathlib.Path(td) / "evidence_ledger.json"
            lp.write_text(json.dumps(ledger), encoding="utf-8")
            ok_rep = pathlib.Path(td) / "ok.md"
            ok_rep.write_text("Primary source: https://example.org/primary (DOI 10.1000/xyz123)\n", encoding="utf-8")
            bad_rep = pathlib.Path(td) / "bad.md"
            bad_rep.write_text("Hallucinated: https://example.org/never-fetched\n", encoding="utf-8")

            r_ok = _py(str(LEDGER_GATES), "--ledger", str(lp), "--json", str(ok_rep))
            self.assertEqual(r_ok.returncode, 0, r_ok.stdout)
            d_ok = json.loads(r_ok.stdout)
            self.assertEqual(d_ok["warnings"][0]["gate"], "recency_laundering_risk")

            r_bad = _py(str(LEDGER_GATES), "--ledger", str(lp), "--json", str(bad_rep))
            self.assertEqual(r_bad.returncode, 1)
            self.assertEqual(json.loads(r_bad.stdout)["errors"][0]["gate"], "ungrounded_url")

    def test_excerpt_check_local_copy_local_probe_and_both_field_names(self) -> None:
        import hashlib

        with tempfile.TemporaryDirectory() as td:
            d = pathlib.Path(td)
            (d / "sources").mkdir()
            src = d / "sources" / "rate.go"
            src.write_text(
                "// It implements a \"token bucket\" of size b, initially full and refilled\n"
                "// at rate r tokens per second.\n"
                "func NewLimiter(r Limit, b int) *Limiter {\n\ttokens: float64(b),\n}\n",
                encoding="utf-8",
            )
            probe = d / "probe_output.txt"
            probe.write_text("granted=5 mismatches=0\n", encoding="utf-8")
            digest = hashlib.sha256(src.read_bytes()).hexdigest()
            probe_digest = hashlib.sha256(probe.read_bytes()).hexdigest()
            good = {
                "sources": [
                    {
                        "source_id": "s1",
                        "canonical_url": "https://example.org/rate.go",
                        "local_copy": "sources/rate.go",
                        "sha256": digest,
                        # spans a comment line break: must match with comment markers stripped
                        "verbatim_excerpts": [
                            'It implements a "token bucket" of size b, initially full and refilled at rate r tokens per second.',
                            "tokens: float64(b),",
                        ],
                    },
                    {
                        "source_id": "s2",
                        "source_type": "local_probe",
                        "local_path": "probe_output.txt",
                        "sha256": probe_digest,
                        "verbatim_excerpt": "granted=5",
                    },
                ]
            }
            lp = d / "evidence_ledger.json"
            lp.write_text(json.dumps(good), encoding="utf-8")
            rep = d / "brief.md"
            rep.write_text("See https://example.org/rate.go and the local probe.\n", encoding="utf-8")
            r = _py(str(LEDGER_GATES), "--ledger", str(lp), "--check-excerpts", "--json", str(rep))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            data = json.loads(r.stdout)
            self.assertEqual(data["excerpt_check"]["excerpts_checked"], 3)
            self.assertEqual(data["excerpt_check"]["records_checked"], 2)

            bad = json.loads(json.dumps(good))
            bad["sources"][0]["verbatim_excerpts"][1] = "tokens: float64(b) * 2,"
            bad["sources"][1]["sha256"] = "0" * 64
            lp.write_text(json.dumps(bad), encoding="utf-8")
            r2 = _py(str(LEDGER_GATES), "--ledger", str(lp), "--check-excerpts", "--json", str(rep))
            self.assertEqual(r2.returncode, 1, r2.stdout)
            gates = sorted(e["gate"] for e in json.loads(r2.stdout)["errors"])
            self.assertEqual(gates, ["excerpt_not_in_source", "snapshot_hash_mismatch"])

            missing = {"sources": [{"source_id": "p", "source_type": "local_probe", "local_path": "nope.txt"}]}
            lp.write_text(json.dumps(missing), encoding="utf-8")
            r3 = _py(str(LEDGER_GATES), "--ledger", str(lp), "--json", str(rep))
            self.assertEqual(r3.returncode, 1)
            self.assertIn("local_probe_missing_file", [e["gate"] for e in json.loads(r3.stdout)["errors"]])

            no_copy = {"sources": [{"source_id": "s1", "canonical_url": "https://example.org/rate.go", "verbatim_excerpts": ["x"]}]}
            lp.write_text(json.dumps(no_copy), encoding="utf-8")
            r4 = _py(str(LEDGER_GATES), "--ledger", str(lp), "--check-excerpts", "--json", str(rep))
            self.assertEqual(r4.returncode, 0)
            self.assertEqual(json.loads(r4.stdout)["warnings"][0]["gate"], "excerpt_unverifiable")

    def test_dark_mode_media_separation_and_apca_policy(self) -> None:
        doc = """<!doctype html><html><head><style>
          :root { --paper: #FFFFFF; --ink: #0F172A; }
          @media (prefers-color-scheme: dark) {
            :root { --paper: #0F172A; --ink: #334155; }
          }
        </style></head><body><p>Theme test</p></body></html>"""
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "theme.html"
            p.write_text(doc, encoding="utf-8")
            res = _py(str(HTML_GATES), "--json", "--contrast-policy", "wcag22+apca", str(p))
            self.assertEqual(res.returncode, 2)
            rep = json.loads(res.stdout)["reports"][0]
            self.assertEqual(rep["themes_checked"], ["light", "dark"])
            self.assertTrue(any("dark" in e["gate"] for e in rep["errors"]))

    def test_native_docx_tables_hyperlinks_alt_text_and_ledger(self) -> None:
        doc_xml = """<?xml version="1.0" encoding="UTF-8"?>
        <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
                    xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing">
          <w:body>
            <w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Title</w:t></w:r></w:p>
            <w:p><w:pPr><w:pStyle w:val="Heading3"/></w:pPr><w:r><w:t>Skipped H2</w:t></w:r></w:p>
            <w:p><w:r><w:t>Body text citing https://example.org/docx-ok</w:t></w:r></w:p>
            <w:tbl>
              <w:tr><w:tc><w:p><w:r><w:t>Item</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Count</w:t></w:r></w:p></w:tc></w:tr>
              <w:tr><w:tc><w:p><w:r><w:t>A</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>10</w:t></w:r></w:p></w:tc></w:tr>
              <w:tr><w:tc><w:p><w:r><w:t>B</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>20</w:t></w:r></w:p></w:tc></w:tr>
              <w:tr><w:tc><w:p><w:r><w:t>Total</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>99</w:t></w:r></w:p></w:tc></w:tr>
            </w:tbl>
            <wp:docPr id="1" name="Chart 1"/>
          </w:body>
        </w:document>"""
        rels_xml = """<?xml version="1.0" encoding="UTF-8"?>
        <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
          <Relationship Id="rId1" Target="https://example.org/docx-ok"/>
        </Relationships>"""
        with tempfile.TemporaryDirectory() as td:
            dx = pathlib.Path(td) / "report.docx"
            with zipfile.ZipFile(dx, "w") as zf:
                zf.writestr("word/document.xml", doc_xml)
                zf.writestr("word/_rels/document.xml.rels", rels_xml)

            res = _py(str(REPORT_GATES), "--json", str(dx))
            self.assertEqual(res.returncode, 2)  # Table math error (10+20 != 99)
            rep = json.loads(res.stdout)["reports"][0]
            self.assertIn("table_total_mismatch", {e["gate"] for e in rep["errors"]})
            wgates = {w["gate"] for w in rep["warnings"]}
            self.assertIn("docx_heading_skip", wgates)
            self.assertIn("docx_missing_alt_text", wgates)

            # Verify ledger extracts URL directly from DOCX
            lp = pathlib.Path(td) / "ledger.json"
            lp.write_text(json.dumps({"sources": [{"source_id": "s1", "canonical_url": "https://example.org/docx-ok"}]}), encoding="utf-8")
            rl = _py(str(LEDGER_GATES), "--ledger", str(lp), "--json", str(dx))
            self.assertEqual(rl.returncode, 0, rl.stdout)
            self.assertEqual(json.loads(rl.stdout)["cited_urls_checked"], 1)

    def test_live_check_wayback_crossref_and_cache(self) -> None:
        calls: list[str] = []

        def fake_fetch(url: str, method: str, timeout: float, headers: dict[str, str]) -> tuple[int, str, bytes]:
            calls.append(f"{method}:{url}")
            if url == "https://example.org/alive":
                return 200, url, b""
            if url == "https://example.org/rotted":
                return 404, url, b""
            if url == "https://example.org/fake":
                return 404, url, b""
            if "web.archive.org/cdx" in url and "rotted" in url:
                return 200, url, json.dumps([["timestamp", "statuscode"], ["20240101000000", "200"]]).encode()
            if "web.archive.org/cdx" in url and "fake" in url:
                return 200, url, json.dumps([["timestamp", "statuscode"]]).encode()
            if "api.crossref.org/works/10.1000%2Fok" in url:
                return 200, url, json.dumps({"message": {"title": ["Valid Paper"]}}).encode()
            if "api.crossref.org/works/10.1000%2Fbad" in url:
                return 404, url, b""
            if "doi.org/api/handles/10.1000/bad" in url:  # doi.org confirms the DOI does not exist (RV-vrh-F3)
                return 404, url, b""
            return 0, url, b""

        with tempfile.TemporaryDirectory() as td:
            lp = pathlib.Path(td) / "ledger.json"
            cp = pathlib.Path(td) / "cache.json"
            rp = pathlib.Path(td) / "rep.md"
            lp.write_text(
                json.dumps(
                    {
                        "sources": [
                            {"source_id": "s1", "canonical_url": "https://example.org/alive"},
                            {"source_id": "s2", "canonical_url": "https://example.org/rotted"},
                            {"source_id": "s3", "canonical_url": "https://example.org/fake"},
                            {"source_id": "s4", "doi": "10.1000/ok"},
                            {"source_id": "s5", "doi": "10.1000/bad"},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            rp.write_text(
                "https://example.org/alive https://example.org/rotted https://example.org/fake 10.1000/ok 10.1000/bad\n",
                encoding="utf-8",
            )
            r1 = vel.verify_ledger(lp, [rp], check_live=True, cache_path=cp, http_fetcher=fake_fetch)
            self.assertEqual(r1["exit_code"], 1)
            egates = {e["gate"] for e in r1["errors"]}
            wgates = {w["gate"] for w in r1["warnings"]}
            self.assertIn("live_url_hallucinated_or_404", egates)
            self.assertIn("live_doi_not_found", egates)
            self.assertIn("live_url_link_rot", wgates)

            # Second run reuses cache (zero additional HTTP fetches!)
            first_count = len(calls)
            r2 = vel.verify_ledger(lp, [rp], check_live=True, cache_path=cp, http_fetcher=fake_fetch)
            self.assertEqual(len(calls), first_count)
            self.assertEqual(r2["exit_code"], 1)

    def test_live_check_bot_block_raw_fallback_downgrade_and_wayback_unverified(self) -> None:
        # A-2: a site-side 403 is "bot_blocked" (with a raw.githubusercontent.com retry for github blob links),
        # an https->http redirect is warned about, and a 404 whose Wayback lookup times out is UNVERIFIED (warning),
        # not "hallucinated" (error).
        blob = "https://github.com/o/r/blob/abc123/src/x.c"
        blocked = "https://github.com/o/r/blob/main/gone.c"

        def fake_fetch(url: str, method: str, timeout: float, headers: dict[str, str]) -> tuple[int, str, bytes]:
            if url in (blob, blocked):
                return 403, url, b""
            if url == "https://raw.githubusercontent.com/o/r/abc123/src/x.c":
                return 200, url, b"int x;"
            if url == "https://raw.githubusercontent.com/o/r/main/gone.c":
                return 404, url, b""
            if url == "https://www.example.org/public/18.0.0/ucd":
                return 200, "http://www.example.org/public/18.0.0/ucd/", b""
            if url == "https://example.org/dead":
                return 404, url, b""
            return 0, url, b""  # web.archive.org CDX times out

        with tempfile.TemporaryDirectory() as td:
            urls = [blob, blocked, "https://www.example.org/public/18.0.0/ucd", "https://example.org/dead"]
            lp = pathlib.Path(td) / "ledger.json"
            rp = pathlib.Path(td) / "rep.md"
            lp.write_text(json.dumps({"sources": [{"source_id": f"s{i}", "canonical_url": u} for i, u in enumerate(urls)]}),
                          encoding="utf-8")
            rp.write_text(" ".join(urls) + "\n", encoding="utf-8")
            r = vel.verify_ledger(lp, [rp], check_live=True, http_fetcher=fake_fetch)
            self.assertEqual(r["errors"], [], r["errors"])
            self.assertEqual(r["exit_code"], 0)
            wg = [w["gate"] for w in r["warnings"]]
            self.assertIn("live_url_bot_blocked_raw_ok", wg)
            self.assertIn("live_url_bot_blocked", wg)
            self.assertIn("live_url_https_downgrade", wg)
            self.assertIn("live_url_dead_wayback_unverified", wg)
            self.assertNotIn("live_url_http_error", wg)

        # Wayback answered with no capture: still an error, as before.
        def fake_fetch2(url: str, method: str, timeout: float, headers: dict[str, str]) -> tuple[int, str, bytes]:
            if "web.archive.org/cdx" in url:
                return 200, url, json.dumps([["timestamp", "statuscode"]]).encode()
            return 404, url, b""

        res = vel._live_check_url("https://example.org/nope", timeout=1, check_wayback=True, cache={}, fetcher=fake_fetch2)
        self.assertEqual(res["classification"], "likely_hallucinated_url")

    def test_live_check_requests_the_url_as_written_with_its_trailing_slash(self) -> None:
        # Matching ignores a trailing slash, but the live request must keep it: unicode.org answers the slash-less
        # form with a redirect to plain http, which A-2 now (correctly) warns about as a downgrade.
        url = "https://www.example.org/core-spec/chapter-3/"
        requested: list[str] = []

        def fake_fetch(u: str, method: str, timeout: float, headers: dict[str, str]) -> tuple[int, str, bytes]:
            requested.append(u)
            if u == url:
                return 200, u, b""
            return 200, "http://www.example.org/core-spec/chapter-3/", b""  # slash-less form downgrades

        with tempfile.TemporaryDirectory() as td:
            lp = pathlib.Path(td) / "ledger.json"
            rp = pathlib.Path(td) / "rep.html"
            lp.write_text(json.dumps({"sources": [{"source_id": "s1", "canonical_url": url}]}), encoding="utf-8")
            rp.write_text(f'<a href="{url}">{url}</a>\n', encoding="utf-8")
            r = vel.verify_ledger(lp, [rp], check_live=True, http_fetcher=fake_fetch)
            self.assertEqual(r["errors"], [], r["errors"])
            self.assertEqual([w["gate"] for w in r["warnings"]], [], r["warnings"])
            self.assertIn(url, requested)

    def test_v22_regressions_svg_pct_nested_var_css_strings_and_grad(self) -> None:
        # Angle grad support (100grad == 90deg)
        self.assertIsNotNone(vhg.parse_css_color("oklch(0.3 0.05 100grad)"))
        self.assertIsNotNone(vhg.parse_css_color("hsl(200grad 50% 40%)"))
        # Nested var() with rgb() fallback
        resolved = vhg._resolve_var("var(--missing, var(--also-missing, rgb(15, 23, 42)))", {})
        self.assertEqual(resolved, "rgb(15, 23, 42)")
        self.assertEqual(vhg.parse_css_color(resolved), (15, 23, 42, 1.0))

        # SVG percentage coordinates + CSS content: "}" + rgb() background shorthand must not crash or corrupt
        doc = """<!doctype html><html><head><style>
          .icon::after { content: "}"; }
          :root { --paper: #FFFFFF; --ink: #111827; }
          .card { color: var(--missing, rgb(15, 23, 42)); background: rgb(255, 255, 255) no-repeat; }
        </style></head><body>
          <svg viewBox="0 0 200 100">
            <rect x="0" y="0" width="200" height="100" fill="#FFFFFF" />
            <text x="50%" y="50%" text-anchor="middle" font-size="14" fill="#111827">Centered</text>
          </svg>
        </body></html>"""
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "v22.html"
            p.write_text(doc, encoding="utf-8")
            rep = vhg.audit_html_file(str(p), contrast_policy="wcag22+apca")
            self.assertEqual(rep["exit_code"], 0, rep)

    def test_v22_report_escaped_pipe_subtotal_and_ledger_provenance(self) -> None:
        md = """# Metrics

| Metric | Expr | Value |
| :--- | :--- | ---: |
| A | `x \\| y` | 10 |
| B | `a \\| b` | 20 |
| Total | sum | 99 |
| Note | footnote row after total | — |
"""
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "t.md"
            p.write_text(md, encoding="utf-8")
            res = _py(str(REPORT_GATES), "--json", str(p))
            self.assertEqual(res.returncode, 2, res.stdout)
            gates = {e["gate"] for e in json.loads(res.stdout)["reports"][0]["errors"]}
            self.assertIn("table_total_mismatch", gates)
            self.assertNotIn("md_table_columns", gates)

            # Gate A1-A5 provenance checks + Wikipedia paren URL + redirect rejection in ledger
            lp = pathlib.Path(td) / "ledger.json"
            rp = pathlib.Path(td) / "ref.md"
            lp.write_text(
                json.dumps(
                    {
                        "sources": [
                            {
                                "source_id": "s-wiki",
                                "canonical_url": "https://en.wikipedia.org/wiki/Python_(programming_language)",
                                "trace_completeness": "vendor_filtered",
                                "excerpt_scope": "metadata_only",
                                "evidence_language": "translated",
                                "claim_date": "2024",
                                "published_date": "2026",
                            },
                            {
                                "source_id": "s-redir",
                                "canonical_url": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/leak",
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            rp.write_text("[Py](https://en.wikipedia.org/wiki/Python_(programming_language))\n", encoding="utf-8")
            r = vel.verify_ledger(lp, [rp], strict_provenance=True)
            self.assertEqual(r["exit_code"], 1)
            self.assertIn("ledger_redirect_url", {e["gate"] for e in r["errors"]})
            wg = {w["gate"] for w in r["warnings"]}
            self.assertIn("vendor_filtered_trace", wg)
            self.assertIn("metadata_only_citation", wg)
            self.assertIn("translated_evidence_unverified", wg)
            self.assertIn("evidence_postdates_claim", wg)


if __name__ == "__main__":
    unittest.main()
