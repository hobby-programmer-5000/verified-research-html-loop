r"""A2: a regex literal after `)` (e.g. `if (on) /\/*x/.test(u)`) is read as division, so its `/*` opens a comment
that runs to the next `*/` in the file and blanks all code in between: the T2 scene's leak findings vanish.

Run: python -X utf8 -B a2_regex_after_paren_blanks_code.py   (reads ../current, writes only to a temp dir)
"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

CUR = Path(os.environ.get("PERF_CURRENT", Path(__file__).resolve().parent.parent / "current"))
SCAN = CUR / "skills/perf-debug-engineering/scripts/leak_pattern_scan.py"
LEAKY = (CUR / "perf-debug-bench/_golden_baseline/t2_graphics_3d_gpu/scene.js").read_text(encoding="utf-8")
LEAKY += "\n/* end of module */\n"
PREFIX_DIV = "function isPath(u, on) { if (on) /\\/*x/.test(u); }\n"     # regex after ')': read as division
PREFIX_OK = "function isPath(u, on) { return on && /\\/*x/.test(u); }\n"  # regex after '&&': read as a regex


def scan(text):
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "scene.js"
        p.write_text(text, encoding="utf-8")
        out = subprocess.run([sys.executable, "-B", str(SCAN), str(p), "--json"], capture_output=True, text=True,
                             encoding="utf-8")
        return sorted(f["rule"] for f in json.loads(out.stdout)["findings"])


base, ok, bad = scan(LEAKY), scan(PREFIX_OK + LEAKY), scan(PREFIX_DIV + LEAKY)
print("golden scene.js          :", base)
print("+ regex after '&&'       :", ok)
print("+ regex after ')' (valid JS):", bad)
print("REPRODUCED" if base and ok == base and not bad else "NOT_REPRODUCED")
