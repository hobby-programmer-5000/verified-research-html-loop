"""Regression tests for the clean-room review of the 2026-12 audit fixes (RV-vrh-F1 .. RV-vrh-F11).

Each test names the review finding it pins. A finding that was a false positive (the gate rejected a correct
report) also keeps a test with the input that used to pass, next to a test that the real defect is still caught.
"""
from __future__ import annotations

import html.parser
import json
import pathlib
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
import browser_bbox_probe as bbp  # noqa: E402
import verify_evidence_ledger as vel  # noqa: E402
import verify_html_gates as vhg  # noqa: E402
import verify_report_gates as vrg  # noqa: E402

CSP = "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">"
HEAD = f'<!doctype html><html><head><meta charset="utf-8">{CSP}'
H = "onerror=document.body.dataset.pwned=1"
DARK = (
    "<style>:root{--paper:#FFFFFF;--ink:#111111}"
    "@media (prefers-color-scheme: dark){:root{--paper:#0B1020;--ink:#EEEEEE} body{background:var(--paper);color:var(--ink)}}"
    "body{background:var(--paper);color:var(--ink)}"
)
TIER1 = [
    {"source_id": "a", "canonical_url": "https://stats-a.example/r", "authority_tier": 1, "conflict_group": "u"},
    {"source_id": "b", "canonical_url": "https://stats-b.example/r", "authority_tier": 1, "conflict_group": "u"},
]
CITES = 'Agency A 3.1% <a href="https://stats-a.example/r">[1]</a> and agency B 3.4% <a href="https://stats-b.example/r">[2]</a>'


class _Case(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self._td.name)

    def tearDown(self) -> None:
        self._td.cleanup()

    def write(self, name: str, content: str) -> pathlib.Path:
        p = self.dir / name
        p.write_text(content, encoding="utf-8")
        return p

    def html(self, body: str, head_extra: str = "", **kw: object) -> dict:
        p = self.write("r.html", f"{HEAD}{head_extra}</head><body>{body}</body></html>")
        return vhg.audit_html_file(str(p), **kw)  # type: ignore[arg-type]

    def md(self, text: str) -> dict:
        return vrg.audit_report(str(self.write("r.md", text)))

    def ledger(self, sources: list[dict], name: str, report: str, **kw: object) -> dict:
        lp = self.write("ledger.json", json.dumps({"sources": sources}))
        return vel.verify_ledger(lp, [self.write(name, report)], **kw)  # type: ignore[arg-type]


def _gates(rep: dict, key: str = "errors") -> list[str]:
    return [e["gate"] for e in rep[key]]


def _table(rows: list[tuple[str, str]]) -> str:
    return "# T\n\n| Item | Value |\n| :--- | ---: |\n" + "\n".join(f"| {a} | {b} |" for a, b in rows) + "\n"


