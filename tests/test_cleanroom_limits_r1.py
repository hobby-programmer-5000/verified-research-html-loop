"""Regression tests for the clean-room review round 1 of the limits-2026-12 build (verify_html_gates.py).

Each test name carries the finding id from
experiments/limits-2026-12/loop/02-build/cleanroom_r1/vrh/review_vrh.md (triage: ../triage_r1.md), e.g.
`test_cr1_b1_...` for B1. Headless Chrome 158 ran or did not run each handler and computed each fill as the tests
expect (experiments/limits-2026-12/loop/02-build/cleanroom_r1/vrh_fix/parity_chrome_r2.py).

VRH_GATE_UNDER_TEST=<path to a verify_html_gates.py> runs the same tests against another copy of the gate (used to
show that they fail on the gate as it was before the fixes).
"""
from __future__ import annotations

import html.parser
import importlib.util
import os
import pathlib
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
_GATE = os.environ.get("VRH_GATE_UNDER_TEST")
if _GATE:
    _spec = importlib.util.spec_from_file_location("vhg_under_test", _GATE)
    vhg = importlib.util.module_from_spec(_spec)  # type: ignore[arg-type]
    _spec.loader.exec_module(vhg)  # type: ignore[union-attr]
else:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import verify_html_gates as vhg  # noqa: E402

CSP = "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">"
HEAD = f'<!doctype html><html><head><meta charset="utf-8">{CSP}<title>p</title>'
H = "onerror=document.body.dataset.pwned=1"
SVG_PAY = f"<style><img src=x {H}></style>"  # live when <style> is an SVG/MathML element (markup inside)
HTML_PAY = f'<style><a title="</style><img src=x {H}>"></a></style>'  # live when <style> is HTML raw text
TOK = ":root{--ink:#111111}@media (prefers-color-scheme: dark){:root{--ink:#EEEEEE}}"


def _gates(rep: dict, key: str = "errors") -> list[str]:
    return sorted({e["gate"] for e in rep[key]})


def _parse(markup: str):  # type: ignore[no-untyped-def]
    parser = vhg._ReportHTMLParser()
    parser.feed(markup)
    parser.close()
    return parser


def _tree(node) -> list:  # type: ignore[no-untyped-def]
    return [f"{c.ns}:{c.tag}" if not c.children else [f"{c.ns}:{c.tag}", _tree(c)] for c in node.children]


def _body(parser):  # type: ignore[no-untyped-def]
    return next(n for n in iter_nodes(parser.root) if n.tag == "body")


def _svg(text_attrs: str, *, rect_fill: str = "#F5F5F5", wrap_g: str = "") -> str:
    text = f'<text x="10" y="30" font-size="14"{text_attrs}>Label</text>'
    if wrap_g:
        text = f"<g{wrap_g}>{text}</g>"
    return f'<svg viewBox="0 0 200 60"><rect x="0" y="0" width="200" height="60" fill="{rect_fill}"/>{text}</svg>'


class _Case(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self._td.name)

    def tearDown(self) -> None:
        self._td.cleanup()

    def html(self, body: str, head_extra: str = "") -> dict:
        p = self.dir / "r.html"
        p.write_text(f"{HEAD}{head_extra}</head><body>{body}</body></html>", encoding="utf-8")
        return vhg.audit_html_file(str(p), check_links=False)

    def assert_handler(self, body: str, expected: bool = True) -> None:
        with self.subTest(body=body):
            self.assertEqual("inline_handler" in _gates(self.html(body)), expected)

    def svg_fails(self, rep: dict, theme: str | None = None) -> bool:
        return any(e["gate"] == "svg_wcag_aaa" and e.get("theme") == theme for e in rep["errors"])


