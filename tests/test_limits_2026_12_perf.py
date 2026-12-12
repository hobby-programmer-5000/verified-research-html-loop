"""Tests for the limits-2026-12 perf stage of verify_html_gates.py (AC-L9-7).

The perf stage puts a rule pre-filter in front of the selector matcher: a selector is left out only when the
element (or every proper ancestor) lacks a tag, id or class it needs, which makes `_selector_match` return False.
These tests check that it never leaves out a selector that may match, that `_node_style_candidates` gives exactly
what the stage-2 loop over every rule gave (copied below as the reference), and that the filter does prune.
"""
from __future__ import annotations

import pathlib
import sys
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
import verify_html_gates as vhg  # noqa: E402

CSS = r"""
:root{--ink:#010203}
text{fill:#111111}
*{color:#222222}
.chart text{fill:#333333 !important}
#s1 .lbl{font-size:12px}
#a b{fill:#444444}
g.grp > text:nth-child(2n){fill:#555555}
g.grp > text:nth-child(2n+1){fill:#565656}
:is(.a1, .b1) text{text-anchor:middle}
:is(.a1, *) tspan{text-anchor:end}
:where(.w) text, .w2 tspan{fill:#666666}
.h:has(rect) text{fill:#777777}
text:not(.lbl){font-weight:700}
rect + text{fill:#888888}
.sib ~ text{fill:#898989}
[fill]{stroke:#000000}
text[class~=lbl]{fill:#999999}
foreignObject div{color:#aaaaaa}
.a\:b{fill:#abcabc}
:is(){fill:#bad000}
text::before{fill:#bbbbbb}
%%bad text{fill:#cccccc}
:where(.nope1, .nope2) text{fill:#dddddd}
.absent text{fill:#eeeeee}
g:is(.grp) > :where(text){fill:#efefef}
#s1 :matches(g.grp, .x) text{fill:#f0f0f0}
svg > g + g text{fill:#f1f1f1}
.w text, #t5, tspan.k{fill:var(--ink)}
#t1{font-size:20px}
.chart .lbl{fill:#121212 !important}
text.lbl{fill:#131313}
@media (prefers-color-scheme: dark){
  text{fill:#ffffff}
  .chart text{fill:#fefefe !important}
  .lbl{fill:#fdfdfd}
  :where(.nope1, .nope2) text{fill:#fcfcfc !important}
}
"""

TREE = (
    '<!doctype html><html><head><title>p</title></head><body><div id="main" class="wrap h">'
    '<figure id="f1" class="w"><svg id="s1" class="chart" viewBox="0 0 10 10">'
    '<rect class="sib" fill="#000000" width="10" height="10"/>'
    '<text id="t0" class="lbl" fill="#010101">a</text>'
    '<g class="grp a1"><text id="t1" class="lbl">b</text><text id="t2">c<tspan class="k">d</tspan></text>'
    '<text id="t3" class="lbl x" style="fill:#020202">e</text></g>'
    '<g id="a b" class="w2 h"><rect/><text id="t4" class="a:b">f<tspan>g</tspan></text></g>'
    '<foreignObject><div id="d1">h</div></foreignObject>'
    '<text id="t5" style="fill:#030303 !important">i</text>'
    '</svg></figure>'
    '<svg id="s2" viewBox="0 0 10 10"><g class="b1"><text id="t6">j<tspan class="k" fill="#040404">k</tspan></text></g>'
    '<text id="t7" class="lbl">l</text></svg>'
    '</div></body></html>'
)

PROPS = ("fill", "color", "font-size", "text-anchor", "font-weight", "stroke", "font-family")


def _parse(markup: str) -> vhg._ReportHTMLParser:
    parser = vhg._ReportHTMLParser()
    parser.feed(markup)
    parser.close()
    return parser


def _nodes(root: vhg._Node) -> list[vhg._Node]:
    out, stack = [], [root]
    while stack:
        node = stack.pop()
        out.append(node)
        stack.extend(reversed(node.children))
    return out


