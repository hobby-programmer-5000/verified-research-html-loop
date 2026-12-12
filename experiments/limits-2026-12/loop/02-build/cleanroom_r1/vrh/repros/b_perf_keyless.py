"""Perf probe (AC-L9-7 scope): the run's bench page, but with 300 rules whose selectors have no tag/id/class key
([attr], :not(), :nth-child, *), which the key pre-filter cannot prune. One fresh process per gate, 3 runs.
Usage: python -X utf8 -B b_perf_keyless.py  (compares work/pre_limits with current)"""
import json, pathlib, statistics, subprocess, sys, tempfile
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "limits_logs" / "build"))
import bench_l9 as B
def keyless_page():
    page = B.build_page(True)
    rules = []
    for i in range(300):
        k = i % 4
        rules.append([f"[data-k{i}]{{fill:#1F2937}}", f":not(.n{i}) > :nth-child({i % 7 + 2}n+{i % 5}){{fill:#111827}}",
                      f"*:where([data-w{i}]){{fill:#0F172A}}", f":nth-last-child({i}) ~ [x{i}]{{fill:#334155}}"][k])
    head, rest = page.split("<style>", 1)
    return head + "<style>" + " ".join(rules) + rest[rest.index("</style>"):]
gates = {"pre_limits": HERE.parent / "work/pre_limits/scripts/verify_html_gates.py", "current": HERE.parent / "current/scripts/verify_html_gates.py"}
with tempfile.TemporaryDirectory() as d:
    p = pathlib.Path(d) / "k.html"; p.write_text(keyless_page(), encoding="utf-8")
    times = {k: [] for k in gates}
    for _ in range(3):
        for k, g in gates.items():
            out = subprocess.run([sys.executable, "-X", "utf8", "-B", "-c", B.CHILD, str(g), str(p)], capture_output=True, text=True, check=True).stdout.split()
            times[k].append(float(out[0]))
    med = {k: statistics.median(v) for k, v in times.items()}
    print(json.dumps({"median_s": med, "ratio_current_over_pre_limits": med["current"] / med["pre_limits"], "times": times}, indent=1))