class TestEndTagsInBody(_Case):
    """B1 / A2: HTML end tags follow the in-body rules, so foreign content stays open or closes as in Chrome."""

    def test_cr1_b1_any_other_end_tag_stops_at_special_element(self) -> None:
        # </span> walks svg -> div (special): the token is ignored, the svg stays open, <style> is SVG.
        self.assert_handler(f'<span><div><svg viewBox="0 0 1 1"></span>{SVG_PAY}')
        tree = _tree(_body(_parse(f'<body><span><div><svg></span><style></style></body>')))
        self.assertEqual(tree, [["html:span", [["html:div", [["svg:svg", ["svg:style"]]]]]]])

    def test_cr1_b1_block_end_tag_needs_element_in_scope(self) -> None:
        # </div> needs a div in scope; td is a scope marker, so the token is ignored and the svg stays open.
        self.assert_handler(f'<div><table><tbody><tr><td><svg viewBox="0 0 1 1"></div>{SVG_PAY}')
        # </li> uses list item scope: a td stops it as well.
        self.assert_handler(f'<ul><li><table><tbody><tr><td><svg viewBox="0 0 1 1"></li>{SVG_PAY}')

    def test_cr1_b1_body_and_html_end_tags_pop_nothing(self) -> None:
        self.assert_handler(f'<svg viewBox="0 0 1 1"></body>{SVG_PAY}')
        self.assert_handler(f'<svg viewBox="0 0 1 1"></html>{SVG_PAY}')

    def test_cr1_b1_heading_end_tag_closes_any_open_heading(self) -> None:
        self.assert_handler(f'<h2><svg viewBox="0 0 1 1"></h1>{HTML_PAY}')
        tree = _tree(_body(_parse("<body><h2>a</h1><p>b</p></body>")))
        self.assertEqual(tree, ["html:h2", "html:p"])

    def test_cr1_b1_scoped_end_tags_close_through_foreign_content(self) -> None:
        # Guards: these closed the svg before the fix as well and must keep doing so.
        self.assert_handler(f'<ul><li><svg viewBox="0 0 1 1"></li>{HTML_PAY}</ul>')
        self.assert_handler(f'<dl><dd><svg viewBox="0 0 1 1"></dd>{HTML_PAY}</dl>')
        self.assert_handler(f'<table><tbody><tr><td><svg viewBox="0 0 1 1"></tr>{HTML_PAY}</tbody></table>')

    def test_cr1_b1_optional_end_tags_still_close(self) -> None:
        """Guard: the parser does not close a <td>/<li> at the next start tag; table and list end tags still close
        every open cell or item (table scope, default scope), so later content is not nested inside them."""
        p = _parse('<body><table><tbody><tr><td>a<td>b</tr><tr><td>c</td></tr></tbody></table><p id="x">z</p></body>')
        self.assertEqual(next(n for n in _body(p).children if n.attrs.get("id") == "x").parent.tag, "body")
        p = _parse('<body><ul><li>a<li>b<span>c</ul><p id="x">z</p></body>')
        self.assertEqual(next(n for n in _body(p).children if n.attrs.get("id") == "x").parent.tag, "body")

    def test_cr1_b1_formatting_end_tags_run_the_adoption_agency_stack_steps(self) -> None:
        # <b><div><svg></b>: div is the furthest block; the second pass of the algorithm pops the svg.
        self.assert_handler(f'<b><div><svg viewBox="0 0 1 1"></b>{HTML_PAY}')
        self.assert_handler(f'<i><b><div><svg viewBox="0 0 1 1"></i>{HTML_PAY}')
        # the SVG desc is special too: the svg is removed from the stack, the desc stays current (HTML rules)
        self.assert_handler(f'<b>1<div>2<svg viewBox="0 0 1 1"><desc><span></b>{HTML_PAY}')
        # not in scope (td): ignored, the svg stays open
        self.assert_handler(f'<b><table><tbody><tr><td><svg viewBox="0 0 1 1"></b>{SVG_PAY}')
        tree = _tree(_body(_parse('<body><b><div><svg></b><p></p></body>')))
        self.assertEqual(tree, ["html:b", ["html:div", [["html:b", ["svg:svg"]], "html:p"]]])

    def test_cr1_b1_form_end_tag_removes_only_the_form(self) -> None:
        rep = self.html(f'<form><div><svg viewBox="0 0 1 1"></form>{SVG_PAY}</div>')
        self.assertIn("inline_handler", _gates(rep))

    def test_cr1_b1_template_end_tag_from_foreign_content(self) -> None:
        tree = _tree(_body(_parse('<body><template><svg><desc></template><p></p></body>')))
        self.assertEqual(tree, [["html:template", [["svg:svg", ["svg:desc"]]]], "html:p"])
        # Any other end tag that reaches the template from foreign content is ignored.
        tree = _tree(_body(_parse('<body><template><svg></div><g></g></svg></template></body>')))
        self.assertEqual(tree, [["html:template", [["svg:svg", ["svg:g"]]]]])