class TestForeignContent(_Case):
    def test_rv_vrh_f1_title_desc_textarea_in_svg_and_math_hold_live_markup(self) -> None:
        # Chrome runs every one of these handlers (checked with --dump-dom): an SVG <title>/<desc> is an HTML
        # integration point, and in <math> the <img> start tag breaks out of foreign content.
        for body in (
            f'<svg viewBox="0 0 10 10"><title><img src=x {H}></title></svg>',
            f'<svg viewBox="0 0 10 10"><desc><img src=x {H}></desc></svg>',
            f"<math><title><img src=x {H}></title></math>",
            f"<math><desc><img src=x {H}></desc></math>",
            f'<svg viewBox="0 0 10 10"><textarea><img src=x {H}></textarea></svg>',
            f"<math><mi>x</mi><textarea><img src=x {H}></textarea></math>",
        ):
            with self.subTest(body=body):
                rep = self.html(body)
                self.assertEqual(rep["exit_code"], 1)
                self.assertIn("inline_handler", _gates(rep))

    def test_rv_vrh_f1_html_rules_still_apply_at_integration_points(self) -> None:
        # Where a browser processes the tag as HTML, <style>/<title>/<textarea> are raw text again and the
        # <img> inside is inert (Chrome does not run these handlers).
        for body in (
            f'<svg viewBox="0 0 10 10"><desc><style><img src=x {H}></style></desc></svg>',
            f"<math><mi><style><img src=x {H}></style></mi></math>",
            f'<svg viewBox="0 0 10 10"><title><textarea><img src=x {H}></textarea></title></svg>',
        ):
            with self.subTest(body=body):
                self.assertNotIn("inline_handler", _gates(self.html(body)))
        # An HTML <title> is RCDATA: markup-looking text in it is not an element.
        rcdata = vhg.audit_html_file(str(self.write("t.html", f'<!doctype html><html><head><meta charset="utf-8"><title>&lt;b&gt; <img src=x {H}></title></head><body><p>x</p></body></html>')))
        self.assertNotIn("inline_handler", _gates(rcdata))
        # Breakout tags leave the SVG: the text after them is not SVG text.
        parser = vhg._ReportHTMLParser()
        parser.feed('<svg viewBox="0 0 10 10"><text>a</text><p>out</p></svg>')
        parser.close()
        self.assertEqual([c.tag for c in parser.svgs[0].children], ["text"])
        self.assertEqual(parser.svgs[0].children[0].ns, "svg")

    def test_rv_vrh_f1_same_result_on_html_parser_without_rcdata(self) -> None:
        # Older html.parser patch releases (CPython 3.12.10 on the Windows CI runner) have no
        # RCDATA_CONTENT_ELEMENTS and parse markup inside <title>/<textarea> as elements. Switch it off here so the
        # gate's own RCDATA handling is exercised on every Python.
        from unittest import mock

        with mock.patch.object(html.parser.HTMLParser, "RCDATA_CONTENT_ELEMENTS", (), create=True):
            parser = vhg._ReportHTMLParser()
            self.assertTrue(parser._emulate_rcdata)
            self.test_rv_vrh_f1_html_rules_still_apply_at_integration_points()
            # A live handler hidden in SVG/MathML foreign content is still found.
            rep = self.html(f'<svg viewBox="0 0 10 10"><title><img src=x {H}></title></svg>')
            self.assertIn("inline_handler", _gates(rep))
            # RCDATA text decodes character references, and <title/> does not swallow the rest of the page.
            parser = vhg._ReportHTMLParser()
            parser.feed("<html><head><title>a &amp; b</title></head><body><textarea/><p id=x>y</p></body></html>")
            parser.close()
            self.assertIn("x", parser.all_ids)
            head = next(c for c in parser.root.children[0].children if c.tag == "head")
            self.assertEqual("".join(head.children[0].text_parts), "a & b")


