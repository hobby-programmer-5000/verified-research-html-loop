#!/usr/bin/env python3
"""Full stage-2 re-gate after a perf change: static gates, locked unittest suite,
optional edge probe, loop_guard record, mutant smoke, leak scan, cross-version runs.
Prints a log to stdout; exit 0 only if every step passed."""
import argparse, json, os, re, subprocess, sys

# Installed skills folder; override with LOOP_SKILLS (default: ~/.claude/skills).
SKILLS = os.environ.get("LOOP_SKILLS", os.path.expanduser("~/.claude/skills"))
STATIC = f"{SKILLS}/sandbox-build-verify-loop/scripts/run_static_gates.py"
GUARD = f"{SKILLS}/sandbox-build-verify-loop/scripts/loop_guard.py"
MUT = f"{SKILLS}/sandbox-build-verify-loop/scripts/mutant_smoke.py"
LEAK = f"{SKILLS}/perf-debug-engineering/scripts/leak_pattern_scan.py"
# Cross-version runs. LOOP_PYTHONS="3.10=/path/python3.10,3.13t=/path/python3.13t" pins paths; any version without
# a path is looked up with `uv python find <version>`. Listing fewer versions (e.g. LOOP_PYTHONS="3.12") runs fewer.
PYS = {v: None for v in ("3.10", "3.12", "3.14", "3.13t")}
if "LOOP_PYTHONS" in os.environ:
    PYS = {}
    for item in filter(None, (x.strip() for x in os.environ["LOOP_PYTHONS"].split(","))):
        ver, _, path = item.partition("=")
        PYS[ver] = path or None

def run(cmd, **kw):
    p = subprocess.run(cmd, capture_output=True, text=True, **kw)
    return p.returncode, p.stdout + p.stderr

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--edge-probe")
    ap.add_argument("--max-mutants", type=int, default=10)
    ap.add_argument("--min-killed", type=int, default=8)
    ap.add_argument("--mutant-timeout", type=int, default=120)
    ap.add_argument("--equivalent", action="append", default=[])
    ap.add_argument("--allow-test-update")
    a = ap.parse_args()
    os.chdir(a.root)
    ok = True
    def step(name, rc, out, good=(0,)):
        nonlocal ok
        print(f"## {name}\n{out.rstrip()}\n{name.replace(' ', '_')}_exit={rc}\n", flush=True)
        if rc not in good:
            ok = False
    step("static gates", *run([sys.executable, "-X", "utf8", "-B", STATIC, "--strict-security", "src", "tests"]))
    rc, out = run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-v"])
    step("unittest", rc, out)
    passed = re.findall(r"^(test_\w+) \(.*\) \.\.\. ok$", out, re.M)
    failed = re.findall(r"^(test_\w+) \(.*\) \.\.\. (?:FAIL|ERROR)$", out, re.M)
    if a.edge_probe:
        step("edge probe", *run([sys.executable, "-B", a.edge_probe]))
    gcmd = [sys.executable, "-X", "utf8", "-B", GUARD, "record", "--state", ".loop-engineering/loop_guard.json", "--root", ".",
            "--passed", ",".join(passed), "--failed", ",".join(failed), "--error-text", "perf regression re-gate"]
    if a.allow_test_update:
        gcmd += ["--allow-test-update"]
    step("loop_guard record", *run(gcmd))
    mcmd = [sys.executable, "-X", "utf8", "-B", MUT, "--root", ".", "--source", a.source,
            "--test-cmd", f"{sys.executable} -B -m unittest discover -s tests", "--max-mutants", str(a.max_mutants),
            "--min-killed", str(a.min_killed), "--timeout", str(a.mutant_timeout), "--json"]
    for e in a.equivalent:
        mcmd += ["--equivalent", e]
    rc, out = run(mcmd)
    try:
        j = json.loads(out)
        out = json.dumps({k: j[k] for k in ("status", "mutants_tested", "mutants_killed", "mutants_timed_out",
                          "mutants_declared_equivalent", "kill_rate_pct", "warnings")}, ensure_ascii=False) + "\n" + \
              "\n".join(f"  #{r['id']} line {r['line']} {r['kind']} {r.get('from')}->{r.get('to')}: {r['result']}"
                        + (f"  [{r['source_line'].strip()}]" if r.get('source_line') else "")
                        + (f"  equivalent: {r['equivalence_reason']}" if r.get('equivalence_reason') else "")
                        for r in j["results"])
    except Exception:
        pass
    step("mutant smoke", rc, out)
    step("leak scan", *run([sys.executable, "-B", LEAK, "src"]))
    for ver, path in PYS.items():
        if path is None:
            try:
                path = subprocess.run(["uv", "python", "find", ver], capture_output=True, text=True).stdout.strip()
            except FileNotFoundError:
                path = ""
            if not path:
                step(f"python {ver}", 127, "interpreter not found (install with `uv python install` or set LOOP_PYTHONS)")
                continue
        rc, out = run([path, "-B", "-c", "import sys,unicodedata;print(sys.version.split()[0], 'UCD', unicodedata.unidata_version, 'GIL', getattr(sys,'_is_gil_enabled',lambda:True)())"])
        hdr = out.strip()
        rc, out = run([path, "-B", "-m", "unittest", "discover", "-s", "tests"])
        step(f"python {ver}", rc, hdr + "\n" + out.strip().splitlines()[-1] + "  (" + out.strip().splitlines()[-3] + ")")
    print("OVERALL", "PASS" if ok else "FAIL")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