class TestIntegrationPointAndAttributes(_Case):
    def test_cr1_b2_annotation_xml_encoding_is_not_trimmed(self) -> None:
        self.assert_handler(f'<math><annotation-xml encoding=" text/html">{SVG_PAY}</annotation-xml></math>')
        node = vhg._Node("annotation-xml", {"encoding": "text/html "}, 1, "math")
        self.assertFalse(vhg._is_html_integration_point(node))
        node.attrs["encoding"] = "TEXT/Html"
        self.assertTrue(vhg._is_html_integration_point(node))
        self.assert_handler(f'<math><annotation-xml encoding="Text/HTML">{SVG_PAY}</annotation-xml></math>', False)

    def test_cr1_b2_annotation_xml_first_encoding_attribute_wins(self) -> None:
        self.assert_handler(f'<math><annotation-xml encoding="x" encoding="text/html">{SVG_PAY}</annotation-xml></math>')
        self.assert_handler(f'<math><annotation-xml encoding="text/html" encoding="x">{SVG_PAY}</annotation-xml></math>', False)

    def test_cr1_b3_duplicate_attributes_first_one_counts(self) -> None:
        rep = self.html('<a href="javascript:document.body.dataset.pwned=1" href="#x">x</a><p id="x">y</p>')
        self.assertIn("dangerous_uri", _gates(rep))
        rep = self.html('<img alt="" src="https://example.invalid/a.png" src="data:image/png;base64,AAAA">')
        self.assertIn("external_resource", _gates(rep))
        # The dropped second copy does not count.
        rep = self.html('<a href="#x" href="javascript:void(0)">x</a><p id="x">y</p>')
        self.assertNotIn("dangerous_uri", _gates(rep))
        self.assertEqual(_parse('<p id="a" id="b"></p>').all_ids, {"a"})


class TestTokenizerStates(_Case):
    """B7: self-closing raw-text elements in HTML, and <![CDATA[ in HTML content."""

    def test_cr1_b7_selfclosing_raw_text_elements_start_raw_text(self) -> None:
        for tag in ("style", "xmp", "noscript", "noembed", "noframes"):
            self.assert_handler(f'<{tag}/><a title="</{tag}><img src=x {H}>"></a>')
        self.assertEqual(_tree(_body(_parse(f"<body><style/><img src=x {H}></style><p></p></body>"))), ["html:style", "html:p"])

    def test_cr1_b7_selfclosing_rcdata_elements_audit_the_browser_reading(self) -> None:
        self.assert_handler(f'<title/><a title="</title><img src=x {H}>"></a>')
        self.assert_handler(f'<p>x</p><title/>t<a title="</TITLE ><img src=x {H}>"></a>')
        # textarea is a disallowed tag anyway; the reading after its end tag is audited the same way
        rep = self.html(f'<textarea/><a title="</textarea><img src=x {H}>"></a>')
        self.assertIn("inline_handler", _gates(rep))
        # No end tag: the browser reads the rest as text, nothing more to audit.
        self.assert_handler('<title/><a title="x">y</a>', False)
        # The finding carries the line of the <img> in the browser's reading.
        rep = self.html(f'<title/>\n\n<a title="</title>\n<img src=x {H}>"></a>')
        self.assertEqual([e["line"] for e in rep["errors"] if e["gate"] == "inline_handler"], [4])

    def test_cr1_b7_rcdata_second_readings_have_a_budget(self) -> None:
        rep = self.html("<p>x</p>" + "<title/>a</title>" * 12)
        self.assertIn("unaudited_rcdata_reading", _gates(rep))

    def test_cr1_b7_selfclosing_html_element_stays_open(self) -> None:
        self.assertEqual(_tree(_body(_parse("<body><div/><span></span></body>"))), [["html:div", ["html:span"]]])
        # <svg><desc><div/></desc>: </desc> reaches the open div (special) and is ignored, so <style> is HTML.
        self.assert_handler(f'<svg viewBox="0 0 1 1"><desc><div/></desc>{HTML_PAY}</svg>')
        # Foreign elements still honour "/>".
        self.assertEqual(_tree(_body(_parse("<body><svg><g/><rect/></svg></body>"))), [["svg:svg", ["svg:g", "svg:rect"]]])

    def test_cr1_b7_cdata_in_html_content_is_a_bogus_comment(self) -> None:
        self.assert_handler(f"<div><![CDATA[><img src=x {H}>]]></div>")
        # In SVG it is a CDATA section: text, not markup.
        self.assert_handler(f'<svg viewBox="0 0 1 1"><text><![CDATA[<img src=x {H}>]]></text></svg>', False)


