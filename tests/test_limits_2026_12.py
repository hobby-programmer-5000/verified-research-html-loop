"""Tests for the limits-2026-12 run of verify_html_gates.py (AC-L9-1 .. AC-L9-6, AC-L10-1 .. AC-L10-6).

L9: an SVG presentation attribute (fill="...", font-size="...") ranks below every author CSS rule, as in browsers
(SVG 2 styling, CSS Cascade 5). L10: end tags in foreign content follow the WHATWG tree-construction rules, so
`</p>` and `</br>` break out of <svg>/<math> the way Chrome does.

Each sample named in a test (A-C, E-J) is a page from the research probe
(experiments/limits-2026-12/loop/01-research/probes/probe_vrh.py); Chrome 158 built the trees and ran or did not
run the handlers as the tests expect.
"""
from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
import verify_html_gates as vhg  # noqa: E402

CSP = "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">"
HEAD = f'<!doctype html><html><head><meta charset="utf-8">{CSP}<title>p</title>'
H = "onerror=document.body.dataset.pwned=1"
DARK_RECT = '<rect x="0" y="0" width="200" height="60" fill="#111111"/>'


def _svg(text_attrs: str, *, svg_attrs: str = "", inner: str = "", rect: str = DARK_RECT) -> str:
    return f'<svg{svg_attrs} viewBox="0 0 200 60">{rect}{inner}<text id="t" x="10" y="30" font-size="14"{text_attrs}>Label</text></svg>'


def _gates(rep: dict, key: str = "errors") -> list[str]:
    return [e["gate"] for e in rep[key]]


def _parse(markup: str) -> vhg._ReportHTMLParser:
    parser = vhg._ReportHTMLParser()
    parser.feed(markup)
    parser.close()
    return parser


def _find(node: vhg._Node, pred) -> vhg._Node | None:  # type: ignore[no-untyped-def]
    if pred(node):
        return node
    for ch in node.children:
        hit = _find(ch, pred)
        if hit is not None:
            return hit
    return None


def _by_id(parser: vhg._ReportHTMLParser, dom_id: str) -> vhg._Node:
    node = _find(parser.root, lambda n: n.attrs.get("id") == dom_id)
    assert node is not None, dom_id
    return node


class _Case(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self._td.name)

    def tearDown(self) -> None:
        self._td.cleanup()

    def html(self, body: str, head_extra: str = "") -> dict:
        p = self.dir / "r.html"
        p.write_text(f"{HEAD}{head_extra}</head><body>{body}</body></html>", encoding="utf-8")
        return vhg.audit_html_file(str(p))

    def assert_clean(self, rep: dict) -> None:
        self.assertEqual((rep["exit_code"], rep["errors"], rep["warnings"]), (0, [], []))

    def assert_contrast_fail(self, rep: dict) -> None:
        self.assertEqual((_gates(rep), rep["exit_code"]), (["svg_wcag_aaa"], 2))


# ---------------------------------------------------------------------------------------------------------------
# L9: presentation attributes vs author CSS
# ---------------------------------------------------------------------------------------------------------------