class TestSvgFillCascade(_Case):
    LABEL = '<text x="10" y="30" font-size="14">Label</text>'
    DARK_RECT = '<rect x="0" y="0" width="200" height="60" fill="#111111"/>'

    def test_rv_vrh_f2_descendant_and_child_selectors_resolve_the_fill(self) -> None:
        # These passed before the B5 fix and must pass again (review inputs).
        cases = {
            "axis_text_dark_theme": (f'<svg viewBox="0 0 200 60"><g class="axis">{self.LABEL}</g></svg>', DARK + ".axis text{fill:var(--ink)}</style>"),
            "chart_text_on_dark_rect": (f'<svg class="chart" viewBox="0 0 200 60">{self.DARK_RECT}{self.LABEL}</svg>', "<style>.chart text{fill:#FFFFFF}</style>"),
            "child_combinator_in_svg_style": (
                f'<svg viewBox="0 0 200 60"><style>g > text{{fill:#FFFFFF}} rect{{fill:#111111}}</style><rect x="0" y="0" width="200" height="60"/><g>{self.LABEL}</g></svg>',
                "",
            ),
            "id_on_ancestor": (f'<figure id="fig1"><svg viewBox="0 0 200 60">{self.DARK_RECT}{self.LABEL}</svg></figure>', "<style>#fig1 text{fill:#FFFFFF}</style>"),
            "specificity_beats_order": (
                f'<svg class="chart" viewBox="0 0 200 60">{self.DARK_RECT}{self.LABEL}</svg>',
                "<style>.chart text{fill:#FFFFFF} text{fill:#000000}</style>",
            ),
            "orchestrator_f2": (
                '<svg class="chart" viewBox="0 0 200 40" width="200" height="40"><text x="10" y="20" font-size="12">Label</text></svg>',
                "<style>:root{--fg:#111;--bg:#fff}@media (prefers-color-scheme: dark){:root{--fg:#eee;--bg:#111}}"
                "body{color:var(--fg);background:var(--bg)}.chart text{fill:var(--fg)}</style>",
            ),
        }
        for name, (body, style) in cases.items():
            with self.subTest(case=name):
                rep = self.html(body, style)
                self.assertEqual((rep["exit_code"], rep["errors"], rep["warnings"]), (0, [], []))

    def test_rv_vrh_f2_real_low_contrast_is_still_caught(self) -> None:
        cases = {
            "matched_rule_fails": "<style>.chart text{fill:#222222}</style>",
            "rule_for_other_class": "<style>.legend text{fill:#FFFFFF}</style>",
            "child_combinator_not_matching": "<style>svg > text{fill:#FFFFFF}</style>",
            "hover_only": "<style>.chart text:hover{fill:#FFFFFF}</style>",
        }
        for name, style in cases.items():
            with self.subTest(case=name):
                body = f'<svg class="chart" viewBox="0 0 200 60">{self.DARK_RECT}<g>{self.LABEL}</g></svg>'
                rep = self.html(body, style)
                self.assertEqual(_gates(rep), ["svg_wcag_aaa"])
                self.assertEqual(rep["exit_code"], 2)

    def test_rv_vrh_f2_fill_that_cannot_be_resolved_is_a_warning(self) -> None:
        # :has() cannot be evaluated statically: the label is black (fails) or white (passes).
        body = f'<svg class="chart" viewBox="0 0 200 60">{self.DARK_RECT}{self.LABEL}</svg>'
        rep = self.html(body, "<style>.chart:has(rect) text{fill:#FFFFFF}</style>")
        self.assertEqual(rep["errors"], [])
        self.assertEqual(_gates(rep, "warnings"), ["svg_fill_unresolved"])
        self.assertIn("#FFFFFF", rep["warnings"][0]["message"])
        # When every possible fill fails, it is still an error.
        both_bad = self.html(body, "<style>.chart:has(rect) text{fill:#222222}</style>")
        self.assertEqual(_gates(both_bad), ["svg_wcag_aaa"])
        # When every possible fill passes, nothing is reported.
        both_ok = self.html(body, "<style>.chart text{fill:#FFFFFF} .chart:has(rect) text{fill:#EEEEEE}</style>")
        self.assertEqual((both_ok["errors"], both_ok["warnings"]), ([], []))
        # A may-match rule of lower specificity than the matching rule cannot change the fill: still an error.
        outranked = self.html(body, "<style>#x.chart text, .chart.chart text{fill:#222222} .chart:has(rect) text{fill:#FFFFFF}</style>")
        self.assertEqual((_gates(outranked), outranked["warnings"]), (["svg_wcag_aaa"], []))
        # A selector the gate cannot parse may have any specificity, so it is always a possible alternative.
        unparsed = self.html(body, "<style>.chart text{fill:#222222} svg|text{fill:#FFFFFF}</style>")
        self.assertEqual((unparsed["errors"], _gates(unparsed, "warnings")), ([], ["svg_fill_unresolved"]))

    def test_rv_vrh_f2_selector_matcher(self) -> None:
        parser = vhg._ReportHTMLParser()
        parser.feed(
            '<html><body><div id="d" class="a b" data-k="x-y"><svg><g class="axis"><text>1</text><text class="t">2</text></g></svg></div></body></html>'
        )
        parser.close()
        g = parser.svgs[0].children[0]
        t1, t2 = g.children
        expect = {
            ".axis text": (True, True),
            "g > text": (True, True),
            "svg > text": (False, False),
            "div.a.b text": (True, True),
            "div.a.c text": (False, False),
            "#d text.t": (False, True),
            "text:first-child": (True, False),
            "text:last-child": (False, True),
            "text:nth-child(2n)": (False, True),
            "text:nth-child(odd)": (True, False),
            "text:not(.t)": (True, False),
            ":is(.axis, .legend) > text": (True, True),
            "text + text": (False, True),
            "text ~ .t": (False, True),
            "[data-k|=x] text": (True, True),
            "[data-k^=x] text": (True, True),
            "[data-k$=z] text": (False, False),
            "text::before": (False, False),
            "text:hover": (False, False),
            ":root text": (True, True),
            "text:nth-last-of-type(1)": (False, True),
            "text:nth-last-of-type(2)": (True, False),
            "g:has(.t) text": (None, None),
            "svg|text": (None, None),
        }
        for sel, (r1, r2) in expect.items():
            with self.subTest(selector=sel):
                self.assertEqual((vhg._selector_match(t1, sel)[0], vhg._selector_match(t2, sel)[0]), (r1, r2))
        self.assertEqual(vhg._selector_specificity("#d .axis > text:first-child"), (1, 2, 1))
        self.assertEqual(vhg._selector_specificity(":where(#d) text"), (0, 0, 1))
        self.assertEqual(vhg._selector_specificity(":not(#d, .x) text"), (1, 0, 1))
        self.assertEqual(vhg._selector_specificity("text.t[data-k]"), (0, 2, 1))
        self.assertEqual(vhg._selector_match(t1, "svg|text"), (None, vhg.UNKNOWN_SPECIFICITY))