class TestCssEscapesAndResources(_Case):
    def test_cr1_a3_escaped_import_string_and_at_keyword(self) -> None:
        for css in ('@import "\\68ttps://evil.example/x.css";', '@\\69mport "https://evil.example/x.css";',
                    "@import '//evil.example/x.css';"):
            with self.subTest(css=css):
                self.assertIn("external_css_resource", _gates(self.html("<p>x</p>", f"<style>{css}</style>")))

    def test_cr1_a3_escaped_media_at_keyword(self) -> None:
        rep = self.html(_svg(' fill="#EEEEEE"'), "<style>@\\6d edia screen{text{fill:#111111}}</style>")
        self.assertFalse(self.svg_fails(rep))

    def test_cr1_b8_network_urls_in_svg_presentation_attributes(self) -> None:
        for attr in ("fill", "stroke", "mask", "clip-path", "marker-start", "marker-end", "filter", "cursor"):
            with self.subTest(attr=attr):
                rep = self.html(f'<svg viewBox="0 0 10 10"><rect width="5" height="5" {attr}="url(https://evil.example/x.svg#a)"/></svg>')
                self.assertIn("external_css_resource", _gates(rep))
        rep = self.html('<svg viewBox="0 0 10 10"><rect width="5" height="5" fill="url(\\68ttps://evil.example/p#a)"/></svg>')
        self.assertIn("external_css_resource", _gates(rep))
        # Local references and HTML elements are fine.
        rep = self.html('<svg viewBox="0 0 10 10"><defs><linearGradient id="g"/></defs><rect width="5" height="5" fill="url(#g)"/></svg>'
                        '<div fill="url(https://evil.example/x)">d</div>')
        self.assertNotIn("external_css_resource", _gates(rep))


class TestDroppedRules(_Case):
    """B4: a rule or declaration a browser drops does not beat the presentation attribute."""

    def test_cr1_b4_print_media_rule_does_not_apply_on_screen(self) -> None:
        self.assertTrue(self.svg_fails(self.html(_svg(' fill="#EEEEEE"'), "<style>@media print{text{fill:#111111}}</style>")))
        self.assertFalse(self.svg_fails(self.html(_svg(' fill="#EEEEEE"'), "<style>@media screen{text{fill:#111111}}</style>")))
        self.assertFalse(self.svg_fails(self.html(_svg(' fill="#EEEEEE"'), "<style>@media not print{text{fill:#111111}}</style>")))

    def test_cr1_b4_undecidable_media_rule_only_may_apply(self) -> None:
        rep = self.html(_svg(' fill="#EEEEEE"'), "<style>@media (max-width: 600px){text{fill:#111111}}</style>")
        self.assertFalse(self.svg_fails(rep))
        self.assertIn("svg_fill_unresolved", _gates(rep, "warnings"))
        self.assertEqual(vhg._media_matches("(prefers-color-scheme: dark) and (min-width: 1px)", "light"), False)
        self.assertIsNone(vhg._media_matches("(prefers-color-scheme: dark) and (min-width: 1px)", "dark"))
        self.assertEqual(vhg._media_matches("not (prefers-color-scheme: dark)", "light"), True)

    def test_cr1_b4_selector_list_with_an_invalid_selector_is_dropped(self) -> None:
        for css in ("text, text:hovr{fill:#111111}", "text:not(:hovr){fill:#111111}", "text, text:nth-chlid(2){fill:#111111}"):
            with self.subTest(css=css):
                self.assertTrue(self.svg_fails(self.html(_svg(' fill="#EEEEEE"'), f"<style>{css}</style>")))
        self.assertFalse(self.svg_fails(self.html(_svg(' fill="#EEEEEE"'), "<style>text, text:hover{fill:#111111}</style>")))
        # A list member the gate cannot parse may be valid: the rule only may apply.
        rep = self.html(_svg(' fill="#EEEEEE"'), "<style>text, text:-moz-focusring{fill:#111111}</style>")
        self.assertEqual((self.svg_fails(rep), "svg_fill_unresolved" in _gates(rep, "warnings")), (False, True))

    def test_cr1_b4_invalid_declaration_values_are_dropped(self) -> None:
        small = _svg(' fill="#767676" font-size="12"', rect_fill="#FFFFFF").replace(' font-size="14"', "")
        self.assertTrue(self.svg_fails(self.html(small, "<style>text{font-size:24}</style>")))
        self.assertFalse(self.svg_fails(self.html(small, "<style>text{font-size:24px}</style>")))
        self.assertTrue(self.svg_fails(self.html(_svg(' fill="#EEEEEE"'), "<style>text{fill:111111}</style>")))
        self.assertTrue(self.svg_fails(self.html(_svg(' fill="#EEEEEE"'), "<style>text{fill:#12}</style>")))
        self.assertTrue(self.svg_fails(self.html(_svg(' fill="#EEEEEE" style="fill:bogus"'))))
        self.assertFalse(self.svg_fails(self.html(_svg(' fill="#EEEEEE"'), "<style>text{fill:darkslategray}</style>")))


