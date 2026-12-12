"""Regression tests for the 2026-12 skill audit (AC-vrh-B1 .. AC-vrh-B28).

Each test names the acceptance criterion it pins. Browser tests run only when Chromium/Edge is installed.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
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
BBOX_PROBE = SCRIPTS_DIR / "browser_bbox_probe.py"

sys.path.insert(0, str(SCRIPTS_DIR))
import browser_bbox_probe as bbp  # noqa: E402
import verify_evidence_ledger as vel  # noqa: E402
import verify_html_gates as vhg  # noqa: E402
import verify_report_gates as vrg  # noqa: E402

CSP = "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">"
HEAD = f'<!doctype html><html><head><meta charset="utf-8">{CSP}'


def _py(*args: str, timeout: float = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-B", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


class _TmpDirCase(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self._td.name)

    def tearDown(self) -> None:
        self._td.cleanup()

    def write(self, name: str, content: str | bytes, encoding: str = "utf-8") -> pathlib.Path:
        p = self.dir / name
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_text(content, encoding=encoding)
        return p

    def html_report(self, body: str, *, head_extra: str = "", **kw: object) -> dict:
        p = self.write("r.html", f"{HEAD}{head_extra}</head><body>{body}</body></html>")
        return vhg.audit_html_file(str(p), **kw)  # type: ignore[arg-type]

    def md_report(self, md: str, name: str = "r.md", encoding: str = "utf-8") -> dict:
        return vrg.audit_report(str(self.write(name, md, encoding=encoding)))

    def ledger_check(self, sources: list[dict], report_name: str, report: str, **kw: object) -> dict:
        lp = self.write("ledger.json", json.dumps({"sources": sources}))
        rp = self.write(report_name, report)
        return vel.verify_ledger(lp, [rp], **kw)  # type: ignore[arg-type]


def _gates(rep: dict, key: str = "errors") -> list[str]:
    return [e["gate"] for e in rep[key]]


# ---------------------------------------------------------------------------
# verify_html_gates.py
# ---------------------------------------------------------------------------


class TestHtmlThemes(_TmpDirCase):
    def test_ac_vrh_b1_unconditional_token_rule_rechecked_with_dark_tokens(self) -> None:
        style = """<style>:root { --paper:#FFFFFF; --ink:#111111; --card:#FFFFFF; }
        @media (prefers-color-scheme: dark) { :root { --paper:#000000; --ink:#EEEEEE; } }
        .callout { color: var(--ink); background: var(--card); }</style>"""
        rep = self.html_report('<p class="callout">x</p>', head_extra=style)
        self.assertEqual(rep["exit_code"], 2, rep["errors"])
        self.assertIn("css_rule_dark_wcag22", _gates(rep))
        self.assertTrue(any("1.16:1" in e["message"] for e in rep["errors"]))
        # A hard-coded rule is the same in both themes: reported once, by the light pass.
        hard = self.html_report(
            '<p class="b">x</p>',
            head_extra="<style>:root{--paper:#FFF;--ink:#111}@media (prefers-color-scheme: dark){:root{--paper:#000;--ink:#EEE}}"
            ".b{color:#777777;background:#FFFFFF}</style>",
        )
        self.assertEqual(_gates(hard), ["css_rule_light_wcag22"])

    def test_ac_vrh_b1_dark_override_of_same_selector_wins(self) -> None:
        style = """<style>:root { --paper:#FFFFFF; --ink:#111111; --card:#FFFFFF; }
        @media (prefers-color-scheme: dark) { :root { --paper:#000000; --ink:#EEEEEE; }
          .callout { background: #000000; } }
        .callout { color: var(--ink); background: var(--card); }</style>"""
        rep = self.html_report('<p class="callout">x</p>', head_extra=style)
        # The dark .callout rule comes first, so the later unconditional rule's background (#FFFFFF) wins in the
        # dark theme as well: Chrome computes #EEEEEE on #FFFFFF (experiments/limits-2026-12/loop/02-build/
        # cleanroom_r1/vrh_fix/pinned_ac_vrh_b1/chrome_result.txt). Updated to Chrome's result by user decision.
        self.assertEqual(rep["exit_code"], 2, rep["errors"])
        self.assertEqual(_gates(rep), ["css_rule_dark_wcag22"])
        self.assertIn("(#EEEEEE on #FFFFFF)", rep["errors"][0]["message"])

    def test_ac_vrh_b2_dark_page_background_from_unconditional_body_rule(self) -> None:
        style = """<style>:root { --ink:#111111; } body { background-color:#FFFFFF; color: var(--ink); }
        @media (prefers-color-scheme: dark) { :root { --ink:#EEEEEE; } }</style>"""
        rep = self.html_report("<p>x</p>", head_extra=style)
        self.assertEqual(rep["exit_code"], 2)
        self.assertIn("css_token_dark_wcag22", _gates(rep))
        self.assertEqual(rep["min_contrast_ratio"], 1.16)

    def test_ac_vrh_b25_translucent_background_composited_over_page(self) -> None:
        self.assertAlmostEqual(vhg.contrast_ratio("#767676", "rgba(0, 0, 0, 0.8)"), vhg.contrast_ratio("#767676", "#333333"), places=6)
        self.assertAlmostEqual(vhg.contrast_ratio("#767676", "rgba(0,0,0,0.8)", "#000000"), vhg.contrast_ratio("#767676", "#000000"), places=6)
        self.assertEqual(vhg.flatten_color("rgba(0,0,0,0.5)", "#FFFFFF"), "#808080")
        self.assertEqual(vhg.flatten_color("#123456", "#FFFFFF"), "#123456")
        style = "<style>:root{--paper:#FFFFFF;--ink:#111111} .badge{color:#767676;background-color:rgba(0, 0, 0, 0.8)}</style>"
        rep = self.html_report('<span class="badge">b</span>', head_extra=style, level="aa")
        self.assertEqual(rep["exit_code"], 2)
        self.assertIn("css_rule_light_wcag22", _gates(rep))
        self.assertIn("2.78:1", rep["errors"][0]["message"])


class TestHtmlSvg(_TmpDirCase):
    def svg(self, inner: str, vb: str = "0 0 200 60", attrs: str = "") -> str:
        return f'<svg viewBox="{vb}"{attrs}>{inner}</svg>'

    def test_ac_vrh_b3_negative_dy_moves_text_up(self) -> None:
        self.assertAlmostEqual(vhg._parse_px_size("-1.2em", 14.0, signed=True), -16.8)
        self.assertEqual(vhg._parse_px_size("-20", 14.0, signed=True), -20.0)
        self.assertEqual(vhg._parse_px_size("-20", 14.0), 14.0)  # a negative font-size is invalid
        self.assertEqual(vhg._parse_px_size(".5em", 10.0), 5.0)
        rep = self.html_report(self.svg('<text x="10" y="20" font-size="14" fill="#111111"><tspan x="10" dy="-1.2em">Top label</tspan></text>'))
        self.assertEqual(_gates(rep), ["svg_vertical_clip"])
        self.assertIn("y=[-8.7,", rep["errors"][0]["message"])
        left = self.html_report(self.svg('<text x="10" y="30" font-size="14" fill="#111111"><tspan dx="-20">Left</tspan></text>'))
        self.assertEqual(_gates(left), ["svg_horizontal_clip"])

    def test_ac_vrh_b4_tspan_without_x_continues_the_line(self) -> None:
        body = self.svg(
            '<text x="10" y="25" font-size="14" fill="#111111">Revenue grew<tspan font-weight="bold"> forty-two percent</tspan></text>',
            vb="0 0 200 40",
        ) + self.svg('<text x="10" y="25" font-size="14" fill="#111111">Revenue grew forty-two percent</text>', vb="0 0 200 40")
        rep = self.html_report(body)
        self.assertEqual(_gates(rep), ["svg_horizontal_clip", "svg_horizontal_clip"])
        self.assertIn("'Revenue grew forty-two percent'", rep["errors"][0]["message"])
        self.assertEqual(_gates(rep, "warnings"), [])  # one line, no false overlap
        # text-anchor applies to the whole chunk: a centred two-piece line stays centred and inside.
        mid = self.html_report(
            self.svg('<text x="100" y="25" font-size="14" text-anchor="middle" fill="#111111">Short<tspan> line</tspan></text>', vb="0 0 200 40")
        )
        self.assertEqual(mid["errors"], [])
        # A tspan with y but no x starts a new chunk where the previous text ended.
        cont = self.html_report(
            self.svg('<text x="10" y="20" font-size="12" fill="#111111">Wider first line here<tspan y="45">Second part go</tspan></text>')
        )
        self.assertEqual(_gates(cont), ["svg_horizontal_clip"])
        self.assertIn("'Second part go'", cont["errors"][0]["message"])
        alone = self.html_report(self.svg('<text x="10" y="20" font-size="12" fill="#111111">Second part go</text>'))
        self.assertEqual(alone["errors"], [])
        # A tspan with its own x and dy starts a new line (unchanged behaviour).
        lines = self.html_report(
            self.svg('<text font-size="14" fill="#111111"><tspan x="5" y="20">One</tspan><tspan x="5" dy="18">Two</tspan></text>')
        )
        self.assertEqual(lines["errors"], [])
        self.assertEqual(lines["warnings"], [])

    def test_ac_vrh_b5_default_and_currentcolor_fill_are_checked(self) -> None:
        bg = '<rect x="0" y="0" width="200" height="60" fill="#000000"/>'
        body = (
            self.svg(bg + '<text x="10" y="30" font-size="14">Default fill</text>')
            + self.svg(bg + '<text x="10" y="30" font-size="14" fill="currentColor">Current color</text>', attrs=' style="color:#000000"')
            + self.svg(bg + '<text x="10" y="30" font-size="14" fill="#000000">Explicit</text>')
        )
        rep = self.html_report(body)
        self.assertEqual(_gates(rep), ["svg_wcag_aaa"] * 3)
        self.assertTrue(all("1.00:1" in e["message"] for e in rep["errors"]))
        ok = self.html_report(self.svg(bg + '<text x="10" y="30" font-size="14" fill="currentColor">Light</text>', attrs=' style="color:#FFFFFF"'))
        self.assertEqual(ok["errors"], [])
        grad = self.html_report(self.svg('<text x="10" y="30" font-size="14" fill="url(#g)">Gradient</text>'))
        self.assertEqual(_gates(grad, "warnings"), ["svg_fill_unresolved"])

    def test_ac_vrh_b6_dark_theme_applied_to_svg_text(self) -> None:
        style = "<style>:root{--paper:#FFFFFF;--ink:#111111}@media (prefers-color-scheme: dark){:root{--paper:#000000;--ink:#EEEEEE}}</style>"
        body = self.svg('<rect x="0" y="0" width="200" height="60" fill="#FFFFFF"/><text x="10" y="30" font-size="14" style="fill: var(--ink)">Chart label</text>')
        rep = self.html_report(body, head_extra=style)
        self.assertEqual(rep["exit_code"], 2)
        self.assertEqual(_gates(rep), ["svg_wcag_aaa"])
        self.assertEqual(rep["errors"][0].get("theme"), "dark")
        self.assertTrue(rep["errors"][0]["message"].startswith("[dark] "))
        # A hard-coded failing label is reported once (light pass), not again for dark.
        hard = self.html_report(self.svg('<text x="10" y="30" font-size="14" fill="#BBBBBB">Pale</text>'), head_extra=style)
        self.assertEqual(len(hard["errors"]), 1)


class TestHtmlSecurity(_TmpDirCase):
    H = "onerror=document.body.dataset.pwned=1"

    def test_ac_vrh_b7_style_in_svg_and_noscript_are_parsed_like_a_browser(self) -> None:
        for body in (
            f'<svg viewBox="0 0 10 10"><style><img src=x {self.H}></style></svg>',
            f'<math><style><img src=x {self.H}></style></math>',
            f'<noscript><p title="</noscript><img src=x {self.H}>"></p></noscript>',
            f'<noscript><img src=x {self.H}></noscript>',
        ):
            with self.subTest(body=body):
                p = self.write("s.html", f'<!doctype html><html><head><meta charset="utf-8"></head><body>{body}</body></html>')
                rep = vhg.audit_html_file(str(p))
                self.assertEqual(rep["exit_code"], 1)
                self.assertIn("inline_handler", _gates(rep))
        # Child elements inside <math> do not end it; a <style> after </math> is raw text again.
        nested = self.html_report(f'<math><mi>x</mi><style><img src=x {self.H}></style></math>')
        self.assertIn("inline_handler", _gates(nested))
        after = self.html_report("<math></math><style>/* <img src=x onerror=1> */ p{color:#111}</style><p>x</p>")
        self.assertNotIn("inline_handler", _gates(after))
        # An ordinary SVG <style> sheet is still read as CSS and raises nothing.
        clean = self.html_report('<svg viewBox="0 0 100 40"><style>text { fill: #111111; }</style><text x="5" y="20" font-size="12">ok</text></svg>')
        self.assertEqual(clean["errors"], [])
        # A plain <style> in <head> keeps raw-text parsing: a '<' inside CSS is not markup.
        raw_css = self.html_report("<p>x</p>", head_extra="<style>/* <img src=x onerror=1> */ p { color: #111; }</style>")
        self.assertNotIn("inline_handler", _gates(raw_css))

    def test_ac_vrh_b8_every_external_fetch_is_reported(self) -> None:
        cases = {
            "srcset": ('<img src="data:image/png;base64,AAAA" srcset="a.png 1x, https://t.example/p.png 2x" alt="x">', "external_resource"),
            "style_attr": ('<p style="background-image:url(https://t.example/p.png)">x</p>', "external_css_resource"),
            "style_attr_entity": ('<p style="background:url(&quot;//t.example/p.png&quot;)">x</p>', "external_css_resource"),
            "protocol_relative_css": ("<style>p{background:url(//t.example/p.png)}</style><p>x</p>", "external_css_resource"),
            "import_protocol_relative": ('<style>@import "//t.example/a.css";</style><p>x</p>', "external_css_resource"),
            "video_poster": ('<video poster="https://t.example/p.png"></video>', "external_resource"),
            "audio_src": ('<audio src="https://t.example/a.mp3"></audio>', "external_resource"),
            "source_src": ('<video><source src="HTTPS://t.example/v.mp4"></video>', "external_resource"),
            "fe_image": ('<svg viewBox="0 0 10 10"><filter id="f"><feImage href="https://t.example/p.png"/></filter></svg>', "external_resource"),
            "frame": ('<frameset><frame src="https://t.example/"></frameset>', "external_resource"),
        }
        for name, (body, gate) in cases.items():
            with self.subTest(case=name):
                rep = self.html_report(body)
                self.assertEqual(rep["exit_code"], 1, rep["errors"])
                self.assertIn(gate, _gates(rep))
        long_url = "https://t.example/" + "a" * 120
        long_rep = self.html_report(f'<p style="background:url({long_url})">x</p>')
        self.assertTrue(long_rep["errors"][0]["message"].endswith(": " + long_url[:90]))
        frame = self.html_report('<frameset><frame src="local.html"></frameset>')
        self.assertIn("disallowed_tag", _gates(frame))
        # Links the reader follows are not resource loads.
        links = self.html_report('<p><a href="https://example.org/a">a</a> <img src="data:image/png;base64,AAAA" srcset="b.png 2x" alt="x"></p>')
        self.assertNotIn("external_resource", _gates(links))

    def test_ac_vrh_b9_csp_policy_is_parsed(self) -> None:
        def run(csp: str, require: bool) -> dict:
            p = self.write("c.html", f'<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{csp}"><title>t</title></head><body><p>x</p></body></html>')
            return vhg.audit_html_file(str(p), require_csp=require)

        bad = {
            "": "csp_empty_policy",
            " ; ": "csp_empty_policy",
            "default-src * 'unsafe-inline' 'unsafe-eval' data:; script-src *": "csp_permissive_script_src",
            "default-src 'none'; script-src 'self' https://cdn.example": "csp_permissive_script_src",
            "default-src 'none'; script-src 'unsafe-inline'": "csp_permissive_script_src",
            "style-src 'unsafe-inline'; img-src data:": "csp_no_script_restriction",
        }
        for csp, gate in bad.items():
            with self.subTest(csp=csp):
                strict = run(csp, True)
                self.assertEqual(strict["exit_code"], 1)
                self.assertEqual(_gates(strict), [gate])
                lax = run(csp, False)
                self.assertEqual(lax["exit_code"], 0)
                self.assertIn(gate, _gates(lax, "warnings"))
        for good in (
            "default-src 'none'; style-src 'unsafe-inline'",
            "script-src 'none'; default-src *",
            "default-src 'self'",
            "script-src 'sha256-abc=' 'nonce-xyz' 'report-sample'",
            "script-src 'none'; script-src *",  # the first occurrence of a directive wins
        ):
            with self.subTest(csp=good):
                self.assertEqual(run(good, True)["errors"], [])


class TestHtmlInputAndCli(_TmpDirCase):
    def test_ac_vrh_b12_bad_usage_exits_4(self) -> None:
        p = self.write("u.html", "<!doctype html><html><body><p>x</p></body></html>")
        for args in (
            (str(HTML_GATES), "--level", "xyz", str(p)),
            (str(HTML_GATES),),
            (str(REPORT_GATES), "--bogus", str(p)),
            (str(LEDGER_GATES), str(p)),
            (str(BBOX_PROBE), "--timeout", "abc", str(p)),
        ):
            with self.subTest(args=args[0]):
                r = _py(*args)
                self.assertEqual(r.returncode, 4, r.stderr)
                self.assertIn("error:", r.stderr)
        self.assertEqual(_py(str(HTML_GATES), "--help").returncode, 0)

    def test_ac_vrh_b13_non_utf8_input_and_bom(self) -> None:
        html_cp = self.write("k.html", '<!doctype html><html><head><meta charset="euc-kr"></head><body><p>매출 합계</p></body></html>', encoding="cp949")
        md_cp = self.write("k.md", "# 보고서\n\n| 항목 | 값 |\n| --- | ---: |\n| A | 1 |\n| B | 2 |\n| 합계 | 3 |\n", encoding="cp949")
        for script, path in ((HTML_GATES, html_cp), (REPORT_GATES, md_cp)):
            with self.subTest(script=script.name):
                r = _py(str(script), "--json", str(path))
                self.assertEqual(r.returncode, 4, r.stderr)
                rep = json.loads(r.stdout)["reports"][0]
                self.assertEqual(rep["errors"][0]["gate"], "input_not_utf8")
        ledger_bom = self.write("l.json", json.dumps({"sources": [{"source_id": "s1", "canonical_url": "https://example.org/a"}]}), encoding="utf-8-sig")
        rep_md = self.write("rep.md", "# R\n\nSee https://example.org/a\n", encoding="utf-8-sig")
        r = _py(str(LEDGER_GATES), "--ledger", str(ledger_bom), "--json", str(rep_md))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout)["cited_urls_checked"], 1)
        bad_ledger = self.write("bad.json", '{"sources": [}')
        r2 = _py(str(LEDGER_GATES), "--ledger", str(bad_ledger), "--json", str(rep_md))
        self.assertEqual(r2.returncode, 1)
        out2 = json.loads(r2.stdout)
        self.assertEqual((out2["errors"][0]["gate"], out2["status"], out2["error_count"]), ("ledger_parse", "FAIL", 1))
        self.assertEqual(out2["live_check"], {"enabled": False, "urls_checked": 0, "dois_checked": 0})
        cp_ledger = self.write("cp.json", '{"sources": [{"source_id": "출처"}]}', encoding="cp949")
        r3 = _py(str(LEDGER_GATES), "--ledger", str(cp_ledger), "--json", str(rep_md))
        self.assertEqual(r3.returncode, 4)
        out3 = json.loads(r3.stdout)
        self.assertEqual((out3["errors"][0]["gate"], out3["status"]), ("input_not_utf8", "ERROR"))
        cp_report = self.write("cp.md", "보고서 https://example.org/a\n", encoding="cp949")
        r4 = _py(str(LEDGER_GATES), "--ledger", str(ledger_bom), "--json", str(cp_report))
        self.assertEqual(r4.returncode, 4)
        # A UTF-8 BOM before an HTML report is fine.
        bom_html = self.write("b.html", f"{HEAD}</head><body><p>x</p></body></html>", encoding="utf-8-sig")
        self.assertEqual(vhg.audit_html_file(str(bom_html))["errors"], [])

    def test_ac_vrh_b11_browser_failure_is_a_reported_error_not_a_crash(self) -> None:
        p = self.write("b.html", f'{HEAD}</head><body><svg viewBox="0 0 100 40"><text x="5" y="20" font-size="10" fill="#111">ok</text></svg></body></html>')
        orig = bbp.find_chromium_binary
        bbp.find_chromium_binary = lambda: sys.executable  # a "browser" that exits at once
        try:
            rep = vhg.audit_html_file(str(p), browser_bbox=True, browser_timeout=2.0)
        finally:
            bbp.find_chromium_binary = orig
        self.assertEqual(rep["browser_bbox"], "ERROR")
        self.assertEqual(rep["exit_code"], 2)
        self.assertEqual(_gates(rep), ["browser_cdp_timeout"])
        self.assertEqual(rep["errors"][0]["category"], "svg")
        self.assertIn("2s", rep["errors"][0]["message"])

    def test_ac_vrh_b11_probe_crash_is_contained(self) -> None:
        p = self.write("b.html", f'{HEAD}</head><body><svg viewBox="0 0 100 40"><text x="5" y="20" font-size="10" fill="#111">ok</text></svg></body></html>')
        orig = bbp.probe_html_svg_bbox

        def boom(*_a: object, **_k: object) -> dict:
            raise OSError("socket died")

        bbp.probe_html_svg_bbox = boom  # type: ignore[assignment]
        try:
            rep = vhg.audit_html_file(str(p), browser_bbox=True)
        finally:
            bbp.probe_html_svg_bbox = orig
        self.assertEqual(rep["exit_code"], 2)
        self.assertEqual(_gates(rep), ["browser_probe_crash"])
        self.assertEqual((rep["errors"][0]["line"], rep["errors"][0]["category"]), (1, "svg"))


class TestBrowserProbe(_TmpDirCase):
    CLIPPED = '<!doctype html><html><head><meta charset="utf-8"></head><body><svg viewBox="0 0 100 40"><text x="10" y="25" font-size="14" fill="#111111">This label is far wider than the box</text></svg></body></html>'

    def test_ac_vrh_b28_missing_file_is_exit_4_without_a_browser(self) -> None:
        orig = bbp.find_chromium_binary
        bbp.find_chromium_binary = lambda: None
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(bbp.main([str(self.dir / "nope.html"), "--allow-missing", "--json"]), 4)
            res = bbp.probe_html_svg_bbox(str(self.dir / "nope.html"))
            self.assertEqual((res["status"], res["exit_code"], res["errors"][0]["gate"]), ("ERROR", 4, "file_exists"))
            self.assertEqual((res["errors"][0]["line"], res["errors"][0]["category"]), (1, "svg"))
            # An existing file with no browser is still SKIPPED (exit 0 only with --allow-missing).
            p = self.write("x.html", self.CLIPPED)
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(bbp.main([str(p), "--allow-missing"]), 0)
                self.assertEqual(bbp.main([str(p)]), 5)
        finally:
            bbp.find_chromium_binary = orig

    @unittest.skipUnless(bbp.find_chromium_binary(), "needs a local Chromium/Edge")
    def test_ac_vrh_b10_probe_measures_the_report_every_run(self) -> None:
        p = self.write("clip.html", self.CLIPPED)
        for i in range(3):
            res = bbp.probe_html_svg_bbox(str(p), timeout=20, expected_svgs=1)
            self.assertEqual((res["status"], res["exit_code"]), ("FAIL", 2), (i, res))
            self.assertEqual([e["gate"] for e in res["errors"]], ["browser_svg_clip"])
            self.assertEqual(res["svg_count"], 1)
        rep = vhg.audit_html_file(str(p), browser_bbox=True, browser_timeout=20, check_overlaps=False)
        self.assertEqual(rep["browser_bbox"], "FAIL")
        self.assertIn("browser_svg_clip", _gates(rep))

    @unittest.skipUnless(bbp.find_chromium_binary(), "needs a local Chromium/Edge")
    def test_ac_vrh_b10_no_document_or_missing_svgs_never_pass(self) -> None:
        p = self.write("clip.html", self.CLIPPED)
        orig_wait, orig_js = bbp._wait_for_document, bbp.SVG_INSPECT_JS
        try:
            bbp._wait_for_document = lambda ws, url, deadline: "about:blank"  # type: ignore[assignment]
            # 60 s, not 20: this is the first test that starts a real Chrome, and a cold start on the GitHub
            # Windows runner took over 20 s to open the CDP port (browser_cdp_timeout). A passing run is no slower.
            res = bbp.probe_html_svg_bbox(str(p), timeout=60)
            self.assertEqual((res["status"], res["exit_code"]), ("ERROR", 5))
            self.assertEqual(res["errors"][0]["gate"], "browser_document_timeout")
            bbp._wait_for_document = orig_wait
            bbp.SVG_INSPECT_JS = "[]"  # a measurement that finds no SVG
            res2 = bbp.probe_html_svg_bbox(str(p), timeout=60, expected_svgs=1)
            self.assertEqual(res2["status"], "FAIL")
            self.assertEqual([e["gate"] for e in res2["errors"]], ["browser_svg_count_mismatch"])
            self.assertEqual(res2["errors"][0]["line"], 1)
            self.assertEqual(res2["exit_code"], 2)
        finally:
            bbp._wait_for_document, bbp.SVG_INSPECT_JS = orig_wait, orig_js

    def test_ac_vrh_b10_browser_without_cdp_is_exit_5_not_pass(self) -> None:
        p = self.write("clip.html", self.CLIPPED)
        orig = bbp.find_chromium_binary
        bbp.find_chromium_binary = lambda: sys.executable  # starts, never opens a CDP port
        try:
            res = bbp.probe_html_svg_bbox(str(p), timeout=2.0)
        finally:
            bbp.find_chromium_binary = orig
        self.assertEqual((res["status"], res["exit_code"]), ("ERROR", 5))
        self.assertEqual([e["gate"] for e in res["errors"]], ["browser_cdp_timeout"])
        self.assertEqual(res["errors"][0]["line"], 1)

    def test_ac_vrh_b10_same_document_compares_decoded_urls(self) -> None:
        self.assertTrue(bbp._same_document("http://127.0.0.1:1/a%20b.html", "http://127.0.0.1:1/a b.html"))
        self.assertFalse(bbp._same_document("about:blank", "http://127.0.0.1:1/a.html"))
        self.assertFalse(bbp._same_document(None, "http://127.0.0.1:1/a.html"))


# ---------------------------------------------------------------------------
# verify_report_gates.py
# ---------------------------------------------------------------------------


def _md_table(rows: list[tuple[str, str]], header: tuple[str, str] = ("Item", "Value")) -> str:
    body = "\n".join(f"| {a} | {b} |" for a, b in rows)
    return f"# T\n\n| {header[0]} | {header[1]} |\n| :--- | ---: |\n{body}\n"


class TestReportTables(_TmpDirCase):
    def test_ac_vrh_b14_whole_number_totals_are_exact(self) -> None:
        rows = [(f"Site {i}", "10") for i in range(1, 11)]
        bad = self.md_report(_md_table(rows + [("Total", "104")]))
        self.assertEqual(bad["exit_code"], 2)
        self.assertIn("tol=0", bad["errors"][0]["message"])
        self.assertEqual(self.md_report(_md_table(rows + [("Total", "100")]))["errors"], [])
        self.assertEqual(self.md_report(_md_table([("A", "1"), ("B", "2"), ("Total", "4")]))["exit_code"], 2)
        # Rounded shares keep their half-unit slack ...
        self.assertEqual(self.md_report(_md_table([("A", "33.3%"), ("B", "33.3%"), ("C", "33.3%"), ("Total", "100.0%")]))["errors"], [])
        self.assertEqual(self.md_report(_md_table([("A", "33%"), ("B", "33%"), ("C", "33%"), ("Total", "100%")]))["errors"], [])
        self.assertEqual(self.md_report(_md_table([("A", "33.3%"), ("B", "33.3%"), ("C", "33.3%"), ("Total", "100.5%")]))["exit_code"], 2)
        # ... and a whole-number total marked as approximate ('≈') gets the rounding bound.
        self.assertEqual(self.md_report(_md_table([("A", "1,234"), ("B", "2,345"), ("Total", "≈ 3,580")]))["errors"], [])
        self.assertEqual(self.md_report(_md_table([("A", "1,234"), ("B", "2,345"), ("Total", "≈ 3,582")]))["exit_code"], 2)

    def test_ac_vrh_b15_markdown_emphasis_total_rows(self) -> None:
        base = [("North", "40"), ("South", "60")]
        for total in (("**Total**", "**150**"), ("**Total**", "150"), ("_Total_", "`150`"), ("*Sum*", "_150_")):
            with self.subTest(total=total):
                rep = self.md_report(_md_table(base + [total]))
                self.assertEqual(rep["exit_code"], 2)
                self.assertEqual(_gates(rep), ["table_total_mismatch"])
        self.assertEqual(self.md_report(_md_table(base + [("**Total**", "**100**")]))["errors"], [])
        self.assertEqual(vrg._strip_md_inline("**`7`**"), "7")
        self.assertEqual(vrg._strip_md_inline("**"), "**")

    def test_ac_vrh_b16_grand_total_after_subtotals(self) -> None:
        rows = [("서울", "10"), ("부산", "20"), ("소계", "30"), ("대구", "30"), ("광주", "40"), ("소계", "70")]
        bad = self.md_report(_md_table(rows + [("합계", "999")]))
        self.assertEqual(bad["exit_code"], 2)
        self.assertIn("computed sum=100", bad["errors"][0]["message"])
        self.assertEqual(self.md_report(_md_table(rows + [("합계", "100")]))["errors"], [])
        wrong_sub = [("A", "10"), ("B", "20"), ("Subtotal", "35"), ("C", "5"), ("Grand Total", "35")]
        rep = self.md_report(_md_table(wrong_sub))
        self.assertEqual(len(rep["errors"]), 1)
        self.assertIn("reported Total=35 vs computed sum=30", rep["errors"][0]["message"])
        # Two sections each closed by its own Total still reset between them.
        two = [("A", "1"), ("B", "2"), ("Total", "3"), ("C", "4"), ("D", "5"), ("Total", "9")]
        self.assertEqual(self.md_report(_md_table(two))["errors"], [])

    def test_ac_vrh_b17_units_and_accounting_negatives(self) -> None:
        cases = {
            "won": ([("A", "1,000원"), ("B", "2,000원")], "9,000원", "3,000원"),
            "people": ([("A", "10명"), ("B", "20명")], "90명", "30명"),
            "usd": ([("A", "10 USD"), ("B", "20 USD")], "90 USD", "30 USD"),
            # 150 fits no reading of "(20)"; 120 (= 100 + 20) is ambiguous since RV-vrh-F9 and is checked there.
            "accounting": ([("A", "100"), ("B", "(20)")], "150", "80"),
            "points": ([("A", "1.5%p"), ("B", "2.0%p")], "9.5%p", "3.5%p"),
        }
        for name, (body, wrong, right) in cases.items():
            with self.subTest(case=name):
                self.assertEqual(_gates(self.md_report(_md_table(body + [("Total", wrong)]))), ["table_total_mismatch"])
                self.assertEqual(self.md_report(_md_table(body + [("Total", right)]))["errors"], [])
        self.assertEqual(vrg._parse_decimal_cell("(20)"), (vrg.Decimal("-20"), False, 0))
        self.assertIsNone(vrg._parse_decimal_cell("(-20)"))
        self.assertIsNone(vrg._parse_decimal_cell("()"))
        mixed = self.md_report(_md_table([("A", "10 USD"), ("B", "20 EUR"), ("Total", "30 USD")]))
        self.assertEqual(mixed["errors"], [])
        self.assertEqual(_gates(mixed, "warnings"), ["table_column_unchecked"])
        self.assertIn("numeric Total '30 USD' not checked", mixed["warnings"][0]["message"])
        blank = self.md_report(_md_table([("A", "10"), ("B", "n/a"), ("Total", "10")]))
        self.assertEqual(_gates(blank, "warnings"), ["table_column_unchecked"])

    def test_ac_vrh_b18_colspan_and_gridspan(self) -> None:
        doc = """<!doctype html><html><body><table>
        <tr><th>Region</th><th>Product</th><th>Units</th></tr>
        <tr><td>North</td><td>Widget</td><td>40</td></tr>
        <tr><td>South</td><td>Gadget</td><td>60</td></tr>
        <tr><td colspan="2">Total</td><td>{t}</td></tr></table></body></html>"""
        bad = vrg.audit_report(str(self.write("t.html", doc.format(t="500"))))
        self.assertEqual(bad["exit_code"], 2)
        self.assertIn("col 'Units'", bad["errors"][0]["message"])
        self.assertEqual(vrg.audit_report(str(self.write("t.html", doc.format(t="100"))))["errors"], [])
        self.assertEqual(vrg._span_count("3"), 3)
        self.assertEqual(vrg._span_count("0"), 1)
        self.assertEqual(vrg._span_count("x"), 1)
        self.assertEqual(vrg._span_count(None), 1)
        self.assertEqual(vrg._span_count("1001"), 1)

        def tc(text: str, span: int = 1) -> str:
            pr = f'<w:tcPr><w:gridSpan w:val="{span}"/></w:tcPr>' if span > 1 else ""
            return f"<w:tc>{pr}<w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:tc>"

        rows = [["Region", "Product", "Units"], ["North", "Widget", "40"], ["South", "Gadget", "60"]]
        xml_rows = "".join("<w:tr>" + "".join(tc(c) for c in r) + "</w:tr>" for r in rows)
        xml_rows += "<w:tr>" + tc("Total", 2) + tc("500") + "</w:tr>"
        doc_xml = (
            '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body><w:tbl>{xml_rows}</w:tbl></w:body></w:document>"
        )
        dx = self.dir / "t.docx"
        with zipfile.ZipFile(dx, "w") as zf:
            zf.writestr("word/document.xml", doc_xml)
        rep = vrg.audit_report(str(dx))
        self.assertEqual(rep["exit_code"], 2)
        self.assertIn("col 'Units'", rep["errors"][0]["message"])

    def test_ac_vrh_b26_github_anchor_slugs(self) -> None:
        self.assertEqual(self.md_report("# Report\n\n## max_age\n\nSee [m](#max_age).\n")["errors"], [])
        self.assertEqual(self.md_report("# Overview\n\nSee [top](#overview).\n", encoding="utf-8-sig")["errors"], [])
        self.assertEqual(self.md_report("# _Intro_ and **bold**\n\nSee [i](#intro-and-bold).\n")["errors"], [])
        self.assertEqual(vrg._slugify_heading("snake_case_name"), "snake_case_name")
        broken = self.md_report("# Report\n\n## max_age\n\nSee [m](#maxage).\n")
        self.assertEqual(_gates(broken), ["md_broken_anchor"])


# ---------------------------------------------------------------------------
# verify_evidence_ledger.py
# ---------------------------------------------------------------------------


class TestLedgerGrounding(_TmpDirCase):
    REAL = {"source_id": "s1", "canonical_url": "https://example.org/real"}

    def test_ac_vrh_b19_hidden_url_forms_are_checked(self) -> None:
        for link in (
            '<a href="HTTPS://hallucinated.example/paper">x</a>',
            '<a href="https&#58;//hallucinated.example/paper">x</a>',
            '<a href="//hallucinated.example/paper">x</a>',
            '<a href=" //hallucinated.example/paper">x</a>',
        ):
            with self.subTest(link=link):
                res = self.ledger_check([self.REAL], "r.html", f'<p>{link} <a href="https://example.org/real">r</a></p>')
                self.assertEqual(res["exit_code"], 1)
                self.assertEqual(_gates(res), ["ungrounded_url"])
                self.assertIn("https://hallucinated.example/paper", res["errors"][0]["message"])
        md = self.ledger_check([self.REAL], "r.md", "See [x](//hallucinated.example/paper) and HTTPS://EXAMPLE.ORG/real\n")
        self.assertEqual(_gates(md), ["ungrounded_url"])
        self.assertEqual(md["cited_urls_checked"], 2)

    def test_ac_vrh_b20_grounded_citations_are_accepted(self) -> None:
        sources = [
            {"source_id": "s-doi", "doi": "10.1000/ABC.123", "canonical_url": "https://publisher.example/abc"},
            {"source_id": "s-lancet", "doi": "10.1016/S0140-6736(20)30183-5"},
            {"source_id": "s-q", "canonical_url": "https://stats.example/table?id=7&lang=en"},
        ]
        for body in (
            '<a href="https://doi.org/10.1000/ABC.123">doi</a>',
            '<a href="http://dx.doi.org/10.1000/abc.123">doi</a>',
            "<p>doi:10.1016/S0140-6736(20)30183-5</p>",
            "<p>(see 10.1016/S0140-6736(20)30183-5)</p>",
            '<a href="https://stats.example/table?id=7&amp;lang=en">table</a>',
        ):
            with self.subTest(body=body):
                res = self.ledger_check(sources, "r.html", f"<!doctype html><html><body>{body}</body></html>")
                self.assertEqual(res["errors"], [])
        self.assertEqual(vel._norm_url("HTTPS://Example.ORG/Path/"), "https://example.org/Path")
        self.assertEqual(vel._norm_url("https://www.doi.org/10.1/AB"), "https://doi.org/10.1/ab")
        self.assertEqual([m.group(1) for m in vel.DOI_RX.finditer("x 10.1002/(SICI)1097-4636 y")], ["10.1002/(SICI)1097-4636"])

    def test_ac_vrh_b21_conflict_disclosure_must_be_in_prose_next_to_the_citation(self) -> None:
        sources = [
            {"source_id": "a", "canonical_url": "https://stats-a.example/r", "authority_tier": 1, "conflict_group": "u"},
            {"source_id": "b", "canonical_url": "https://stats-b.example/r", "authority_tier": 1, "conflict_group": "u"},
        ]
        cite = '<p>Unemployment was 3.1% <a href="https://stats-a.example/r">[1]</a>. See also <a href="https://stats-b.example/r">[2]</a>.</p>'
        for body in (
            cite,
            cite + "<p>We used a different colour palette for charts.</p>",
            cite.replace("<p>", '<p class="cvs-note">', 1),
            '<style>.vs{color:#111}</style>' + cite,
            cite.replace("Unemployment", '<a href="https://example.org/vs-differ">x</a> Unemployment'),
        ):
            with self.subTest(body=body[:60]):
                extra = [{"source_id": "c", "canonical_url": "https://example.org/vs-differ"}]
                res = self.ledger_check(sources + extra, "r.html", f"<!doctype html><html><body>{body}</body></html>")
                self.assertEqual(res["exit_code"], 2)
                self.assertEqual(_gates(res), ["unsurfaced_tier1_conflict"])
        disclosed = (
            '<p>Agency A reports 3.1% <a href="https://stats-a.example/r">[1]</a> vs 3.4% from agency B '
            '<a href="https://stats-b.example/r">[2]</a>; the surveys differ in method.</p>'
        )
        self.assertEqual(self.ledger_check(sources, "r.html", disclosed)["errors"], [])
        split = (
            '<p>A: 3.1% <a href="https://stats-a.example/r">[1]</a>; the figures differ.</p>'
            '<p>B: 3.4% <a href="https://stats-b.example/r">[2]</a>.</p>'
        )
        self.assertEqual(_gates(self.ledger_check(sources, "r.html", split)), ["unsurfaced_tier1_conflict"])
        md = "# R\n\nA reports 3.1% (https://stats-a.example/r) and B 3.4% (https://stats-b.example/r): a discrepancy in survey design.\n"
        self.assertEqual(self.ledger_check(sources, "r.md", md)["errors"], [])
        md_far = "# R\n\nA 3.1% https://stats-a.example/r and B 3.4% https://stats-b.example/r\n\nThe palettes differ.\n"
        self.assertEqual(_gates(self.ledger_check(sources, "r.md", md_far)), ["unsurfaced_tier1_conflict"])
        uncited = self.ledger_check(sources, "r.md", "# R\n\nNo figures cited here.\n")
        self.assertEqual(_gates(uncited), ["unsurfaced_tier1_conflict"])
        uncited_ok = self.ledger_check(sources, "r.md", "# R\n\nThe two agencies' figures differ; see the appendix.\n")
        self.assertEqual(uncited_ok["errors"], [])
        tier2 = [dict(s, authority_tier=2) for s in sources]
        self.assertEqual(self.ledger_check(tier2, "r.html", cite)["errors"], [])

    def test_ac_vrh_b27_bad_authority_tier_is_a_ledger_error(self) -> None:
        for tier in (None, "Tier 1", "1a", True, 1.5):
            with self.subTest(tier=tier):
                res = self.ledger_check(
                    [{"source_id": "a", "canonical_url": "https://a.example/x", "authority_tier": tier, "conflict_group": "g"}],
                    "r.md",
                    "https://a.example/x\n",
                )
                self.assertEqual(res["exit_code"], 1)
                self.assertEqual(_gates(res), ["ledger_schema"])
        # A missing tier defaults to 2, so an untiered group is not a Tier-1 conflict.
        untiered = [
            {"source_id": "a", "canonical_url": "https://a.example/x", "conflict_group": "g"},
            {"source_id": "b", "canonical_url": "https://b.example/x", "conflict_group": "g"},
        ]
        self.assertEqual(self.ledger_check(untiered, "r.md", "https://a.example/x https://b.example/x\n")["errors"], [])
        self.assertEqual(vel._parse_tier("1"), 1)
        self.assertEqual(vel._parse_tier(1.0), 1)
        self.assertEqual(vel._parse_tier(" 2 "), 2)
        self.assertIsNone(vel._parse_tier(False))
        two = [
            {"source_id": "a", "canonical_url": "https://a.example/x", "authority_tier": "1", "conflict_group": "g"},
            {"source_id": "b", "canonical_url": "https://b.example/x", "authority_tier": 1.0, "conflict_group": "g"},
        ]
        self.assertEqual(_gates(self.ledger_check(two, "r.md", "https://a.example/x https://b.example/x\n")), ["unsurfaced_tier1_conflict"])

    def test_ac_vrh_b24_html_snapshot_excerpts_use_rendered_body_text(self) -> None:
        page = (
            '<!doctype html><html><head><title>Quarterly</title><meta name="description" content="Unemployment fell to 2.0% in 2025">'
            "<style>p::after{content:'styled away'}</style></head>"
            "<body><script>var tracker = 1;</script><style>/* inline css */</style><p>AT&amp;T&#8217;s revenue rose <b>4.2%</b> in 2025.</p><!-- draft: churn doubled --><p>Next paragraph.</p></body></html>"
        )
        snap = self.write("page.html", page)
        digest = hashlib.sha256(snap.read_bytes()).hexdigest()

        def check(quotes: list[str], local: str = "page.html") -> dict:
            src = {"source_id": "s1", "canonical_url": "https://news.example/a", "local_copy": local, "sha256": digest, "verbatim_excerpts": quotes}
            return self.ledger_check([src], "r.md", "https://news.example/a\n", check_excerpts=True)

        self.assertEqual(check(["AT&T’s revenue rose 4.2% in 2025.", "in 2025. Next paragraph."])["errors"], [])
        for markup_only in ("Unemployment fell to 2.0% in 2025", "churn doubled", "Quarterly", "styled away", "<b>4.2%</b>", "var tracker", "inline css"):
            with self.subTest(quote=markup_only):
                self.assertEqual(_gates(check([markup_only])), ["excerpt_not_in_source"])
        # </head> may be omitted: body text after <body> still counts, head text still does not.
        no_head_end = self.write("nohead.html", "<html><head><title>Head only</title><body><p>Body sentence here.</p></body></html>")
        digest = hashlib.sha256(no_head_end.read_bytes()).hexdigest()
        self.assertEqual(check(["Body sentence here."], "nohead.html")["errors"], [])
        self.assertEqual(_gates(check(["Head only"], "nohead.html")), ["excerpt_not_in_source"])
        # Non-HTML snapshots are still compared as raw text.
        txt = self.write("page.txt", "<b>raw</b> bytes")
        digest = hashlib.sha256(txt.read_bytes()).hexdigest()
        self.assertEqual(check(["<b>raw</b> bytes"], "page.txt")["errors"], [])


class TestLedgerLive(_TmpDirCase):
    def test_ac_vrh_b22_transient_results_are_not_cached(self) -> None:
        cache = self.dir / "cache.json"
        sources = [{"source_id": "s1", "canonical_url": "https://site.example/page"}]
        calls: list[str] = []

        def offline(url: str, method: str, timeout: float, headers: dict) -> tuple[int, str, bytes]:
            calls.append(url)
            return (404, url, b"") if "site.example" in url else (0, url, b"")

        def online(url: str, method: str, timeout: float, headers: dict) -> tuple[int, str, bytes]:
            calls.append(url)
            return 200, url, b""

        r1 = self.ledger_check(sources, "r.md", "https://site.example/page\n", check_live=True, cache_path=cache, http_fetcher=offline)
        self.assertEqual(_gates(r1, "warnings"), ["live_url_dead_wayback_unverified"])
        self.assertEqual(json.loads(cache.read_text(encoding="utf-8")), {})
        calls.clear()
        r2 = self.ledger_check(sources, "r.md", "https://site.example/page\n", check_live=True, cache_path=cache, http_fetcher=online)
        self.assertEqual(r2["warnings"], [])
        self.assertEqual(len(calls), 1)
        self.assertIn("url:https://site.example/page", json.loads(cache.read_text(encoding="utf-8")))
        calls.clear()
        self.ledger_check(sources, "r.md", "https://site.example/page\n", check_live=True, cache_path=cache, http_fetcher=online)
        self.assertEqual(calls, [])  # definitive "ok" is replayed
        # An old cache holding a transient verdict is ignored, not replayed.
        cache.write_text(json.dumps({"url:https://site.example/page": {"classification": "unreachable", "http_status": 0}}), encoding="utf-8")
        r3 = self.ledger_check(sources, "r.md", "https://site.example/page\n", check_live=True, cache_path=cache, http_fetcher=online)
        self.assertEqual(r3["warnings"], [])
        self.assertEqual(len(calls), 1)
        for status, cls in ((0, "unreachable"), (403, "bot_blocked"), (500, "http_error")):
            c: dict = {}
            res = vel._live_check_url("https://x.example/p", timeout=1, check_wayback=False, cache=c, fetcher=lambda u, m, t, h, s=status: (s, u, b""))
            self.assertEqual((res["classification"], c), (cls, {}))

    def test_ac_vrh_b23_doi_resolution_beyond_crossref(self) -> None:
        doi = "10.48550/arxiv.1706.03762"

        def fetcher_for(crossref: int, handle: int):
            seen: list[str] = []

            def f(url: str, method: str, timeout: float, headers: dict) -> tuple[int, str, bytes]:
                seen.append(url)
                return (crossref if "api.crossref.org" in url else handle), url, b""

            return f, seen

        f, seen = fetcher_for(404, 200)
        res = self.ledger_check([{"source_id": "a", "doi": doi}], "r.md", f"doi:{doi}\n", check_live=True, http_fetcher=f)
        self.assertEqual((res["exit_code"], res["errors"], res["warnings"]), (0, [], []))
        self.assertTrue(any(u.startswith("https://doi.org/api/handles/10.48550/") for u in seen))
        for crossref, handle in ((0, 0), (429, 429), (503, 503), (503, 0), (503, 300), (404, 0), (404, 503)):
            with self.subTest(crossref=crossref, handle=handle):
                f, _ = fetcher_for(crossref, handle)
                res = self.ledger_check([{"source_id": "a", "doi": doi}], "r.md", f"doi:{doi}\n", check_live=True, http_fetcher=f)
                self.assertEqual(res["exit_code"], 0)
                self.assertEqual(_gates(res, "warnings"), ["live_doi_unverified"])
        # (404, 0) moved to the unverified cases by RV-vrh-F3: doi.org unreachable is not "not found".
        for crossref, handle in ((404, 404), (503, 404)):
            with self.subTest(crossref=crossref, handle=handle):
                f, _ = fetcher_for(crossref, handle)
                res = self.ledger_check([{"source_id": "a", "doi": doi}], "r.md", f"doi:{doi}\n", check_live=True, http_fetcher=f)
                self.assertEqual(res["exit_code"], 1)
                self.assertEqual(_gates(res), ["live_doi_not_found"])
        c: dict = {}
        f, _ = fetcher_for(429, 0)
        self.assertEqual(vel._live_check_doi(doi, timeout=1, mailto=None, cache=c, fetcher=f)["classification"], "doi_unverified")
        self.assertEqual(c, {})
        f, _ = fetcher_for(200, 0)
        self.assertEqual(vel._live_check_doi(doi, timeout=1, mailto=None, cache=c, fetcher=f)["classification"], "ok")
        self.assertIn(f"doi:{doi}", c)


if __name__ == "__main__":
    unittest.main()