class TestPresentationAttributeCascade(_Case):
    def test_ac_l9_1_sample_a_css_rule_beats_dark_attribute(self) -> None:
        """AC-L9-1: Chrome paints sample A's label white (the rule wins), so there is no contrast error."""
        rep = self.html(_svg(' fill="#111111"'), "<style>text{fill:#FFFFFF}</style>")
        self.assertNotIn("svg_wcag_aaa", _gates(rep))
        self.assert_clean(rep)

    def test_ac_l9_2_samples_b_and_c_rule_beats_light_attribute(self) -> None:
        """AC-L9-2: samples B and C paint #222222 on #111111 in Chrome; a specificity-0 rule still wins."""
        cases = {
            "B_descendant_rule": (_svg(' fill="#FFFFFF"', svg_attrs=' class="chart"'), "<style>.chart text{fill:#222222}</style>"),
            "C_where_rule": (_svg(' fill="#FFFFFF"'), "<style>:where(text){fill:#222222}</style>"),
            "universal_rule": (_svg(' fill="#FFFFFF"'), "<style>*{fill:#222222}</style>"),
        }
        for name, (body, style) in cases.items():
            with self.subTest(case=name):
                rep = self.html(body, style)
                self.assert_contrast_fail(rep)
                self.assertIn("#222222", rep["errors"][0]["message"])

    def test_ac_l9_3_inline_beats_rule_beats_attribute_beats_inheritance(self) -> None:
        """AC-L9-3: inline style > matching rule > presentation attribute > inherited value."""
        ok = {
            "inline_beats_rule_and_attr": (_svg(' fill="#222222" style="fill:#FFFFFF"'), "<style>#t{fill:#222222}</style>"),
            "attribute_used_without_rule": (_svg(' fill="#FFFFFF"'), ""),
            "rule_for_other_element_ignored": (_svg(' fill="#FFFFFF"'), "<style>circle{fill:#222222}</style>"),
            "inherited_from_group_attribute": (_svg("", inner="").replace("<text", '<g fill="#FFFFFF"><text').replace("</text>", "</text></g>"), ""),
            "inherited_from_group_rule": (_svg("").replace("<text", "<g><text").replace("</text>", "</text></g>"), "<style>g{fill:#FFFFFF}</style>"),
        }
        for name, (body, style) in ok.items():
            with self.subTest(case=name):
                self.assert_clean(self.html(body, style))
        bad = {
            "inline_dark_beats_light_rule": (_svg(' style="fill:#222222"'), "<style>#t{fill:#FFFFFF}</style>"),
            "rule_dark_beats_light_attr": (_svg(' fill="#FFFFFF"'), "<style>text{fill:#222222}</style>"),
            "attribute_dark_without_rule": (_svg(' fill="#222222"'), ""),
            "inherited_dark_group_attribute": (_svg("").replace("<text", '<g fill="#222222"><text').replace("</text>", "</text></g>"), ""),
            # The group's own rule beats the group's attribute, and the text inherits the result.
            "group_rule_beats_group_attribute": (
                _svg("").replace("<text", '<g fill="#FFFFFF"><text').replace("</text>", "</text></g>"),
                "<style>g{fill:#222222}</style>",
            ),
        }
        for name, (body, style) in bad.items():
            with self.subTest(case=name):
                self.assert_contrast_fail(self.html(body, style))

    def test_ac_l9_3_candidate_ranking_unit(self) -> None:
        """AC-L9-3: _node_style_candidates ranks inline > rule > attribute; with none it returns no value."""
        parser = _parse('<svg><text id="a" fill="#010101" style="fill:#020202">x</text><text id="b" fill="#010101">y</text><text id="c">z</text></svg>')
        a, b, c = (_by_id(parser, i) for i in "abc")
        rules = [("text", {"fill": "#030303"})]
        self.assertEqual(vhg._node_style_candidates(a, "fill", {}, rules), ("#020202", []))
        self.assertEqual(vhg._node_style_candidates(b, "fill", {}, rules), ("#030303", []))
        self.assertEqual(vhg._node_style_candidates(b, "fill", {}, []), ("#010101", []))
        self.assertEqual(vhg._node_style_candidates(c, "fill", {}, []), (None, []))
        # A rule with a var() token is resolved like the attribute was.
        self.assertEqual(vhg._node_style_candidates(b, "fill", {"--x": "#040404"}, [("text", {"fill": "var(--x)"})]), ("#040404", []))

    def test_ac_l9_3_attribute_counts_only_on_svg_elements(self) -> None:
        """AC-L9-3 (design step 4): a fill attribute on an HTML element is not a presentation attribute."""
        parser = _parse('<svg><desc><text id="h" fill="#010101">x</text></desc><text id="s" fill="#010101">y</text></svg>')
        h, s = _by_id(parser, "h"), _by_id(parser, "s")
        self.assertEqual((h.ns, s.ns), ("html", "svg"))
        self.assertEqual(vhg._node_style_candidates(h, "fill", {}, []), (None, []))
        self.assertEqual(vhg._node_style_candidates(s, "fill", {}, []), ("#010101", []))

    def test_ac_l9_4_important_declarations(self) -> None:
        """AC-L9-4: an important rule beats normal inline style; important inline beats an important rule."""
        ok = {
            "important_rule_beats_inline": (_svg(' style="fill:#222222"'), "<style>text{fill:#FFFFFF !important}</style>"),
            "important_inline_beats_important_rule": (_svg(' style="fill:#FFFFFF !important"'), "<style>#t{fill:#222222 !important}</style>"),
            "important_low_specificity_beats_normal_id": (_svg(""), "<style>text{fill:#FFFFFF!important} #t{fill:#222222}</style>"),
            "space_after_bang": (_svg(' style="fill:#222222"'), "<style>text{fill:#FFFFFF ! important}</style>"),
            "important_wins_inside_one_block": (_svg(""), "<style>text{fill:#FFFFFF !important; fill:#222222}</style>"),
            "important_beats_attribute": (_svg(' fill="#222222"'), "<style>text{fill:#FFFFFF !IMPORTANT}</style>"),
        }
        for name, (body, style) in ok.items():
            with self.subTest(case=name):
                self.assert_clean(self.html(body, style))
        bad = {
            "important_rule_dark_beats_inline_light": (_svg(' style="fill:#FFFFFF"'), "<style>text{fill:#222222 !important}</style>"),
            "important_inline_dark_beats_important_rule": (_svg(' style="fill:#222222 !important"'), "<style>#t{fill:#FFFFFF !important}</style>"),
            "later_important_rule_wins_tie": (_svg(""), "<style>text{fill:#FFFFFF !important} text{fill:#222222 !important}</style>"),
        }
        for name, (body, style) in bad.items():
            with self.subTest(case=name):
                self.assert_contrast_fail(self.html(body, style))

    def test_ac_l9_4_important_survives_the_dark_theme_merge(self) -> None:
        """AC-L9-4: a normal @media dark rule does not override an important rule for the same selector."""
        style = (
            "<style>:root{--paper:#FFFFFF;--ink:#111111} body{background:var(--paper);color:var(--ink)}"
            "text{fill:#FFFFFF !important}"
            "@media (prefers-color-scheme: dark){:root{--paper:#0B1020;--ink:#EEEEEE} text{fill:#222222}}</style>"
        )
        self.assert_clean(self.html(_svg(""), style))
        # An important dark rule does replace it.
        style_imp = style.replace("text{fill:#222222}", "text{fill:#222222 !important}")
        rep = self.html(_svg(""), style_imp)
        self.assertEqual((_gates(rep), rep["exit_code"]), (["svg_wcag_aaa"], 2))
        merged = vhg._merge_theme_rules(
            [("text", vhg._parse_style_decls("fill:#FFFFFF !important; color:#111111"))],
            [("text", vhg._parse_style_decls("fill:#222222; color:#EEEEEE"))],
        )
        self.assertEqual((merged[0][1]["fill"], merged[0][1]["color"]), ("#FFFFFF", "#EEEEEE"))

    def test_ac_l9_4_parse_style_decls_keeps_values_plain(self) -> None:
        """AC-L9-4: values come back without the !important flag, which is kept apart from the value."""
        decls = vhg._parse_style_decls("fill: #fff !important; color: red; font-size: 12px ! IMPORTANT")
        self.assertEqual((decls["fill"], decls["color"], decls["font-size"]), ("#fff", "red", "12px"))
        self.assertTrue(vhg._is_important(decls, "fill"))
        self.assertTrue(vhg._is_important(decls, "font-size"))
        self.assertFalse(vhg._is_important(decls, "color"))
        self.assertFalse(vhg._is_important({"fill": "#fff"}, "fill"))
        self.assertEqual(vhg._parse_style_decls("fill: !important"), {})

    def test_ac_l9_5_may_match_rule_over_winning_attribute_is_unresolved(self) -> None:
        """AC-L9-5: the attribute wins, a :has() rule could override it, the two disagree: a warning."""
        body = _svg(' fill="#FFFFFF"', svg_attrs=' class="chart"')
        rep = self.html(body, "<style>.chart:has(rect) text{fill:#222222}</style>")
        self.assertEqual((rep["errors"], _gates(rep, "warnings"), rep["exit_code"]), ([], ["svg_fill_unresolved"], 0))
        self.assertIn("#222222", rep["warnings"][0]["message"])
        # Both possible fills pass: nothing to report. Both fail: still an error.
        self.assert_clean(self.html(body, "<style>.chart:has(rect) text{fill:#EEEEEE}</style>"))
        dark_attr = _svg(' fill="#222222"', svg_attrs=' class="chart"')
        self.assert_contrast_fail(self.html(dark_attr, "<style>.chart:has(rect) text{fill:#333333}</style>"))
        # A may-match rule outranked by a confident rule cannot change the fill.
        self.assert_contrast_fail(self.html(dark_attr, "<style>#t{fill:#222222 !important} .chart:has(rect) text{fill:#FFFFFF}</style>"))

    def test_ac_l9_5_specificity_zero_may_match_rule_still_outranks_attribute_and_inline(self) -> None:
        """AC-L9-5: a may-match rule of specificity 0, first in the sheet, can still override the attribute (any
        normal rule outranks it), and an important one can override normal inline style; so both are alternatives."""
        rule = "<style>:where(text:has(a)){fill:#222222%s}</style>"
        for name, (attrs, imp) in {"over_attribute": (' fill="#FFFFFF"', ""), "important_over_inline": (' style="fill:#FFFFFF"', " !important")}.items():
            with self.subTest(case=name):
                rep = self.html(_svg(attrs), rule % imp)
                self.assertEqual((rep["errors"], _gates(rep, "warnings")), ([], ["svg_fill_unresolved"]))
        # A normal may-match rule cannot override normal inline style.
        self.assert_clean(self.html(_svg(' style="fill:#FFFFFF"'), rule % ""))

    def test_ac_l9_4_value_with_colon_is_kept_whole(self) -> None:
        """AC-L9-4: only the first ':' separates property and value."""
        self.assertEqual(vhg._parse_style_decls("fill: url(a:b) !important; color: x"), {"fill": "url(a:b)", "!important:fill": "1", "color": "x"})

    def test_ac_l9_6_font_size_rule_beats_attribute(self) -> None:
        """AC-L9-6: a font-size rule beats font-size="..." (a 40 px label clips a 200 px viewBox, a 10 px one does not)."""
        long = '<svg viewBox="0 0 200 60"><text x="5" y="40" font-size="40" fill="#111111">A fairly long label</text></svg>'
        self.assertIn("svg_horizontal_clip", _gates(self.html(long)))
        self.assert_clean(self.html(long, "<style>text{font-size:10px}</style>"))
        # The reverse: a small attribute but a large rule clips.
        small = long.replace('font-size="40"', 'font-size="10"')
        self.assert_clean(self.html(small))
        self.assertIn("svg_horizontal_clip", _gates(self.html(small, "<style>text{font-size:40px}</style>")))

    def test_ac_l9_6_text_anchor_and_color_rules_beat_attributes(self) -> None:
        """AC-L9-6: text-anchor and color follow the same precedence."""
        anchored = '<svg viewBox="0 0 200 60"><text x="5" y="40" font-size="12" fill="#111111" text-anchor="end">Label here</text></svg>'
        self.assertIn("svg_horizontal_clip", _gates(self.html(anchored)))
        self.assert_clean(self.html(anchored, "<style>text{text-anchor:start}</style>"))
        current = _svg(' fill="currentColor" color="#222222"')
        self.assert_contrast_fail(self.html(current))
        self.assert_clean(self.html(current, "<style>text{color:#FFFFFF}</style>"))

    def test_ac_l9_6_background_rect_fill_rule_beats_attribute(self) -> None:
        """AC-L9-6: a rect fill rule beats the rect's fill attribute (full-canvas and local background rects)."""
        white_rect = '<rect x="0" y="0" width="200" height="60" fill="#FFFFFF"/>'
        body = _svg(' fill="#FFFFFF"', rect=white_rect)
        self.assert_contrast_fail(self.html(body))
        self.assert_clean(self.html(body, "<style>rect{fill:#111111}</style>"))
        full = _svg(' fill="#FFFFFF"', rect='<rect width="100%" height="100%" fill="#FFFFFF"/>')
        self.assert_contrast_fail(self.html(full))
        self.assert_clean(self.html(full, "<style>rect{fill:#111111}</style>"))
        # A local badge rect behind the label.
        badge = '<svg viewBox="0 0 200 60"><rect x="0" y="10" width="120" height="30" fill="#FFFFFF"/><text x="10" y="30" font-size="14" fill="#FFFFFF">Label</text></svg>'
        self.assert_clean(self.html(badge, "<style>body{background:#111111} rect{fill:#111111}</style>"))
        self.assert_contrast_fail(self.html(badge.replace('fill="#FFFFFF"/>', 'fill="#111111"/>'), "<style>rect{fill:#FFFFFF}</style>"))