class TestDarkThemeOrder(_Case):
    """B5: in the dark theme SVG text sees every rule in source order; light-only rules do not apply."""

    def _dark(self, css: str, body: str = "") -> tuple[bool, bool]:
        rep = self.html(body or _svg(""), f"<style>{TOK}{css}</style>")
        return self.svg_fails(rep), self.svg_fails(rep, "dark")

    def test_cr1_b5_earlier_dark_rule_loses_to_later_rule(self) -> None:
        self.assertEqual(self._dark("@media (prefers-color-scheme: dark){text{fill:#111111}} text{fill:var(--ink)}"), (False, True))
        self.assertEqual(
            self._dark("@media (prefers-color-scheme: dark){g text{fill:#111111}} svg text{fill:var(--ink)}", _svg("", wrap_g=" ")),
            (False, True),
        )
        self.assertEqual(
            self._dark("@media (prefers-color-scheme: dark){text{fill:#111111 !important}} text{fill:var(--ink) !important}"), (False, True)
        )
        # Control: a later dark rule still wins.
        self.assertEqual(self._dark("text{fill:var(--ink)} @media (prefers-color-scheme: dark){text{fill:#111111}}"), (False, False))

    def test_cr1_b5_light_scheme_rules_do_not_apply_in_dark(self) -> None:
        self.assertEqual(
            self._dark("text{fill:var(--ink)} @media (prefers-color-scheme: light){.t{fill:#111111}}", _svg(' class="t"')), (False, True)
        )
        th = vhg._extract_css_themes(TOK + "@media (prefers-color-scheme: light){.t{fill:#111111}}")
        self.assertEqual([s for s, _ in th["dark_all"]], [":root", ":root"])


class TestBackgroundRectAlternatives(_Case):
    def test_cr1_b6_may_match_rule_on_canvas_rect_is_reported(self) -> None:
        rep = self.html(_svg(' fill="#EEEEEE"', rect_fill="#111111"), "<style>svg:has(text) rect{fill:#FFFFFF}</style>")
        self.assertEqual((rep["exit_code"], _gates(rep, "warnings")), (0, ["svg_fill_unresolved"]))
        self.assertIn("#111111 or #FFFFFF", next(w["message"] for w in rep["warnings"] if w["gate"] == "svg_fill_unresolved"))

    def test_cr1_b6_may_match_rule_on_local_rect_is_reported(self) -> None:
        body = ('<svg viewBox="0 0 200 60"><rect x="0" y="0" width="200" height="60" fill="#FFFFFF"/>'
                '<g class="badge"><rect x="0" y="10" width="120" height="30" fill="#111111"/>'
                '<text x="10" y="30" font-size="14" fill="#EEEEEE">Label</text></g></svg>')
        rep = self.html(body, "<style>.badge:has(text) rect{fill:#FFFFFF}</style>")
        self.assertEqual((rep["exit_code"], _gates(rep, "warnings")), (0, ["svg_fill_unresolved"]))
        # Both possible backgrounds fail: still an error.
        rep = self.html(body.replace('fill="#111111"', 'fill="#F5F5F5"'), "<style>.badge:has(text) rect{fill:#FFFFFF}</style>")
        self.assertIn("svg_wcag_aaa", _gates(rep))
        # A see-through alternative leaves the background below as a possibility.
        rep = self.html(body, "<style>.badge:has(text) rect{fill:none}</style>")
        self.assertIn("svg_fill_unresolved", _gates(rep, "warnings"))


