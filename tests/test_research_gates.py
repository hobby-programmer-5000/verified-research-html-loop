"""Self-tests for verified-research-html-loop v2.0 deterministic verification scripts."""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
HTML_GATES = SCRIPTS_DIR / "verify_html_gates.py"
REPORT_GATES = SCRIPTS_DIR / "verify_report_gates.py"
LEDGER_GATES = SCRIPTS_DIR / "verify_evidence_ledger.py"

sys.path.insert(0, str(SCRIPTS_DIR))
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
            self.assertIn("css_token_wcag_aaa", gates)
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


if __name__ == "__main__":
    unittest.main()