class TestSelectorMatcherAfterMemo(unittest.TestCase):
    """AC-L9-7: L9 matches rules for every element with an attribute, so the matcher memoizes per node (and per
    ancestor for descendant combinators). These pin its answers, asked in different orders on one tree."""

    TREE = (
        '<svg><g id="g1" class="c"><g id="g2" class="a b"><g id="g3" class="b"><g id="g4" class="b"><text id="t1" class="b">t</text>'
        '</g><g id="g5" class="a"><text id="t2" class="a">t</text><text id="t3" class="a">t</text></g></g></g></g></svg>'
    )
    IDS = ["g1", "g2", "g3", "g4", "g5", "t1", "t2", "t3"]

    def run_order(self, markup: str, sel: str, order: list[str]) -> dict[str, bool | None]:
        parser = _parse(markup)
        return {i: vhg._selector_match(_by_id(parser, i), sel)[0] for i in order}

    def test_ac_l9_7_descendant_chains_in_any_order(self) -> None:
        expect = {
            # a g with at least two g ancestors
            "g g g": {"g1": False, "g2": False, "g3": True, "g4": True, "g5": True, "t1": False, "t2": False, "t3": False},
            "* g g g": {"g1": False, "g2": False, "g3": True, "g4": True, "g5": True, "t1": False, "t2": False, "t3": False},
            ".c g .b": {"g1": False, "g2": False, "g3": True, "g4": True, "g5": False, "t1": True, "t2": False, "t3": False},
            ".a .a text": {"g1": False, "g2": False, "g3": False, "g4": False, "g5": False, "t1": False, "t2": True, "t3": True},
            ".b > .b text": {"g1": False, "g2": False, "g3": False, "g4": False, "g5": False, "t1": True, "t2": True, "t3": True},
        }
        for sel, want in expect.items():
            for name, order in (("document", self.IDS), ("reverse", self.IDS[::-1]), ("leaves_first", self.IDS[5:] + self.IDS[:5])):
                with self.subTest(selector=sel, order=name):
                    self.assertEqual(self.run_order(self.TREE, sel, order), want)

    def test_ac_l9_7_structural_pseudo_classes_and_sibling_combinators(self) -> None:
        tree = ('<svg><g id="p"><rect id="r1"/><text id="a">1</text><rect id="r2"/><text id="b">2</text><text id="c">3</text></g>'
                '<g id="q"><text id="solo">s</text></g></svg>')
        ids = ["a", "b", "c", "solo"]
        expect = {
            "text:first-of-type": [True, False, False, True],
            "text:last-of-type": [False, False, True, True],
            "text:only-of-type": [False, False, False, True],
            "text:only-child": [False, False, False, True],
            "text:nth-of-type(2)": [False, True, False, False],
            "text:nth-last-child(1)": [False, False, True, True],
            "text:nth-last-child(2)": [False, True, False, False],
            "rect + text": [True, True, False, False],
            "rect ~ text": [True, True, True, False],
            "#r2 ~ text": [False, True, True, False],
            "#r1 + text": [True, False, False, False],
        }
        for sel, want in expect.items():
            with self.subTest(selector=sel):
                got = self.run_order(tree, sel, ids)
                self.assertEqual([got[i] for i in ids], want)
        parser = _parse(tree)
        self.assertEqual([vhg._selector_match(_by_id(parser, r), "rect:last-of-type")[0] for r in ("r1", "r2")], [False, True])

    def test_ac_l9_7_deep_unclosed_nesting_does_not_hit_the_recursion_limit(self) -> None:
        """Unclosed elements nest in this parser; the ancestor walk is iterative."""
        depth = sys.getrecursionlimit() + 200
        parser = _parse("<body>" + "<div>" * depth + '<svg><text id="t">x</text></svg></body>')
        text = parser.svgs[0].children[0]  # (the recursive _find helper would itself hit the limit here)
        self.assertEqual(text.attrs.get("id"), "t")
        self.assertTrue(vhg._selector_match(text, "body text")[0])
        self.assertFalse(vhg._selector_match(text, ".none text")[0])