class TestMutantInputs(_Case):
    """B9: inputs that kill the surviving mutants m01, m04 (m06 is killed by the B2 tests)."""

    def test_cr1_b9_m04_foreign_walk_stops_at_first_html_element(self) -> None:
        # Guard (passes before the fixes too): </div> reaches the html div only through an SVG desc, so it is
        # handled by the HTML rules from the current node and ignored at the desc; the inner svg stays open.
        self.assert_handler(f'<div><svg viewBox="0 0 1 1"><desc><svg><g></div>{SVG_PAY}')

    def test_cr1_b9_m01_html_scope_markers_stop_p_end_tag(self) -> None:
        td = vhg._ReportHTMLParser()
        td.feed("<body><p><table><tbody><tr><td></p>x</td></tr></tbody></table></body>")
        td.close()
        cell = next(n for n in iter_nodes(td.root) if n.tag == "td")
        self.assertEqual([c.tag for c in cell.children], ["p"])
        tree = _tree(_body(_parse('<body><p><marquee></p>x</marquee><i></i></p></body>')))
        self.assertEqual(tree, [["html:p", [["html:marquee", ["html:p"]], "html:i"]]])


class TestCssWideKeywords(_Case):
    def test_cr1_b11_inherit_unset_initial_from_a_rule(self) -> None:
        dark_on_light_group = _svg(' fill="#111111"', wrap_g=' fill="#EEEEEE"')
        self.assertTrue(self.svg_fails(self.html(dark_on_light_group, "<style>text{fill:inherit}</style>")))
        self.assertTrue(self.svg_fails(self.html(dark_on_light_group, "<style>text{fill:unset}</style>")))
        self.assertTrue(self.svg_fails(self.html(_svg(' fill="#EEEEEE"', rect_fill="#111111"), "<style>text{fill:initial}</style>")))
        rep = self.html(dark_on_light_group, "<style>text{fill:inherit}</style>")
        self.assertNotIn("svg_fill_unresolved", _gates(rep, "warnings"))
        # font-size: initial is medium (16px): 4.6:1 grey text is not large, so it fails AAA.
        grey = _svg(' fill="#757575" font-size="30"', rect_fill="#FFFFFF").replace(' font-size="14"', "")
        self.assertFalse(self.svg_fails(self.html(grey)))
        self.assertTrue(self.svg_fails(self.html(grey, "<style>text{font-size:initial}</style>")))