class TestCspAndCssLeaks(_Case):
    def csp(self, policy: str) -> dict:
        p = self.write("c.html", f'<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{policy}"></head><body><p>x</p></body></html>')
        return vhg.audit_html_file(str(p), require_csp=True)

    def test_rv_vrh_f6_script_src_elem_and_attr_are_checked(self) -> None:
        bad = {
            "default-src 'none'; script-src-elem *": ["csp_permissive_script_src"],
            "default-src 'none'; script-src-attr 'unsafe-inline'": ["csp_permissive_script_src"],
            "script-src 'none'; script-src-elem https://cdn.example": ["csp_permissive_script_src"],
            "script-src-elem 'none'; style-src 'unsafe-inline'": ["csp_no_script_restriction"],
            "script-src-attr 'none'": ["csp_no_script_restriction"],
        }
        for policy, gates in bad.items():
            with self.subTest(policy=policy):
                rep = self.csp(policy)
                self.assertEqual((rep["exit_code"], _gates(rep)), (1, gates))
        self.assertIn("inline event handlers", self.csp("script-src-elem 'none'")["errors"][0]["message"])
        self.assertIn("script-src-elem allows *", self.csp("default-src 'none'; script-src-elem *")["errors"][0]["message"])
        for good in ("script-src-elem 'none'; script-src-attr 'none'", "default-src 'none'; script-src-attr 'none'", "script-src 'none'"):
            with self.subTest(policy=good):
                self.assertEqual(self.csp(good)["errors"], [])

    def test_rv_vrh_f7_image_set_and_css_escapes_are_found(self) -> None:
        cases = {
            "image_set_attr": "<p style=\"background-image:image-set('https://t.example/a.png' 1x)\">x</p>",
            "webkit_image_set": '<style>p{background-image:-webkit-image-set("//t.example/a.png" 1x, "b.png" 2x)}</style><p>x</p>',
            "image_set_url": '<style>p{background-image:image-set(url("https://t.example/a.png") 1x)}</style><p>x</p>',
            "escaped_scheme": "<style>p{background:url(\\68ttps://t.example/a.png)}</style><p>x</p>",
            "escaped_url_function": "<style>p{background:u\\72l(https://t.example/a.png)}</style><p>x</p>",
            "escaped_in_attr": '<p style="background:url(\\2f\\2ft.example/a.png)">x</p>',
        }
        for name, body in cases.items():
            with self.subTest(case=name):
                rep = self.html(body)
                self.assertEqual(rep["exit_code"], 1)
                self.assertIn("external_css_resource", _gates(rep))
                self.assertTrue(any("t.example/a.png" in e["message"] for e in rep["errors"]))
        local = self.html('<style>p{background-image:image-set("a.png" 1x, "data:image/png;base64,AAAA" 2x)}</style><p>x</p>')
        self.assertNotIn("external_css_resource", _gates(local))
        self.assertEqual(vhg._css_unescape("\\68ttps\\:\\0 x"), "https:�x")