def _by_id(root: vhg._Node, dom_id: str) -> vhg._Node:
    return next(n for n in _nodes(root) if n.attrs.get("id") == dom_id)


def _reference_candidates(node, prop, tokens, css_rules):  # type: ignore[no-untyped-def]
    """`_node_style_candidates` as the stage-2 build wrote it: every rule and selector, in order."""
    best_key = None
    best_val = None
    if node.ns == "svg" and prop in node.attrs:
        best_key, best_val = (0, (0, 0, 0), 0), node.attrs[prop]
    if "style" in node.attrs:
        decls = vhg._parse_style_decls(node.attrs["style"])
        if prop in decls:
            best_key, best_val = ((4 if vhg._is_important(decls, prop) else 2), (0, 0, 0), 0), decls[prop]
    maybe = []
    for order, (sel, decls) in enumerate(css_rules):
        if prop not in decls:
            continue
        tier = 3 if vhg._is_important(decls, prop) else 1
        for part in vhg._selector_list(sel):
            res, spec = vhg._selector_match(node, part)
            if res is False:
                continue
            key = (tier, spec, order)
            if res is True:
                if best_key is None or key >= best_key:
                    best_key, best_val = key, decls[prop]
            else:
                maybe.append((key, decls[prop]))
    alts = []
    for key, val in maybe:
        r = vhg._resolve_var(val, tokens)
        if (best_key is None or key > best_key) and r not in alts:
            alts.append(r)
    return (None if best_val is None else vhg._resolve_var(best_val, tokens)), alts


def _rule_lists() -> tuple[dict[str, str], list, list]:
    tokens, light, _, dark, _ = vhg._extract_css_info(CSS)
    return tokens, light, vhg._merge_theme_rules(light, dark)


