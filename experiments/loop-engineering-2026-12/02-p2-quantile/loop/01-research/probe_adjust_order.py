"""Local probe: does the adjusting order (3->1 for p < 0.5, as src-2) change results under
classic initialization, versus the paper's fixed order 2..4 (1..3 zero-based, src-4 Box 1)?"""
import ast, random, bisect, math
tree = ast.parse(open("probe_p2.py").read()); ns = {"bisect": bisect, "math": math}
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name == "perfolizer_classic":
        src = ast.unparse(node)
exec(src, ns)
# variant with the paper's fixed ascending order
src_fixed = src.replace("perfolizer_classic", "fixed_order")
assert "range(3, 0, -1)" in src_fixed or "3, 2, 1" in src_fixed or "(3, 2, 1)" in src_fixed, "order construct not found"
src_fixed = src_fixed.replace("range(3, 0, -1)", "range(1, 4)").replace("(3, 2, 1)", "(1, 2, 3)")
exec(src_fixed, ns)
rng = random.Random(4372); diff_runs = runs = 0; maxdiff = 0.0; by_n = {}
for trial in range(3000):
    n = rng.choice([6, 7, 8, 10, 20, 50, 200, 2000])
    gen = rng.choice([rng.random, lambda: rng.gauss(0, 1), lambda: rng.lognormvariate(0, 1), lambda: float(rng.randint(0, 5))])
    xs = [gen() for _ in range(n)]
    for p in (0.01, 0.05, 0.1, 0.2, 0.3, 0.45):
        a, b = ns["perfolizer_classic"](xs, p), ns["fixed_order"](xs, p); runs += 1
        t = by_n.setdefault(n, [0, 0, 0.0]); t[0] += 1
        if a != b: diff_runs += 1; maxdiff = max(maxdiff, abs(a - b)); t[1] += 1; t[2] = max(t[2], abs(a - b))
print(f"classic init, p < 0.5: streams x p = {runs}, final estimates differing between 3->1 and fixed 1->3 order: {diff_runs}, max abs diff {maxdiff:.3e}")
for n in sorted(by_n): print(f"  n={n}: differing {by_n[n][1]}/{by_n[n][0]}, max abs diff {by_n[n][2]:.3e}")