class TestTemplateSvg(_Case):
    BODY = (
        '<svg viewBox="0 0 200 40"><text x="5" y="20" font-size="10" fill="#111">ok</text></svg>'
        '<template><svg viewBox="0 0 200 40"><text x="5" y="20" font-size="10" fill="#111">tpl</text></svg></template>'
    )

    def test_rv_vrh_f8_svg_inside_template_is_not_expected_in_the_browser(self) -> None:
        seen: list[object] = []
        orig = bbp.probe_html_svg_bbox

        def fake(path: str, timeout: float = 12.0, expected_svgs: int | None = None) -> dict:
            seen.append(expected_svgs)
            return {"status": "PASS", "errors": [], "warnings": []}

        bbp.probe_html_svg_bbox = fake  # type: ignore[assignment]
        try:
            rep = self.html(self.BODY, browser_bbox=True)
        finally:
            bbp.probe_html_svg_bbox = orig  # type: ignore[assignment]
        self.assertEqual(seen, [1])
        self.assertEqual(rep["errors"], [])
        self.assertEqual(rep["svg_count"], 2)  # both are still audited statically

    @unittest.skipUnless(bbp.find_chromium_binary(), "needs a local Chromium/Edge")
    def test_rv_vrh_f8_template_report_passes_the_real_browser_probe(self) -> None:
        rep = self.html(self.BODY, browser_bbox=True, browser_timeout=25.0)
        self.assertEqual((rep["browser_bbox"], rep["errors"]), ("PASS", []))


class TestParenthesisedNumbers(_Case):
    def test_rv_vrh_f9_footnote_style_numbers_are_not_a_mismatch(self) -> None:
        for rows in (
            [("A", "5"), ("B", "(1)"), ("Total", "6")],  # review input: (1) read as a plain number fits
            [("A", "5"), ("B", "(1)"), ("Total", "5")],  # (1) as a footnote marker with no value fits
            [("A", "100"), ("B", "(20)"), ("Total", "120")],
        ):
            with self.subTest(rows=rows):
                rep = self.md(_table(rows))
                self.assertEqual(rep["errors"], [])
                self.assertEqual(_gates(rep, "warnings"), ["table_column_unchecked"])
                self.assertIn("parenthesised", rep["warnings"][0]["message"])

    def test_rv_vrh_f9_accounting_reading_still_checked(self) -> None:
        for rows in ([("A", "100"), ("B", "(20)"), ("Total", "80")], [("A", "10"), ("B", "(30)"), ("Total", "(20)")]):
            with self.subTest(rows=rows):
                rep = self.md(_table(rows))
                self.assertEqual((rep["errors"], rep["warnings"]), ([], []))
        # A Total that fits no reading of the parentheses is a real error.
        for rows in ([("A", "100"), ("B", "(20)"), ("Total", "150")], [("A", "10"), ("B", "(30)"), ("Total", "(25)")]):
            with self.subTest(rows=rows):
                self.assertEqual(_gates(self.md(_table(rows))), ["table_total_mismatch"])


