"""A1 (Windows only): the run-2 F5 fix splits a command POSIX-style only when it has single quotes and NO double
quotes. `python -c 'print("x")'` (single-quoted code that contains double quotes, the usual POSIX way to write it)
still goes to CreateProcess unchanged, the child gets the code `'print(x)'` (a string expression) and bench_guard
reports PASS with empty output: the F5 symptom (silent wrong output), one quote style later.

Run: python -X utf8 -B a1_windows_single_quotes_with_inner_double_quotes.py
"""
import json, os, subprocess, sys
from pathlib import Path

CUR = Path(os.environ.get("PERF_CURRENT", Path(__file__).resolve().parent.parent / "current"))
BENCH = CUR / "skills/perf-debug-engineering/scripts/bench_guard.py"
if os.name != "nt":
    print("SKIPPED: Windows-only"); sys.exit(0)


def run(cmd):
    p = subprocess.run([sys.executable, "-B", str(BENCH), "--cmd-before", cmd, "--runs", "1", "--warmup-ms", "0",
                        "--json"], capture_output=True, text=True, encoding="utf-8")
    d = json.loads(p.stdout)
    return d["status"], d["before"]["output_sample"] if d.get("before") else None


a = run("python -c 'print(12345)'")
b = run("python -c 'print(\"12345\")'")
c = run("python -c 'import json; print(json.dumps({\"a\": 1}))'")
print("python -c 'print(12345)'                       ->", a)
print("python -c 'print(\"12345\")'                     ->", b)
print("python -c 'import json; print(json.dumps({\"a\": 1}))' ->", c)
print("REPRODUCED" if a == ("PASS", "12345") and b[0] == "PASS" and b[1] != "12345" else "NOT_REPRODUCED")
