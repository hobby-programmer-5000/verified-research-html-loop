#!/usr/bin/env python3
"""Mandatory stage-3 regression re-gate for a Python project: re-run the build stage's gates on the optimized code.

Steps, in order, each printed with a `<step>_exit=<rc>` line:
  static gates (sandbox-build-verify-loop run_static_gates.py --strict-security)
  locked unittest suite (verbose, test names fed to loop_guard)
  optional differential/edge probe script
  loop_guard record on the ledger kept from the build stage (test locks, regression baseline)
  mutant smoke on the changed source, every mutation site, extended operators by default
  leak scan (perf-debug-engineering leak_pattern_scan.py)
  the suite again on other interpreters (cross-version)
The last line is `OVERALL PASS` or `OVERALL FAIL`; exit 0 only on PASS.

A surviving mutant fails the gate unless it is declared with --equivalent ID=REASON (put the proof in the
build verification notes). Timeouts also fail unless --timeouts-count-as-killed is given.

Interpreters for the cross-version step: --pythons "3.10,3.12=/path/python3.12,3.13t" (a version without a path is
found with `uv python find`); default 3.10,3.12,3.14,3.13t; --pythons "" skips the step.
Sibling skills are found next to this skill, then in ~/.claude/skills; LOOP_SKILLS overrides both.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve()


def _skills_dir() -> pathlib.Path:
    if os.environ.get("LOOP_SKILLS"):
        return pathlib.Path(os.environ["LOOP_SKILLS"])
    sibling = HERE.parents[2]
    if (sibling / "sandbox-build-verify-loop").is_dir():
        return sibling
    return pathlib.Path.home() / ".claude" / "skills"


def _run(cmd: list[str], timeout: float | None = None) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except FileNotFoundError as exc:
        return 127, f"not found: {exc}"
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout} s"
    return p.returncode, p.stdout + p.stderr


def _parse_pythons(spec: str) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for item in filter(None, (x.strip() for x in spec.split(","))):
        ver, _, path = item.partition("=")
        out[ver] = path or None
    return out


def _summarize_mutants(out: str, allow_survivors: bool) -> tuple[str, bool]:
    try:
        j = json.loads(out)
    except ValueError:
        return out, False
    survivors = [r for r in j["results"] if r["result"] in ("SURVIVED", "TIMEOUT")]
    lines = [json.dumps({k: j.get(k) for k in (
        "status", "operators", "mutation_sites_total", "mutation_sites_pool", "mutants_tested", "mutants_killed", "mutants_timed_out",
        "mutants_declared_equivalent", "kill_rate_pct", "warnings")}, ensure_ascii=False)]
    for r in j["results"]:
        line = f"  #{r['id']} line {r['line']} {r['kind']} {r.get('from')}->{r.get('to')}: {r['result']}"
        if r.get("source_line"):
            line += f"  [{r['source_line']}]"
        if r.get("equivalence_reason"):
            line += f"  equivalent: {r['equivalence_reason']}"
        lines.append(line)
    full = j.get("mutation_sites_pool", j.get("mutation_sites_total")) == j.get("mutants_tested")
    good = j.get("status") == "PASS" and full
    if not allow_survivors and survivors:
        lines.append(f"  undeclared survivors or timeouts: {[r['id'] for r in survivors]} "
                     "(add a test, or declare --equivalent ID=REASON with a proof)")
        good = False
    if not full:
        lines.append("  not every mutation site was tested: raise --max-mutants")
    return "\n".join(lines), good


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", required=True, help="Project root (the stage-2 build folder).")
    ap.add_argument("--source", required=True, help="Optimized source file to mutate, relative to --root.")
    ap.add_argument("--tests", default="tests", help="unittest discovery folder (default: tests).")
    ap.add_argument("--static-paths", default="src,tests", help="Comma-separated paths for the static gates.")
    ap.add_argument("--edge-probe", help="Differential probe script, relative to --root; must exit 0.")
    ap.add_argument("--guard-state", default=".loop-engineering/loop_guard.json",
                    help="loop_guard ledger from the build stage, relative to --root.")
    ap.add_argument("--allow-test-update", metavar="REASON",
                    help="Tests changed on purpose; refresh the locks. The reason is printed in the log.")
    ap.add_argument("--max-mutants", type=int, default=1000, help="Default covers every site; lower only to sample.")
    ap.add_argument("--min-killed", type=int, default=1)
    ap.add_argument("--mutant-timeout", type=float, default=120.0)
    ap.add_argument("--equivalent", action="append", default=[], metavar="ID=REASON")
    ap.add_argument("--basic-operators", action="store_true", help="Skip the extended mutation operators.")
    ap.add_argument("--allow-survivors", action="store_true", help="Do not fail on undeclared surviving mutants.")
    ap.add_argument("--timeouts-count-as-killed", action="store_true")
    ap.add_argument("--pythons", default="3.10,3.12,3.14,3.13t", help="Cross-version interpreters; empty skips.")
    a = ap.parse_args(argv)

    skills = _skills_dir()
    static = skills / "sandbox-build-verify-loop" / "scripts" / "run_static_gates.py"
    guard = skills / "sandbox-build-verify-loop" / "scripts" / "loop_guard.py"
    mut = skills / "sandbox-build-verify-loop" / "scripts" / "mutant_smoke.py"
    leak = skills / "perf-debug-engineering" / "scripts" / "leak_pattern_scan.py"
    root = pathlib.Path(a.root).resolve()
    os.chdir(root)
    py = sys.executable
    ok = True

    def step(name: str, rc: int, out: str, good: bool | None = None) -> None:
        nonlocal ok
        print(f"## {name}\n{out.rstrip()}\n{name.replace(' ', '_')}_exit={rc}\n", flush=True)
        if not (rc == 0 if good is None else good):
            ok = False

    print(f"# regate root={root} source={a.source} skills={skills}\n", flush=True)
    step("static gates", *_run([py, "-X", "utf8", "-B", str(static), "--strict-security",
                                *[p for p in a.static_paths.split(",") if p]]))
    rc, out = _run([py, "-X", "utf8", "-B", "-m", "unittest", "discover", "-s", a.tests, "-v"])
    step("unittest", rc, out)
    passed = re.findall(r"^(test_\w+) \(.*\) \.\.\. ok$", out, re.M)
    failed = re.findall(r"^(test_\w+) \(.*\) \.\.\. (?:FAIL|ERROR)$", out, re.M)
    if a.edge_probe:
        step("edge probe", *_run([py, "-X", "utf8", "-B", a.edge_probe]))
    gcmd = [py, "-X", "utf8", "-B", str(guard), "record", "--state", a.guard_state, "--root", ".",
            "--passed", ",".join(passed), "--failed", ",".join(failed), "--error-text", "stage-3 regression re-gate"]
    if a.allow_test_update:
        print(f"# allow-test-update: {a.allow_test_update}\n", flush=True)
        gcmd.append("--allow-test-update")
    step("loop_guard record", *_run(gcmd))
    mcmd = [py, "-X", "utf8", "-B", str(mut), "--root", ".", "--source", a.source,
            # -f: stop at the first failure, so a mutant that hangs every test (caught by a per-test watchdog)
            # fails within one watchdog period instead of running into the per-mutant timeout.
            "--test-cmd", f"{py} -X utf8 -B -m unittest discover -s {a.tests} -f",
            "--max-mutants", str(a.max_mutants), "--min-killed", str(a.min_killed),
            "--timeout", str(a.mutant_timeout), "--json"]
    if not a.basic_operators:
        mcmd.append("--extended-operators")
    if a.timeouts_count_as_killed:
        mcmd.append("--timeouts-count-as-killed")
    for e in a.equivalent:
        mcmd += ["--equivalent", e]
    rc, out = _run(mcmd)
    summary, good = _summarize_mutants(out, a.allow_survivors)
    step("mutant smoke", rc, summary, good=(rc == 0 and good))
    if leak.exists():
        step("leak scan", *_run([py, "-B", str(leak), *[p for p in a.static_paths.split(",") if p][:1]]))
    else:
        step("leak scan", 127, f"not found: {leak}")
    for ver, path in _parse_pythons(a.pythons).items():
        if path is None:
            rc, out = _run(["uv", "python", "find", ver])
            path = out.strip().splitlines()[-1] if rc == 0 and out.strip() else ""
        if not path:
            step(f"python {ver}", 127, "interpreter not found (`uv python install <version>` or --pythons VER=PATH)")
            continue
        _, hdr = _run([path, "-B", "-c", "import sys,unicodedata;print(sys.version.split()[0], 'UCD', "
                       "unicodedata.unidata_version, 'GIL', getattr(sys,'_is_gil_enabled',lambda:True)())"])
        rc, out = _run([path, "-X", "utf8", "-B", "-m", "unittest", "discover", "-s", a.tests])
        tail = out.strip().splitlines()
        step(f"python {ver}", rc, hdr.strip() + "\n" + (tail[-1] if tail else "") +
             ("  (" + tail[-3] + ")" if len(tail) >= 3 else ""))
    print("OVERALL", "PASS" if ok else "FAIL", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