class TestMutantSurvivorsRun1(_Case):
    """B9 follow-up: inputs that kill the killable survivors of the mutant smoke on the functions changed for
    B1-B11 (`vrh_fix/detached/mutants_run1.log`). Trees marked Chrome were confirmed by parity_chrome_r2.py."""

    def test_cr1_b9_mut_value_validation(self) -> None:
        v = vhg._valid_decl_value
        self.assertTrue(v("fill", "rgb(17, 17, 17)"))
        self.assertFalse(v("fill", "12px"))
        self.assertFalse(v("fill", "   "))
        self.assertFalse(v("color", "none"))
        self.assertTrue(v("fill", "none"))
        self.assertEqual((v("font-size", "0"), v("font-size", "24"), v("font-size", "2px"), v("font-size", "1.5em")),
                         (True, False, True, True))
        self.assertEqual((v("text-anchor", "middle"), v("text-anchor", "center")), (True, False))
        self.assertTrue(v("font-family", "serif"))  # properties the gate does not validate are kept

    def test_cr1_b9_mut_media_queries(self) -> None:
        mc, mm = vhg._media_condition, vhg._media_matches
        self.assertIsNone(mc("(prefers-color-scheme: dark", "dark"))  # unclosed
        self.assertIs(mc("(prefers-color-scheme: dark)and(min-width: 1px)", "light"), False)
        self.assertIsNone(mc("(prefers-color-scheme: dark) and (prefers-color-scheme: dark) or (prefers-color-scheme: light)", "light"))
        self.assertIs(mm("", "light"), True)
        self.assertIs(mm("print, ", "light"), False)
        self.assertIs(mm("screen and (prefers-color-scheme: dark)", "dark"), True)
        self.assertIs(mm("screen and (prefers-color-scheme: dark)", "light"), False)

    def test_cr1_b9_mut_css_themes(self) -> None:
        th = vhg._extract_css_themes('@import "https://e.example/x.css"; @media (prefers-color-scheme: light){.a{color:red}}'
                                     " .b{color:blue} @media print{.c{color:red}}"
                                     " @media (prefers-color-scheme: light), (min-width: 1px){.d{color:red}}"
                                     " @media (prefers-color-scheme: dark){.e{color:red}}")
        self.assertIn("https://e.example/x.css", th["external_urls"])
        self.assertFalse(any(u.startswith("@") for u in th["external_urls"]))
        self.assertEqual([sel for sel, _ in th["shared_rules"]], [".b", ".d"])
        self.assertIn(vhg.MAY_MATCH_KEY, th["shared_rules"][1][1])

    def test_cr1_b9_mut_selector_status(self) -> None:
        st = vhg._selector_status
        self.assertEqual(st("text::bogus"), "uncertain")
        self.assertEqual(st("text:not(.a)"), "ok")
        self.assertEqual(st("text:not(:-moz-whatever)"), "uncertain")
        self.assertEqual(st("svg text:hovr"), "invalid")

    def test_cr1_b9_mut_first_rule_may_match_over_attribute(self) -> None:
        # The first rule in the sheet (order 0) with specificity 0 only may apply: still an alternative.
        rep = self.html(_svg(' fill="#EEEEEE"'), "<style>@media (min-width: 1px){:where(text){fill:#111111}}</style>")
        self.assertEqual((rep["exit_code"], _gates(rep, "warnings")), (0, ["svg_fill_unresolved"]))

    def test_cr1_b9_mut_selfclosing_in_a_fragment(self) -> None:
        p = _parse(f"<style/><img src=x {H}></style><p></p>")
        self.assertNotIn("inline_handler", [e["gate"] for e in p.security_errors])

    def test_cr1_b9_mut_startendtag_flag_resets(self) -> None:
        # Without RCDATA in html.parser the gate emulates it for <title>; a "/>" tag before must not switch that off.
        from unittest import mock

        with mock.patch.object(html.parser.HTMLParser, "RCDATA_CONTENT_ELEMENTS", (), create=True):
            p = vhg._ReportHTMLParser()
            self.assertTrue(p._emulate_rcdata)
            p.feed(f"<body><br/><title><img src=x {H}></title><p></p></body>")
            p.close()
        self.assertNotIn("inline_handler", [e["gate"] for e in p.security_errors])

    def test_cr1_b9_mut_rcdata_reading_budget_boundary(self) -> None:
        doc = f'<body><p>x</p><title/><a title="</title><img src=x {H}>"></a></body>'
        for budget, gate in ((1, "inline_handler"), (0, "unaudited_rcdata_reading")):
            p = vhg._ReportHTMLParser(alt_budget=[budget])
            p.feed(doc)
            p.close()
            gates = [e["gate"] for e in p.security_errors]
            with self.subTest(budget=budget):
                self.assertIn(gate, gates)
                self.assertEqual("unaudited_rcdata_reading" in gates, budget == 0)
        p = vhg._ReportHTMLParser(alt_budget=[2])
        p.feed(doc)
        p.close()
        self.assertEqual(p._alt_budget, [1])

    def test_cr1_b9_mut_cdata_in_svg_and_html_children(self) -> None:
        # In SVG "<![CDATA[a>b<img ...>]]>" is text up to "]]>" (Chrome): the ">" after "a" does not end it.
        self.assert_handler(f'<svg viewBox="0 0 1 1"><text><![CDATA[a>b<img src=x {H}>]]></text></svg>', False)
        # An HTML element inside an SVG <desc>: the current node is HTML, so "<![CDATA[" is a bogus comment.
        self.assert_handler(f'<svg viewBox="0 0 1 1"><desc><span><![CDATA[><img src=x {H}>]]></span></desc></svg>')
        self.assertEqual(_tree(_body(_parse("<body><div><![CDATA[x>y]]></div><p></p></body>"))), ["html:div", "html:p"])

    def test_cr1_b9_mut_end_tags_at_the_current_node(self) -> None:
        cases = {
            "<body><template></template><p></p></body>": ["html:template", "html:p"],
            "<body><template><div></template><p></p></body>": [["html:template", ["html:div"]], "html:p"],
            "<body><div><form></form><p></p></div></body>": [["html:div", ["html:form", "html:p"]]],
            "<body><form><div></form><p></p></div><i></i></body>": [["html:form", [["html:div", ["html:p"]]]], "html:i"],
            "<body><b>x</b><i></i></body>": ["html:b", "html:i"],
            "<body><table><tbody><tr><td><table><caption></td><abbr></abbr></caption></table></td></tr></tbody></table></body>":
                [["html:table", [["html:tbody", [["html:tr", [["html:td", [["html:table", [["html:caption", ["html:abbr"]]]]]]]]]]]]],
        }
        for doc, tree in cases.items():
            with self.subTest(doc=doc):
                self.assertEqual(_tree(_body(_parse(doc))), tree)

    def test_cr1_b9_mut_list_item_scope_only_for_li(self) -> None:
        # </li> stops at the inner <ul> (list item scope): the svg stays open (Chrome ran the handler).
        self.assert_handler(f'<ul><li><ul><svg viewBox="0 0 1 1"></li>{SVG_PAY}')
        # </div> does not stop at <ul> (default scope): the svg is closed and <style> is HTML raw text again.
        self.assert_handler(f'<div><ul><svg viewBox="0 0 1 1"></div>{HTML_PAY}')

    def test_cr1_b9_mut_adoption_agency_inner_and_outer_loops(self) -> None:
        # Four formatting elements between <b> and the furthest block: three are cloned, the fourth only leaves the
        # stack (inner loop counter > 3). Tree as in Chrome.
        tree = _tree(_body(_parse("<body><b><i><u><s><em><div>x</b></body>")))
        self.assertEqual(tree, [["html:b", [["html:i", [["html:u", [["html:s", ["html:em"]]]]]]]],
                                ["html:u", [["html:s", [["html:em", [["html:div", ["html:b"]]]]]]]]])
        # One formatting element between: it is cloned, and the clone holds the furthest block.
        tree = _tree(_body(_parse("<body><b><i><div>x</b></div><abbr></abbr></body>")))
        self.assertEqual(tree, [["html:b", ["html:i"]], ["html:i", [["html:div", ["html:b"]], "html:abbr"]]])
        # Ten nested blocks: the outer loop runs 8 times (9 <b> elements in the tree, as in Chrome).
        p = _parse("<body><b>" + "<div>" * 10 + "x</b></body>")
        self.assertEqual(sum(1 for n in iter_nodes(p.root) if n.tag == "b"), 9)

    def test_cr1_b9_mut_clone_in_template_flag(self) -> None:
        # The <i> clone stays open after </div>: the svg is its child and is rendered unless inside a template.
        p = _parse('<body><b><i><div></b></div><svg viewBox="0 0 1 1"></svg>'
                   '<template><b><i><div></b></div><svg viewBox="0 0 1 1"></svg></template></body>')
        self.assertEqual([(s.in_template, s.parent.tag) for s in p.svgs], [(False, "i"), (True, "i")])