# ---------------------------------------------------------------------------------------------------------------
# L10: end tags in foreign content
# ---------------------------------------------------------------------------------------------------------------


class TestForeignEndTags(_Case):
    def test_ac_l10_1_samples_e_and_g_p_end_tag_breaks_out(self) -> None:
        """AC-L10-1: Chrome runs both handlers; `</p>` closes the SVG, so <style>/<noscript> are raw text again."""
        for name, body in {
            "E_style": f'<svg viewBox="0 0 10 10"></p><style><a title="</style><img src=x {H}>"></a></style></svg>',
            "G_noscript": f'<svg viewBox="0 0 10 10"></p><noscript><p title="</noscript><img src=x {H}>"></p></noscript></svg>',
            "E_in_group": f'<svg viewBox="0 0 10 10"><g><g></p><style><a title="</style><img src=x {H}>"></a></style></g></g></svg>',
            "E_in_math": f'<math></p><style><a title="</style><img src=x {H}>"></a></style></math>',
            "E_inside_open_p": f'<p><svg viewBox="0 0 10 10"></p><style><a title="</style><img src=x {H}>"></a></style></svg>',
        }.items():
            with self.subTest(case=name):
                rep = self.html(body)
                self.assertIn("inline_handler", _gates(rep))
                self.assertEqual(rep["exit_code"], 1)

    def test_ac_l10_2_sample_f_br_end_tag_makes_title_rcdata(self) -> None:
        """AC-L10-2: after `</br>` the <title> is an HTML title (RCDATA); Chrome does not run the handler."""
        rep = self.html(f'<svg viewBox="0 0 10 10"></br><title><img src=x {H}></title></svg>')
        self.assertNotIn("inline_handler", _gates(rep))
        self.assertEqual(rep["exit_code"], 0)

    def test_ac_l10_3_parser_tree_after_breakout(self) -> None:
        """AC-L10-3: after `</p>` the SVG has no children, an empty HTML p follows it and <text> is HTML."""
        parser = _parse('<body><svg viewBox="0 0 10 10"></p><text>x</text></svg></body>')
        svg = parser.svgs[0]
        body = svg.parent
        assert body is not None
        self.assertEqual(svg.children, [])
        self.assertEqual([(c.tag, c.ns) for c in body.children], [("svg", "svg"), ("p", "html"), ("text", "html")])
        self.assertEqual((body.children[1].children, body.children[1].text_parts), ([], []))
        self.assertEqual(body.children[2].text_parts, ["x"])
        parser = _parse('<body><svg viewBox="0 0 10 10"><g></br><text>x</text></g></svg></body>')
        body = parser.svgs[0].parent
        assert body is not None
        self.assertEqual([(c.tag, c.ns) for c in body.children], [("svg", "svg"), ("br", "html"), ("text", "html")])
        self.assertEqual([c.tag for c in parser.svgs[0].children], ["g"])
        self.assertEqual(parser.svgs[0].children[0].children, [])

    def test_ac_l10_4_p_end_tag_inside_svg_desc(self) -> None:
        """AC-L10-4 (sample I): `</p>` in <desc> inserts an empty p there; the SVG, desc and outer p stay open."""
        parser = _parse('<body><p id="outer"><svg viewBox="0 0 10 10"><desc></p>x</desc><g id="after"></g></svg>tail</p><i id="z"></i></body>')
        outer, svg = _by_id(parser, "outer"), parser.svgs[0]
        desc = svg.children[0]
        self.assertEqual([c.tag for c in outer.children], ["svg"])
        self.assertEqual(outer.text_parts, ["tail"])
        self.assertEqual([(c.tag, c.ns) for c in svg.children], [("desc", "svg"), ("g", "svg")])
        self.assertEqual([(c.tag, c.ns, c.children) for c in desc.children], [("p", "html", [])])
        self.assertEqual(desc.text_parts, ["x"])
        self.assertIsNot(_by_id(parser, "z").parent, outer)  # the last </p> closed the outer p
        self.assertEqual(self.html('<p id="outer"><svg viewBox="0 0 10 10"><desc></p>x</desc><g id="after"></g></svg>tail</p>')["errors"], [])

    def test_ac_l10_4_p_end_tag_inside_mathml_text_integration_point(self) -> None:
        """AC-L10-4: <mi> is a MathML text integration point and a scope marker: `</p>` stays inside it."""
        parser = _parse('<body><p id="outer"><math><mi id="mi"></p>x</mi></math></p></body>')
        mi = _by_id(parser, "mi")
        self.assertEqual([(c.tag, c.ns) for c in mi.children], [("p", "html")])
        self.assertEqual([c.tag for c in _by_id(parser, "outer").children], ["math"])
        # Inside <mi> a <style> is HTML raw text: no handler is live.
        self.assertNotIn("inline_handler", _gates(self.html(f'<math><mi></p><style><img src=x {H}></style></mi></math>')))

    def test_ac_l10_5_foreign_end_tag_pops_to_foreign_match_and_sample_h(self) -> None:
        """AC-L10-5: `</g>` closes the open g (and the rect in it); sample H's `</div>` closes the SVG."""
        parser = _parse('<body><svg viewBox="0 0 10 10"><g id="g"><rect></g><circle id="c"/></svg></body>')
        self.assertIs(_by_id(parser, "c").parent, parser.svgs[0])
        self.assertEqual([c.tag for c in _by_id(parser, "g").children], ["rect"])
        rep = self.html(f'<div><svg viewBox="0 0 10 10"><g></div><style><a title="</style><img src=x {H}>"></a></style></g></svg>')
        self.assertIn("inline_handler", _gates(rep))
        self.assertEqual(rep["exit_code"], 1)
        # Mixed case: SVG names are matched in lowercase.
        parser = _parse('<body><svg viewBox="0 0 10 10"><foreignObject id="fo"></foreignObject><g id="g2"></g></svg></body>')
        self.assertIs(_by_id(parser, "g2").parent, parser.svgs[0])

    def test_ac_l10_6_html_end_tag_does_not_pop_past_integration_point(self) -> None:
        """AC-L10-6 (sample J): inside foreignObject > div, `</p>` inserts an empty p in the div; foreignObject stays open."""
        parser = _parse('<body><p id="outer"><svg viewBox="0 0 10 10"><foreignObject id="fo"><div id="d"></p>y</div></foreignObject><g id="after"></g></svg></p></body>')
        d, fo, svg = _by_id(parser, "d"), _by_id(parser, "fo"), parser.svgs[0]
        self.assertEqual([(c.tag, c.ns, c.children) for c in d.children], [("p", "html", [])])
        self.assertEqual(d.text_parts, ["y"])
        self.assertEqual([c.tag for c in fo.children], ["div"])
        self.assertEqual([c.tag for c in svg.children], ["foreignobject", "g"])
        self.assertIs(svg.parent, _by_id(parser, "outer"))
        rep = self.html('<p id="outer"><svg viewBox="0 0 10 10"><foreignObject><div></p>y</div></foreignObject><g id="after"></g></svg></p>')
        self.assertEqual(_gates(rep), ["disallowed_tag"])

    def test_ac_l10_6_svg_end_tag_inside_foreignobject_html_is_ignored(self) -> None:
        """AC-L10-6: `</svg>` at an HTML div inside foreignObject is ignored (foreignObject is special), so a later
        <style> after `</div></foreignObject>` is an SVG style whose markup is live."""
        body = f'<svg viewBox="0 0 10 10"><foreignObject><div></svg></div></foreignObject><style><img src=x {H}></style></svg>'
        self.assertIn("inline_handler", _gates(self.html(body)))
        parser = _parse(f"<body>{body}</body>")
        style = _find(parser.root, lambda n: n.tag == "style")
        assert style is not None
        self.assertEqual((style.ns, style.parent), ("svg", parser.svgs[0]))

    def test_ac_l10_3_html_p_and_br_end_tags(self) -> None:
        """AC-L10-3 (HTML rule): `</p>` with no p in button scope inserts an empty p; `</br>` inserts a br."""
        parser = _parse('<body><div id="d"><button id="b"></p></button></br></div></body>')
        self.assertEqual([(c.tag, c.children) for c in _by_id(parser, "b").children], [("p", [])])
        self.assertEqual([c.tag for c in _by_id(parser, "d").children], ["button", "br"])
        # A p in button scope is closed, with what is open inside it.
        parser = _parse('<body><p id="p"><span id="s"></p><i id="i"></i></body>')
        self.assertIs(_by_id(parser, "i").parent, _by_id(parser, "p").parent)
        # Any other end tag with no open element of that name changes nothing.
        parser = _parse('<body><div id="d"></span><i id="i"></i></div></body>')
        self.assertIs(_by_id(parser, "i").parent, _by_id(parser, "d"))
        # <button> bounds button scope: the outer p stays open and gets the rest.
        parser = _parse('<body><p id="outer"><button id="b"></p></button><i id="i"></i></p></body>')
        self.assertEqual([c.tag for c in _by_id(parser, "b").children], ["p"])
        self.assertIs(_by_id(parser, "i").parent, _by_id(parser, "outer"))
        # Other end tags are not limited by button scope: </div> closes the div across a <button>.
        parser = _parse('<body><div id="d"><button></div><i id="i"></i></body>')
        self.assertIs(_by_id(parser, "i").parent, _by_id(parser, "d").parent)

    def test_ac_l10_3_inserted_elements_carry_line_and_template_flag(self) -> None:
        """AC-L10-3: the p/br inserted for `</p>`/`</br>` get the line of the end tag and the <template> flag."""
        parser = _parse('<body>\n<div id="d">\n\n</p></div><template id="tp"></p></template></body>')
        d, tp = _by_id(parser, "d"), _by_id(parser, "tp")
        self.assertEqual([(c.tag, c.line, c.in_template) for c in d.children], [("p", 4, False)])
        self.assertEqual([(c.tag, c.in_template) for c in tp.children], [("p", True)])
        parser = _parse('<template><div id="t2"></br></div></template>')
        self.assertTrue(_by_id(parser, "t2").children[0].in_template)

    def test_ac_l10_3_bare_fragment_without_html_or_body(self) -> None:
        """AC-L10-3: the same rules hold when the SVG is the first element of a fragment (no <html>/<body>)."""
        parser = _parse('<svg viewBox="0 0 10 10"></p><text>x</text></svg>')
        self.assertEqual([(c.tag, c.ns) for c in parser.root.children], [("svg", "svg"), ("p", "html"), ("text", "html")])
        parser = _parse('<svg viewBox="0 0 10 10"><g></svg><circle id="c"/>')
        self.assertEqual([(c.tag, c.ns) for c in parser.root.children], [("svg", "svg"), ("circle", "html")])
        parser = _parse('<p id="a">x</p><i id="b"></i>')
        self.assertIs(_by_id(parser, "b").parent, parser.root)
        # An end tag named like the parser's own root node is ignored, not a pop of the root.
        parser = _parse('<div id="d"></document><i id="i"></i></div>')
        self.assertIs(_by_id(parser, "i").parent, _by_id(parser, "d"))


if __name__ == "__main__":
    unittest.main()
