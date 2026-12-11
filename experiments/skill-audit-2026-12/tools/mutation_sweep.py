"""Research probe: sampled mutation sweep (extended operators) over each repo's main scripts against its own tests.

A surviving mutant marks a place no test checks; it is a candidate test gap, not yet a defect.
Usage: python mutation_sweep.py <repo-short> <out-dir> [--max-mutants N]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import time

GEMINI = pathlib.Path(__file__).resolve().parents[4]  # .../gemini-skills
MUTANT = pathlib.Path.home() / ".claude" / "skills" / "sandbox-build-verify-loop" / "scripts" / "mutant_smoke.py"
PY = sys.executable.replace("\\", "/")

REPOS = {
    "sbx": {
        "root": GEMINI / "sandbox-build-verify-loop",
        "test": f"{PY} -X utf8 -B -m unittest discover -s tests -f",
        "sources": ["scripts/loop_guard.py", "scripts/mutant_smoke.py", "scripts/run_static_gates.py",
                    "scripts/sandbox_harness_probe.py"],
    },
    "perf": {
        "root": GEMINI / "perf-debug-engineering",
        "test": f"{PY} -X utf8 -B skills/perf-debug-engineering/scripts/test_probes.py",
        "sources": ["skills/perf-debug-engineering/scripts/bench_guard.py",
                    "skills/perf-debug-engineering/scripts/leak_pattern_scan.py",
                    "skills/perf-debug-engineering/scripts/visual_quality_probe.py"],
    },
    "vrh": {
        "root": GEMINI / "verified-research-html-loop",
        "lean": ["scripts", "tests", "references", ".claude", "SKILL.md", "README.md", "CONTRIBUTORS.md"],
        "test": f"{PY} -X utf8 -B -m unittest discover -s tests -f",
        "sources": ["scripts/verify_evidence_ledger.py", "scripts/verify_report_gates.py",
                    "scripts/verify_html_gates.py", "scripts/browser_bbox_probe.py"],
    },
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("repo", choices=sorted(REPOS))
    ap.add_argument("out")
    ap.add_argument("--max-mutants", type=int, default=30)
    ap.add_argument("--timeout", type=float, default=300.0)
    a = ap.parse_args()
    cfg = REPOS[a.repo]
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    root = cfg["root"]
    if "lean" in cfg:  # the experiments folder (13 MB) would be copied for every mutant
        lean = out / f"{a.repo}_lean_root"
        if lean.exists():
            shutil.rmtree(lean)
        lean.mkdir()
        for item in cfg["lean"]:
            src = root / item
            (shutil.copytree if src.is_dir() else shutil.copy2)(src, lean / item)
        root = lean
    for src in cfg["sources"]:
        t0 = time.monotonic()
        cmd = [PY, "-X", "utf8", "-B", str(MUTANT), "--root", str(root), "--source", src, "--test-cmd", cfg["test"],
               "--max-mutants", str(a.max_mutants), "--min-killed", "0", "--timeout", str(a.timeout),
               "--extended-operators", "--json"]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        name = pathlib.Path(src).stem
        (out / f"{a.repo}_{name}.json").write_text(p.stdout or p.stderr, encoding="utf-8")
        try:
            j = json.loads(p.stdout)
            surv = [r["id"] for r in j["results"] if r["result"] in ("SURVIVED", "TIMEOUT")]
            print(f"{a.repo} {src}: tested {j['mutants_tested']}/{j.get('mutation_sites_pool')} "
                  f"killed {j['mutants_killed']} survivors/timeouts {surv} ({time.monotonic() - t0:.0f} s)", flush=True)
        except (ValueError, KeyError):
            print(f"{a.repo} {src}: exit {p.returncode}, no JSON ({(p.stderr or '')[-300:]})", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