class TestPageLevelDarkOrder(_Case):
    """B5 for the page-level pair check (user decision on open item 1 of verification_vrh_r2.md): the dark pass
    reads one block per selector merged in source order; light-scheme rules do not apply in dark (Chrome:
    parity_chrome_r2.py cases `b5_page_*`)."""

    PAGE_TOK = ":root{--ink:#111111}@media (prefers-color-scheme: dark){:root{--ink:#EEEEEE}}"

    def _gates_for(self, css: str) -> list[str]:
        return _gates(self.html('<p class="c">x</p>', f"<style>{self.PAGE_TOK}{css}</style>"))

    def test_cr1_b5_page_dark_rule_before_unconditional_rule_loses(self) -> None:
        css = "@media (prefers-color-scheme: dark){.c{background:#000000}} .c{color:var(--ink);background:#FFFFFF}"
        self.assertEqual(self._gates_for(css), ["css_rule_dark_wcag22"])
        # Control: the same dark rule after the unconditional one wins (no error).
        css = ".c{color:var(--ink);background:#FFFFFF} @media (prefers-color-scheme: dark){.c{background:#000000}}"
        self.assertEqual(self._gates_for(css), [])
        # An !important declaration of the earlier dark rule still wins.
        css = "@media (prefers-color-scheme: dark){.c{background:#000000 !important}} .c{color:var(--ink);background:#FFFFFF}"
        self.assertEqual(self._gates_for(css), [])

    def test_cr1_b5_page_light_scheme_rule_not_applied_in_dark(self) -> None:
        css = ".c{color:var(--ink);background:#FFFFFF} @media (prefers-color-scheme: light){.c{color:#111111}}"
        self.assertEqual(self._gates_for(css), ["css_rule_dark_wcag22"])


def iter_nodes(node):  # type: ignore[no-untyped-def]
    yield node
    for ch in node.children:
        yield from iter_nodes(ch)


if __name__ == "__main__":
    unittest.main()