class TestLedgerFixes(_Case):
    def test_rv_vrh_f3_crossref_404_with_doi_org_unreachable_is_unverified(self) -> None:
        doi = "10.48550/arxiv.1706.03762"
        cache = self.dir / "cache.json"

        def fetcher(handle_status: int):
            def f(url: str, method: str, timeout: float, headers: dict) -> tuple[int, str, bytes]:
                return (404 if "api.crossref.org" in url else handle_status), url, b""

            return f

        for handle in (0, 503):
            with self.subTest(handle=handle):
                res = self.ledger([{"source_id": "a", "doi": doi}], "r.md", f"doi:{doi}\n", check_live=True, http_fetcher=fetcher(handle), cache_path=cache)
                self.assertEqual((res["exit_code"], res["errors"]), (0, []))
                self.assertEqual(_gates(res, "warnings"), ["live_doi_unverified"])
                self.assertEqual(json.loads(cache.read_text(encoding="utf-8")), {})
        ok = self.ledger([{"source_id": "a", "doi": doi}], "r.md", f"doi:{doi}\n", check_live=True, http_fetcher=fetcher(200), cache_path=cache)
        self.assertEqual((ok["exit_code"], ok["errors"], ok["warnings"]), (0, [], []))
        # A "not found" cached by the older rule (Crossref 404 only) is checked again, not replayed.
        cache.write_text(json.dumps({f"doi:{doi}": {"doi": doi, "http_status": 404, "classification": "doi_not_found", "handle_status": 0}}), encoding="utf-8")
        again = self.ledger([{"source_id": "a", "doi": doi}], "r.md", f"doi:{doi}\n", check_live=True, http_fetcher=fetcher(200), cache_path=cache)
        self.assertEqual(again["errors"], [])
        # doi.org answering 404 is still a final "not found" and is cached.
        cache.write_text("{}", encoding="utf-8")
        gone = self.ledger([{"source_id": "a", "doi": doi}], "r.md", f"doi:{doi}\n", check_live=True, http_fetcher=fetcher(404), cache_path=cache)
        self.assertEqual(_gates(gone), ["live_doi_not_found"])
        self.assertEqual(json.loads(cache.read_text(encoding="utf-8"))[f"doi:{doi}"]["handle_status"], 404)
        replay = self.ledger([{"source_id": "a", "doi": doi}], "r.md", f"doi:{doi}\n", check_live=True, http_fetcher=fetcher(200), cache_path=cache)
        self.assertEqual(_gates(replay), ["live_doi_not_found"])

    def test_rv_vrh_f4_table_cell_and_separate_callout_disclose_a_conflict(self) -> None:
        table = (
            "<table><tr><th>Source</th><th>Rate</th><th>Note</th></tr>"
            '<tr><td>Agency A <a href="https://stats-a.example/r">[1]</a></td><td>3.1%</td><td rowspan="2">Discrepancy: the surveys differ in method</td></tr>'
            '<tr><td>Agency B <a href="https://stats-b.example/r">[2]</a></td><td>3.4%</td></tr></table>'
        )
        aside = (
            '<p>Agency A: 3.1% <a href="https://stats-a.example/r">[1]</a>.</p><p>Agency B: 3.4% <a href="https://stats-b.example/r">[2]</a>.</p>'
            "<aside><h3>Discrepancy / Methodological Delta</h3><p>Agency A (3.1%) and Agency B (3.4%) differ because A uses a calendar year.</p></aside>"
        )
        div_callout = aside.replace("<aside>", '<div class="callout callout-warning">').replace("</aside>", "</div>")
        for name, body in (("table", table), ("aside", aside), ("div_callout", div_callout)):
            with self.subTest(case=name):
                self.assertEqual(self.ledger(TIER1, "r.html", f"<!doctype html><html><body>{body}</body></html>")["errors"], [])
        md = (
            "# R\n\nAgency A 3.1% https://stats-a.example/r\n\nAgency B 3.4% https://stats-b.example/r\n\n"
            "> **Discrepancy / Methodological Delta:** A uses a calendar year, B a fiscal year.\n"
        )
        self.assertEqual(self.ledger(TIER1, "r.md", md)["errors"], [])

    def test_rv_vrh_f4_unrelated_callouts_and_tables_still_fail(self) -> None:
        cites = f"<p>{CITES}.</p>"
        others = [{"source_id": "c", "canonical_url": "https://other.example/x", "authority_tier": 1, "conflict_group": "v"},
                  {"source_id": "d", "canonical_url": "https://other.example/y", "authority_tier": 1, "conflict_group": "v"}]
        bodies = {
            "aside_without_label": cites + "<aside><p>The two charts use different palettes.</p></aside>",
            "callout_for_another_group": cites + '<aside><p>Discrepancy: <a href="https://other.example/x">C</a> and <a href="https://other.example/y">D</a> differ.</p></aside>',
            "cue_in_another_table": "<table><tr><td>" + CITES + "</td></tr></table><table><tr><td>Fonts differ</td></tr></table>",
            "plain_paragraph_label": cites + "<p>Discrepancy notes are in the appendix.</p>",
        }
        for name, body in bodies.items():
            with self.subTest(case=name):
                res = self.ledger(TIER1 + others, "r.html", f"<!doctype html><html><body>{body}</body></html>")
                self.assertIn("unsurfaced_tier1_conflict", _gates(res))
                self.assertIn("'u'", next(e["message"] for e in res["errors"] if e["gate"] == "unsurfaced_tier1_conflict"))

    def test_rv_vrh_f5_markdown_link_destinations_are_decoded(self) -> None:
        real = [{"source_id": "s1", "canonical_url": "https://example.org/real"}]
        for md in (
            "See [x](https&#58;//hallucinated.example/p) and https://example.org/real\n",
            "See [x](https&colon;//hallucinated.example/p) and https://example.org/real\n",
            "See [x](https\\://hallucinated.example/p) and https://example.org/real\n",
            "See [x][r] and https://example.org/real\n\n[r]: https&#x3A;//hallucinated.example/p\n",
        ):
            with self.subTest(md=md):
                res = self.ledger(real, "r.md", md)
                self.assertEqual(_gates(res), ["ungrounded_url"])
                self.assertIn("https://hallucinated.example/p", res["errors"][0]["message"])
        amp = [{"source_id": "q", "canonical_url": "https://stats.example/t?id=7&lang=en"}]
        self.assertEqual(self.ledger(amp, "r.md", "See [t](https://stats.example/t?id=7&amp;lang=en)\n")["errors"], [])

    def test_rv_vrh_f10_hidden_text_is_not_a_disclosure(self) -> None:
        for wrap in (
            "<span hidden>{}</span>",
            '<span aria-hidden="true">{}</span>',
            '<span style="color:#000; display: none">{}</span>',
            '<span style="visibility:hidden">{}</span>',
            '<div hidden><p><b>{}</b></p></div>',
        ):
            with self.subTest(wrap=wrap):
                body = f"<p>{CITES}{wrap.format(' the figures differ')}.</p>"
                res = self.ledger(TIER1, "r.html", f"<!doctype html><html><body>{body}</body></html>")
                self.assertEqual(_gates(res), ["unsurfaced_tier1_conflict"])
        hidden_callout = f"<p>{CITES}.</p><aside hidden><h3>Discrepancy</h3><p>They differ.</p></aside>"
        self.assertEqual(_gates(self.ledger(TIER1, "r.html", hidden_callout)), ["unsurfaced_tier1_conflict"])
        visible = f'<p>{CITES}<span style="display:inline"> the figures differ</span>.</p>'
        self.assertEqual(self.ledger(TIER1, "r.html", visible)["errors"], [])
        # A source snapshot still keeps collapsed (hidden) text for excerpt checks.
        self.assertIn("folded", vel._html_visible_text("<body><p>a</p><div hidden><p>folded</p></div></body>"))