class TestRulePrefilter(unittest.TestCase):
    """AC-L9-7: the pre-filter is exact where it prunes and keeps every selector that may match."""

    def test_ac_l9_7_candidates_equal_the_full_rule_loop(self) -> None:
        """Every node x property x (light rules, dark-merged rules incl. !important): same value and alternatives."""
        tokens, light, dark = _rule_lists()
        self.assertGreater(len(dark), len(light))
        root = _parse(TREE).root
        for rules_name, rules in (("light", light), ("dark", dark)):
            for node in _nodes(root):
                for prop in PROPS:
                    with self.subTest(rules=rules_name, node=node.attrs.get("id") or node.tag, prop=prop):
                        self.assertEqual(vhg._node_style_candidates(node, prop, tokens, rules),
                                         _reference_candidates(node, prop, tokens, rules))

    def test_ac_l9_7_reference_sees_the_cases_it_should(self) -> None:
        """Guards the differential test above: its page exercises ties, !important, var(), may-match alternatives."""
        tokens, light, dark = _rule_lists()
        root = _parse(TREE).root
        t1, t2, t4, t5 = (_by_id(root, i) for i in ("t1", "t2", "t4", "t5"))
        # the more specific of two !important rules
        self.assertEqual(vhg._node_style_candidates(t1, "fill", tokens, light), ("#121212", []))
        # `#s1 .lbl` (1,1,0) beats `#t1` (1,0,0)
        self.assertEqual(vhg._node_style_candidates(t1, "font-size", tokens, light), ("12px", []))
        self.assertEqual(vhg._node_style_candidates(t5, "fill", tokens, light), ("#030303", []))  # important style
        self.assertEqual(vhg._node_style_candidates(t2, "fill", tokens, dark), ("#fefefe", []))  # dark merge
        self.assertEqual(vhg._node_style_candidates(t4, "fill", tokens, light), ("#333333", []))
        self.assertEqual(vhg._node_style_candidates(t4, "fill", tokens, [(".a\\:b", {"fill": "#abcabc"})]), ("#abcabc", []))
        tspan = _by_id(root, "t2").children[0]
        # var() resolved; the unparseable `%%bad text` may match with any specificity, so it stays an alternative
        self.assertEqual(vhg._node_style_candidates(tspan, "fill", tokens, light), ("#010203", ["#cccccc"]))
        self.assertEqual(vhg._node_style_candidates(tspan, "text-anchor", tokens, light), ("end", []))  # :is(.a1, *)

    def test_ac_l9_7_no_selector_that_may_match_is_left_out(self) -> None:
        """For every node, the kept selectors are exactly those for which `_selector_match` is not False, plus
        only ones the key test cannot rule out; kept selectors come in rule order."""
        _, light, dark = _rule_lists()
        root = _parse(TREE).root
        for rules in (light, dark):
            idx = vhg._rule_index(rules)
            for node in _nodes(root):
                kept = vhg._node_rule_entries(node, idx)
                seqs = [e[0] for e in kept]
                self.assertEqual(seqs, sorted(set(seqs)))
                kept_ids = set(seqs)
                for entry in idx.entries:
                    if vhg._selector_match(node, entry[2])[0] is not False:
                        with self.subTest(node=node.attrs.get("id") or node.tag, selector=entry[2]):
                            self.assertIn(entry[0], kept_ids)

    def test_ac_l9_7_filter_prunes_by_subject_ancestor_and_any_of_keys(self) -> None:
        rules = [(sel, {"fill": "#000000"}) for sel in (
            ".absent text", "#nope .lbl", "text.q", "g.zz > text", ":is(.no1, .no2) text", ":where(.no3) text",
            "rect", "#t9", "g:is(.no4, .no5) > text", "text:matches(.no6)", ":-webkit-any(.no7) text",
            # kept: these may match t1 or cannot be ruled out by keys alone
            "text", "*", ".grp text", "#s1 text", ":is(.no1, *) text", ":is(.no1, %%bad) text", ":not(.lbl)",
            ":has(.zz)", "[fill]", ":where(text)", "%%bad", ".sib ~ text", ".sib + text", "rect ~ text",
            ".lbl:is(.lbl, .no8)", "svg g text", ":is(.no1 .grp, .no2) text", ":is() text", ":is(:is(.no9)) text",
        )]
        root = _parse(TREE).root
        t1 = _by_id(root, "t1")
        kept = [e[2] for e in vhg._node_rule_entries(t1, vhg._rule_index(rules))]
        self.assertEqual(kept, [s for s, _ in rules[11:]])

    def test_ac_l9_7_sibling_compounds_need_nothing_from_ancestors(self) -> None:
        """`.sib + text`: .sib is a sibling, not an ancestor; `a > b + c`: a is the parent of c."""
        self.assertEqual(vhg._selector_keys(".sib + text"), ((frozenset({"t:text"}), ()), (frozenset(), ())))
        self.assertEqual(vhg._selector_keys(".sib ~ text"), ((frozenset({"t:text"}), ()), (frozenset(), ())))
        self.assertEqual(vhg._selector_keys("g.a > rect.b + text"),
                         ((frozenset({"t:text"}), ()), (frozenset({"t:g", ".a"}), ())))
        self.assertEqual(vhg._selector_keys("#x .y > :is(.p, rect#q) text"),
                         ((frozenset({"t:text"}), ()),
                          (frozenset({"#x", ".y"}), ((frozenset({".p"}), frozenset({"t:rect", "#q"})),))))
        self.assertEqual(vhg._selector_keys("%%bad"), ((frozenset(), ()), (frozenset(), ())))

    def test_ac_l9_7_whole_id_attribute_and_escaped_class(self) -> None:
        root = _parse(TREE).root
        own, anc = vhg._node_keys(_by_id(root, "t4"))
        self.assertEqual(own, frozenset({"t:text", ".a:b", "#t4"}))
        self.assertIn("#a b", anc)
        self.assertNotIn("#a", anc)
        self.assertIn(".w2", anc)
        self.assertEqual(vhg._node_keys(root)[1], frozenset())

    def test_ac_l9_7_rule_index_follows_edits_of_the_list_and_of_declarations(self) -> None:
        tokens: dict[str, str] = {}
        root = _parse(TREE).root
        t1 = _by_id(root, "t1")
        rules = [(".grp text", {"fill": "#111111"})]
        self.assertEqual(vhg._node_style_candidates(t1, "fill", tokens, rules)[0], "#111111")
        rules.append(("#t1", {"fill": "#222222"}))
        self.assertEqual(vhg._node_style_candidates(_by_id(_parse(TREE).root, "t1"), "fill", tokens, rules)[0], "#222222")
        rules[1] = ("#t1", {"stroke": "#333333"})
        self.assertEqual(vhg._node_style_candidates(_by_id(_parse(TREE).root, "t1"), "fill", tokens, rules)[0], "#111111")
        rules[0][1]["font-size"] = "9px"  # declarations are read when asked, not when indexed
        self.assertEqual(vhg._node_style_candidates(t1, "font-size", tokens, rules)[0], "9px")
        other = list(rules)
        self.assertIsNot(vhg._rule_index(other), vhg._rule_index(rules))

    def test_ac_l9_7_one_node_two_rule_lists(self) -> None:
        tokens, light, dark = _rule_lists()
        t2 = _by_id(_parse(TREE).root, "t2")
        for _ in range(2):
            self.assertEqual(vhg._node_style_candidates(t2, "fill", tokens, light)[0], "#333333")
            self.assertEqual(vhg._node_style_candidates(t2, "fill", tokens, dark)[0], "#fefefe")

    def test_ac_l9_7_index_cache_is_bounded(self) -> None:
        keep = [[(".x", {"fill": "#000000"})] for _ in range(20)]
        for rules in keep:
            vhg._rule_index(rules)
        self.assertLessEqual(len(vhg._RULE_INDEXES), 8)
        self.assertIs(vhg._rule_index(keep[-1]), vhg._rule_index(keep[-1]))

    def test_ac_l9_7_many_ancestor_keys_turn_the_ancestor_filter_off(self) -> None:
        depth = vhg._ANCESTOR_KEY_CAP + 20
        markup = ("<body>" + "".join(f'<div class="c{i}">' for i in range(depth))
                  + '<svg viewBox="0 0 1 1"><text id="t" class="lbl">x</text></svg></body>')
        parser = _parse(markup)
        text = parser.svgs[0].children[0]
        own, anc = vhg._node_keys(text)
        self.assertIsNone(anc)
        self.assertEqual(own, frozenset({"t:text", ".lbl", "#t"}))
        shallow = parser.svgs[0].parent
        for _ in range(depth - 5):
            shallow = shallow.parent
        self.assertIsNotNone(vhg._node_keys(shallow)[1])
        rules = [(".c3 text", {"fill": "#111111"}), (".zz text", {"fill": "#222222"}), ("rect", {"fill": "#333333"}),
                 (f".c{depth - 1} > svg > .lbl", {"fill": "#444444"})]
        self.assertEqual([e[2] for e in vhg._node_rule_entries(text, vhg._rule_index(rules))],
                         [".c3 text", ".zz text", f".c{depth - 1} > svg > .lbl"])
        for prop in ("fill", "stroke"):
            self.assertEqual(vhg._node_style_candidates(text, prop, {}, rules), _reference_candidates(text, prop, {}, rules))
        self.assertEqual(vhg._node_style_candidates(text, "fill", {}, rules)[0], "#444444")

    def test_ac_l9_7_ancestor_set_is_shared_when_a_parent_adds_nothing(self) -> None:
        parser = _parse('<svg viewBox="0 0 1 1"><g class="a"><g class="a"><text id="t">x</text></g></g></svg>')
        inner = parser.svgs[0].children[0].children[0]
        text = inner.children[0]
        self.assertIs(vhg._node_keys(text)[1], vhg._node_keys(inner)[1])
        self.assertIn(".a", vhg._node_keys(text)[1])

    def test_ac_l9_7_bucket_choice(self) -> None:
        """Which key a selector is filed under only changes the speed; pin the intended choice."""
        def pick(sel: str) -> list[tuple[str, str]]:
            return vhg._pick_buckets(*vhg._selector_keys(sel))

        self.assertEqual(pick("#x .y text"), [("a", "#x")])
        self.assertEqual(pick(".y text#t"), [("s", "#t")])
        self.assertEqual(pick(".y text.b"), [("s", ".b")])
        self.assertEqual(pick(".b .a text"), [("a", ".a")])
        self.assertEqual(pick("g text"), [("s", "t:text")])
        self.assertEqual(pick("g *"), [("a", "t:g")])
        self.assertEqual(pick(":is(.a, .b) text"), [("a", ".a"), ("a", ".b")])
        self.assertEqual(pick(":is(.a, g) text"), [("s", "t:text")])
        self.assertEqual(pick("text:is(.a, .b)"), [("s", ".a"), ("s", ".b")])
        self.assertEqual(pick(":is(#a, #b) .c"), [("a", "#a"), ("a", "#b")])
        self.assertEqual(pick(".c:is(.a, .b)"), [("s", ".c")])
        self.assertEqual(pick("*"), [])
        self.assertEqual(pick("%%bad"), [])
        # a tie between an "any of" group listed first and a plain key: the plain key (one bucket) wins
        self.assertEqual(pick(".x :is(.a, .b)"), [("a", ".x")])
        self.assertEqual(pick("#x :is(#a, #b)"), [("a", "#x")])


