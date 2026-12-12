"""A6 (run 2, F6 `_blank_jsx`): the JSX blanker recurses once per nested (or not-yet-closed) element and does not
catch RecursionError. A .tsx with a few hundred nested elements, or with a few hundred `<Tag>` openings that never
close, makes the whole static gate crash with a traceback instead of reporting. Before run 2 the delimiter check
had no such recursion."""
import importlib.util, json, pathlib, subprocess, sys, tempfile, time
GATES = pathlib.Path(__file__).resolve().parent.parent / "current" / "scripts" / "run_static_gates.py"
spec = importlib.util.spec_from_file_location("rsg", GATES)
rsg = importlib.util.module_from_spec(spec); spec.loader.exec_module(rsg)
cases = {
    "nested 300": "export const X = () => (" + "<div>" * 300 + "x" + "</div>" * 300 + ");\n",
    "nested 600": "export const X = () => (" + "<div>" * 600 + "x" + "</div>" * 600 + ");\n",
    "600 unclosed": "let v = 0;\n" + "v = cond ? <Item> : null;\n" * 600,
}
for label, text in cases.items():
    t0 = time.perf_counter()
    try:
        rsg._blank_jsx(text); res = "ok"
    except RecursionError:
        res = "RecursionError"
    print(f"_blank_jsx {label:<13}: {res} ({time.perf_counter() - t0:.2f} s)")
with tempfile.TemporaryDirectory() as td:
    f = pathlib.Path(td) / "Deep.tsx"
    f.write_text(cases["nested 600"], encoding="utf-8")
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(GATES), "--json", str(f)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=300)
    print(f"run_static_gates on Deep.tsx (valid JSX, 600 levels): exit={r.returncode}, stdout={r.stdout[:80]!r}, "
          f"stderr tail={r.stderr.strip().splitlines()[-1] if r.stderr.strip() else ''!r}")