class TestCoverageGaps(_Case):
    """RV-vrh-F11: lines the first fix changed without a test that fails when they break."""

    def test_rv_vrh_f11_hard_coded_failing_pair_is_reported_once_across_themes(self) -> None:  # mutant M37
        dark = "<style>:root{--paper:#FFFFFF;--ink:#111111}@media (prefers-color-scheme: dark){:root{--paper:#000000;--ink:#EEEEEE}}</style>"
        body = '<svg viewBox="0 0 200 60"><rect x="0" y="0" width="200" height="60" fill="#FFFFFF"/><text x="10" y="30" font-size="14" fill="#999999">Pale</text></svg>'
        rep = self.html(body, dark)
        self.assertEqual(_gates(rep), ["svg_wcag_aaa"])
        self.assertNotIn("theme", rep["errors"][0])

    def test_rv_vrh_f11_current_color_comes_from_the_body_color(self) -> None:  # mutant M40
        style = "<style>body{color:#EEEEEE;background:#111111}</style>"
        body = '<svg viewBox="0 0 200 60"><text x="10" y="30" font-size="14" fill="currentColor">Label</text></svg>'
        self.assertEqual(self.html(body, style)["errors"], [])
        dim = self.html(body, "<style>body{color:#333333;background:#111111}</style>")
        self.assertEqual([g for g in _gates(dim) if g.startswith("svg")], ["svg_wcag_aaa"])
        self.assertIn("#333333", dim["errors"][0]["message"])

    def test_rv_vrh_f11_cue_inside_a_bare_markdown_url_does_not_count(self) -> None:  # mutant M41
        sources = [
            {"source_id": "a", "canonical_url": "https://stats-a.example/vs/differ", "authority_tier": 1, "conflict_group": "u"},
            {"source_id": "b", "canonical_url": "https://stats-b.example/r", "authority_tier": 1, "conflict_group": "u"},
        ]
        md = "# R\n\nA 3.1% https://stats-a.example/vs/differ and B 3.4% https://stats-b.example/r\n"
        self.assertEqual(_gates(self.ledger(sources, "r.md", md)), ["unsurfaced_tier1_conflict"])
        link = "# R\n\nA 3.1% [a](https://stats-a.example/vs/differ) and B 3.4% [b](https://stats-b.example/r)\n"
        self.assertEqual(_gates(self.ledger(sources, "r.md", link)), ["unsurfaced_tier1_conflict"])

    @unittest.skipUnless(bbp.find_chromium_binary(), "needs a local Chromium/Edge")
    def test_rv_vrh_f11_probe_stops_before_measuring_when_the_report_never_loaded(self) -> None:  # mutant M27
        p = self.write("c.html", '<!doctype html><html><body><svg viewBox="0 0 10 10"><text x="0" y="8">t</text></svg></body></html>')
        orig = bbp._wait_for_document
        bbp._wait_for_document = lambda ws, url, deadline: "about:blank"  # type: ignore[assignment]
        try:
            res = bbp.probe_html_svg_bbox(str(p), timeout=20)
        finally:
            bbp._wait_for_document = orig  # type: ignore[assignment]
        self.assertEqual((res["status"], res["exit_code"]), ("ERROR", 5))
        self.assertIn("never loaded the report", res["errors"][0]["message"])
        self.assertIn("about:blank", res["errors"][0]["message"])


if __name__ == "__main__":
    unittest.main()
