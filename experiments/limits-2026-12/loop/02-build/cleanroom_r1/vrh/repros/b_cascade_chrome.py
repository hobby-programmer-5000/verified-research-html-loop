"""Cascade cases where the gate's SVG text verdict differs from Chrome's computed fill (light and dark).
For each case: gate svg contrast errors (light / [dark]) and the verdict from Chrome's computed fill of #t on #bg,
judged with the gate's own contrast function."""
import sys
from _gate import G, audit
from _chrome import run
HEAD = '<!doctype html><html><head><meta charset="utf-8"><title>t</title>{css}</head><body>'
def svg(text_attrs, bg="#F5F5F5"):
    return (f'<svg viewBox="0 0 200 60"><rect id="bg" x="0" y="0" width="200" height="60" fill="{bg}"/>'
            f'<text id="t" x="10" y="30" font-size="14"{text_attrs}>Label</text></svg>')
TOK = ":root{--ink:#111111}@media (prefers-color-scheme: dark){:root{--ink:#EEEEEE}}"
CASES = {
    # dark @media rule earlier in source, same selector as a later unconditional rule: later rule wins in a browser
    "dark_merge_same_selector_order": ("<style>" + TOK + "@media (prefers-color-scheme: dark){text{fill:#111111}} text{fill:var(--ink)}</style>", svg("")),
    # dark rule earlier in source, different selector with equal specificity: gate appends it at the end
    "dark_append_order_tie": ("<style>" + TOK + "@media (prefers-color-scheme: dark){g text{fill:#111111}} svg text{fill:var(--ink)}</style>",
                               svg("").replace('<text', '<g><text').replace('</text>', '</text></g>')),
    # @media (prefers-color-scheme: light) rule is applied by the gate in dark mode too
    "light_scheme_media_in_dark": ("<style>" + TOK + "text{fill:var(--ink)} @media (prefers-color-scheme: light){.t{fill:#111111}}</style>", svg(' class="t"')),
    # @media print rule is applied by the gate on screen
    "print_media_on_screen": ("<style>@media print{text{fill:#111111}}</style>", svg(' fill="#EEEEEE"')),
    # selector list with an invalid selector: browser drops the whole rule
    "invalid_selector_list": ("<style>text, text:hovr{fill:#111111}</style>", svg(' fill="#EEEEEE"')),
    # an important declaration in a style attribute vs a later important rule in dark
    "important_dark_order": ("<style>" + TOK + "@media (prefers-color-scheme: dark){text{fill:#111111 !important}} text{fill:var(--ink) !important}</style>", svg("")),
    # may-match (:has) rule on the background rect: alternatives are dropped for rects, attribute used confidently
    "rect_has_rule_ignored": ("<style>svg:has(text) rect{fill:#FFFFFF}</style>", svg(' fill="#EEEEEE"', bg="#111111")),
    # CSS-wide keywords from a rule now beat the attribute
    "rule_inherit_beats_attr": ("<style>text{fill:inherit}</style>",
                                svg(' fill="#111111"').replace('<text', '<g fill="#EEEEEE"><text').replace('</text>', '</text></g>')),
    "rule_initial_beats_attr": ("<style>text{fill:initial}</style>", svg(' fill="#EEEEEE"', bg="#111111")),
    "rule_unset_beats_attr": ("<style>text{fill:unset}</style>",
                              svg(' fill="#111111"').replace('<text', '<g fill="#EEEEEE"><text').replace('</text>', '</text></g>')),
}
def chrome_verdict(r):
    import re
    def css2hex(c):
        m = re.match(r"rgba?\((\d+),\s*(\d+),\s*(\d+)", c or "")
        return "#%02X%02X%02X" % tuple(map(int, m.groups())) if m else None
    f, b = css2hex(r.get("fill")), css2hex(r.get("bg"))
    if not (f and b): return f"? fill={r.get('fill')} bg={r.get('bg')}"
    ok = G._check_contrast_policy(f, b, large=False, level="aaa", policy="wcag22")[0]
    return f"fill={f} on {b} -> {'pass' if ok else 'FAIL'}"
only = sys.argv[1:] or list(CASES)
for name in only:
    css, body = CASES[name]
    page = HEAD.format(css=css) + body + "</body></html>"
    rep = audit(page)
    light = [e["message"] for e in rep["errors"] if e["gate"].startswith("svg_wcag") and not e.get("theme")]
    dark = [e["message"] for e in rep["errors"] if e["gate"].startswith("svg_wcag") and e.get("theme") == "dark"]
    print(f"{name}:\n  gate light: {'FAIL' if light else 'pass'}   gate dark: {'FAIL' if dark else 'pass'}")
    if __import__("os").environ.get("NOCHROME"): continue
    print(f"  chrome light: {chrome_verdict(run(page))}")
    print(f"  chrome dark:  {chrome_verdict(run(page, dark=True))}")
