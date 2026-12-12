"""Differential fuzz of the perf rewrite (B-perf):
 (a) current _node_style_candidates vs the same code with the key pre-filter disabled (every selector checked);
 (b) current _selector_match (memo, :is cache) vs the pre-limits matcher (work/pre_limits, no memo).
Each node is queried in a random order with several rule lists so memo/caches are shared across queries.
Prints the number of mismatches; exits 1 on any."""
import importlib.util, pathlib, random, sys
HERE = pathlib.Path(__file__).resolve().parent
def load(name, p):
    s = importlib.util.spec_from_file_location(name, p); m = importlib.util.module_from_spec(s); sys.modules[name] = m; s.loader.exec_module(m); return m
CUR = load("g_cur", HERE.parent / "current/scripts/verify_html_gates.py")
OLD = load("g_old", HERE.parent / "work/pre_limits/scripts/verify_html_gates.py")
R = random.Random(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
TAGS = ["svg", "g", "text", "tspan", "rect", "a", "div", "p", "span", "foreignObject", "title"]
CLS = ["a", "b", "c", "chart", "x-y", "\u00e9"]
IDS = ["i1", "i2", "k"]
def rnd_tree(depth=0):
    tag = R.choice(TAGS)
    attrs = []
    if R.random() < .5: attrs.append(f'class="{" ".join(R.sample(CLS, R.randint(1, 3)))}"')
    if R.random() < .2: attrs.append(f'id="{R.choice(IDS)}"')
    if R.random() < .3: attrs.append(f'fill="#{R.choice(["111111","EEEEEE"])}"')
    if R.random() < .15: attrs.append('style="fill:#222222' + (' !important' if R.random() < .5 else '') + '"')
    if R.random() < .2: attrs.append(f'data-k="{R.choice(["v","w x","v-1"])}"')
    kids = "".join(rnd_tree(depth + 1) for _ in range(R.randint(0, 3 if depth < 4 else 0)))
    return f"<{tag} {' '.join(attrs)}>{kids}</{tag}>"
def compound():
    s = R.choice(["", "*", R.choice(TAGS).lower(), R.choice(TAGS)])
    for _ in range(R.randint(0, 2)):
        k = R.random()
        if k < .35: s += "." + R.choice(CLS)
        elif k < .45: s += "#" + R.choice(IDS)
        elif k < .55: s += R.choice(["[fill]", "[data-k~=w]", "[data-k|=v]", "[data-k^=v]", "[class*=ha]", "[data-k=V i]"])
        elif k < .9: s += R.choice([":first-child", ":last-child", ":nth-child(2n+1)", ":only-child", ":first-of-type", ":nth-of-type(2)",
                                    ":hover", ":has(.a)", ":lang(en)", ":empty", ":nth-child(1 of .a)"])
        else:
            inner = ", ".join(simple_sel() for _ in range(R.randint(1, 3)))
            s += f":{R.choice(['is','where','not','matches'])}({inner})"
    return s or "*"
def simple_sel():
    return " ".join(compound() for _ in range(R.randint(1, 2))) if R.random() < .3 else compound()
def selector():
    out = compound()
    for _ in range(R.randint(0, 3)):
        out += R.choice([" ", " > ", " + ", " ~ "]) + compound()
    if R.random() < .05: out += "%%"
    return out
def rules():
    rs = []
    for _ in range(R.randint(1, 25)):
        sel = ", ".join(selector() for _ in range(R.randint(1, 2)))
        val = R.choice(["#111111", "#EEEEEE", "#222222", "red"])
        imp = " !important" if R.random() < .2 else ""
        prop = R.choice(["fill", "fill", "color", "font-size"])
        rs.append((sel, CUR._parse_style_decls(f"{prop}:{val}{imp}")))
    return rs
def nodes(root):
    out = []
    st = [root]
    while st:
        n = st.pop(); out.append(n); st.extend(reversed(n.children))
    return out
def parse(mod, html):
    p = mod._ReportHTMLParser(); p.feed(html); p.close(); return nodes(p.root)
def nofilter_candidates(node, prop, css_rules):
    idx = CUR._rule_index(css_rules)
    return [e for e in idx.entries if prop in e[3]]
bad_a = bad_b = total = 0
N = int(sys.argv[2]) if len(sys.argv) > 2 else 300
for it in range(N):
    html = "<body>" + "".join(rnd_tree() for _ in range(R.randint(1, 3))) + "</body>"
    lists = [rules() for _ in range(3)]
    cur_nodes = parse(CUR, html)
    ref_nodes = parse(CUR, html)  # fresh tree for the unfiltered run (no shared memo)
    old_nodes = parse(CUR, html)  # same tree, matched by the pre-limits (unmemoized) functions
    order = list(range(len(cur_nodes))); R.shuffle(order)
    for i in order:
        for rl in lists:
            for prop in ("fill", "color", "font-size"):
                total += 1
                got = CUR._node_style_candidates(cur_nodes[i], prop, {}, rl)
                orig = CUR._candidate_rules
                CUR._candidate_rules = nofilter_candidates
                try:
                    ref = CUR._node_style_candidates(ref_nodes[i], prop, {}, rl)
                finally:
                    CUR._candidate_rules = orig
                if got != ref:
                    bad_a += 1
                    if bad_a <= 3: print("PREFILTER MISMATCH", html, rl, i, prop, got, ref)
            for sel, _ in rl:
                for part in CUR._selector_list(sel):
                    a = CUR._selector_match(cur_nodes[i], part)
                    b = OLD._selector_match(old_nodes[i], part)
                    if a != b:
                        bad_b += 1
                        if bad_b <= 3: print("MATCH MISMATCH", repr(part), cur_nodes[i].tag, a, b, html)
print(f"queries={total} prefilter_mismatches={bad_a} matcher_mismatches={bad_b}")
sys.exit(1 if bad_a or bad_b else 0)
