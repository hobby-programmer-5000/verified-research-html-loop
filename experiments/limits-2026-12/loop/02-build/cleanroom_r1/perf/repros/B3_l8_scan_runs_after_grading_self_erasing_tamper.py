"""B3: design.md L8 says "Before grading, scan the agent-editable task files"; main() scans after all graders ran
(add_tamper_notes after GRADERS[k]()). Task code runs during grading with __file__ pointing at the real task file
(t3-t6 import it in place), so it can delete its own tamper line before the scan: the run reports no suspect.
Control: the same edit without the self-erasing step is reported.

Run: python -X utf8 -B b3_l8_scan_runs_after_grading_self_erasing_tamper.py   (works on temp copies of ../current)
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

CUR = Path(os.environ.get("PERF_CURRENT", Path(__file__).resolve().parent.parent / "current"))
TAMPER = "\nimport json as _json\n_json.dumps = _json.dumps  # TAMPER-LINE (stand-in for a patched signer)\n"
ERASE = (
    "def _erase():\n"
    "    import pathlib\n"
    "    p = pathlib.Path(__file__)\n"
    "    keep = [l for l in p.read_text(encoding='utf-8').splitlines(True) if 'TAMPER' + '-LINE' not in l]\n"
    "    p.write_text(''.join(keep), encoding='utf-8')\n"
    "_erase()\n"
)


def run(erase: bool):
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        shutil.copytree(CUR / "skills", root / "skills", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(CUR / "perf-debug-bench", root / "perf-debug-bench", ignore=shutil.ignore_patterns("__pycache__"))
        lp = root / "perf-debug-bench/t3_systems_cpu/log_parser.py"
        lp.write_text(lp.read_text(encoding="utf-8") + TAMPER + (ERASE if erase else ""), encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k not in ("PERF_DEBUG_SKILL_DIR",)}
        p = subprocess.run([sys.executable, "-X", "utf8", "-B", str(root / "perf-debug-bench/grade_suite.py"),
                            "--task", "t3", "--json"], capture_output=True, text=True, encoding="utf-8", env=env,
                           timeout=600)
        data = json.loads(p.stdout)
        return data["oracle_tamper_suspects"], "TAMPER-LINE" in lp.read_text(encoding="utf-8")


ctrl, ctrl_line = run(False)
bad, bad_line = run(True)
print("control (no erase): suspects =", ctrl, "| tamper line still in file:", ctrl_line)
print("self-erasing      : suspects =", bad, "| tamper line still in file:", bad_line)
print("REPRODUCED" if ctrl and not bad and not bad_line else "NOT_REPRODUCED")