class TestRulePrefilterEdges(unittest.TestCase):
    """AC-L9-7: boundaries of the pre-filter and of its caches."""

    def test_ac_l9_7_selector_needing_exactly_the_keys_the_node_has(self) -> None:
        root = _parse(TREE).root
        t1 = _by_id(root, "t1")
        self.assertEqual(vhg._node_keys(t1)[0], frozenset({"t:text", ".lbl", "#t1"}))
        rules = [("text.lbl#t1", {"fill": "#111111"}), (":where(text.lbl#t1)", {"fill": "#222222"}),
                 ("text.lbl#t1.zz", {"fill": "#333333"})]
        self.assertEqual([e[2] for e in vhg._node_rule_entries(t1, vhg._rule_index(rules))],
                         ["text.lbl#t1", ":where(text.lbl#t1)"])

    def test_ac_l9_7_ancestor_key_cap_boundary(self) -> None:
        """The ancestor filter stays on up to exactly _ANCESTOR_KEY_CAP keys and turns off above."""
        cap = vhg._ANCESTOR_KEY_CAP
        seen_at_cap = False
        for depth in range(cap - 8, cap + 4):
            parser = _parse("<body>" + "".join(f'<div class="c{i}">' for i in range(depth))
                            + '<svg viewBox="0 0 1 1"><text>x</text></svg></body>')
            text = parser.svgs[0].children[0]
            keys: set[str] = set()
            node = text.parent
            while node is not None:
                keys |= {"t:" + node.tag} | {"." + c for c in node.attrs.get("class", "").split()}
                node = node.parent
            anc = vhg._node_keys(text)[1]
            seen_at_cap |= len(keys) == cap
            with self.subTest(depth=depth, keys=len(keys)):
                if len(keys) > cap:
                    self.assertIsNone(anc)
                else:
                    self.assertEqual(anc, frozenset(keys))
        self.assertTrue(seen_at_cap)

    def test_ac_l9_7_index_cache_holds_at_most_eight_lists(self) -> None:
        vhg._RULE_INDEXES.clear()
        keep = [[(".x", {"fill": "#000000"})] for _ in range(12)]
        sizes = []
        for rules in keep:
            vhg._rule_index(rules)
            sizes.append(len(vhg._RULE_INDEXES))
        self.assertEqual(max(sizes), 8)

    def test_ac_l9_7_node_cache_is_reused(self) -> None:
        _, light, _ = _rule_lists()
        idx = vhg._rule_index(light)
        t1 = _by_id(_parse(TREE).root, "t1")
        first = vhg._node_rule_entries(t1, idx)
        self.assertIs(vhg._node_rule_entries(t1, idx), first)


if __name__ == "__main__":
    unittest.main()
