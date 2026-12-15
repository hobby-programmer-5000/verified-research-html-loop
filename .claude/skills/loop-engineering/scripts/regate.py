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
The last line is `OVERALL PASS` or `OVERALL FAIL`; exit 0 on PASS, 1 on FAIL, 2 when the preflight fails.

A surviving mutant fails the gate unless it is declared with --equivalent ID=REASON (put the proof in the
build verification notes). Timeouts also fail unless --timeouts-count-as-killed is given.

Interpreters for the cross-version step: --pythons "3.10,3.12=/path/python3.12,3.13t" (a version without a path is
found with `uv python find`); default 3.10,3.12,3.14,3.13t; --pythons "" skips the step.
Sibling skills are found next to this skill, then in ~/.config/opencode/skills, then in ~/.claude/skills;
LOOP_SKILLS overrides all.

Before any step, a preflight checks that the installed stage scripts accept every flag this script passes them
(sandbox-build-verify-loop 0a68413 or later: mutant_smoke.py --extended-operators, loop_guard.py new-run).
An older or missing stage skill exits 2 with the missing flags listed, instead of failing halfway with a usage error.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import shlex
import signal
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve()

# Flags this script passes to the sandbox-build-verify-loop scripts. A flag missing from an installed script's
# --help means that copy is older than the change named here.
MUTANT_FLAGS = {
    "--root": "v2.1", "--source": "v2.1", "--test-cmd": "v2.1", "--max-mutants": "v2.1", "--min-killed": "v2.1",
    "--timeout": "v2.1", "--json": "v2.1",
    "--equivalent": "b367dc2 (reviewed equivalent mutants)",
    "--timeouts-count-as-killed": "b367dc2 (timeouts reported separately)",
}
EXTENDED_FLAG = {"--extended-operators": "0a68413 (extended mutation operators)"}
GUARD_RECORD_FLAGS = {
    "--state": "v2", "--passed": "v2", "--failed": "v2", "--error-text": "v2", "--allow-test-update": "v2",
    "--root": "v2",
}
GUARD_SUBCOMMANDS = {"new-run": "0a68413 (per-run iterations; SKILL.md uses it to start a new run)"}


def _quote(path: str) -> str:
    """Quote an interpreter path for a command string that mutant_smoke.py splits with shlex."""
    if os.name == "nt":
        return f'"{path}"' if " " in path else path
    return shlex.quote(path)


def preflight(skills: pathlib.Path, py: str, extended: bool) -> list[str]:
    """Return a list of problems with the installed stage skills; empty when regate can run."""
    sb = skills / "sandbox-build-verify-loop" / "scripts"
    missing = [str(sb / f) for f in ("run_static_gates.py", "loop_guard.py", "mutant_smoke.py") if not (sb / f).is_file()]
    if missing:
        return [f"sandbox-build-verify-loop not found under {skills}: missing {', '.join(missing)} "
                "(install it next to this skill, or set LOOP_SKILLS)"]
    problems: list[str] = []
    rc, mhelp = _run([py, "-X", "utf8", "-B", str(sb / "mutant_smoke.py"), "--help"], timeout=60)
    need = {**MUTANT_FLAGS, **(EXTENDED_FLAG if extended else {})}
    for flag, since in need.items():
        if not re.search(re.escape(flag) + r"\b", mhelp):
            problems.append(f"mutant_smoke.py has no {flag}: update sandbox-build-verify-loop to {since} or later")
    if rc != 0:
        problems.append(f"mutant_smoke.py --help exited {rc}")
    rc, ghelp = _run([py, "-X", "utf8", "-B", str(sb / "loop_guard.py"), "record", "--help"], timeout=60)
    for flag, since in GUARD_RECORD_FLAGS.items():
        if not re.search(re.escape(flag) + r"\b", ghelp):
            problems.append(f"loop_guard.py record has no {flag}: update sandbox-build-verify-loop to {since} or later")
    if rc != 0:
        problems.append(f"loop_guard.py record --help exited {rc}")
    _, gtop = _run([py, "-X", "utf8", "-B", str(sb / "loop_guard.py"), "--help"], timeout=60)
    for sub, since in GUARD_SUBCOMMANDS.items():
        if sub not in gtop:
            problems.append(f"loop_guard.py has no {sub} subcommand: update sandbox-build-verify-loop to {since} or later")
    return problems


def _skills_dir() -> pathlib.Path:
    if os.environ.get("LOOP_SKILLS"):
        return pathlib.Path(os.environ["LOOP_SKILLS"])
    sibling = HERE.parents[2]
    if (sibling / "sandbox-build-verify-loop").is_dir():
        return sibling
    opencode = pathlib.Path.home() / ".config" / "opencode" / "skills"
    if (opencode / "sandbox-build-verify-loop").is_dir():
        return opencode
    return pathlib.Path.home() / ".claude" / "skills"


def _kill_tree(pid: int) -> None:
    if os.name == "nt":
        taskkill = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe")
        subprocess.run([taskkill, "/T", "/F", "/PID", str(pid)], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    else:
        try:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
        except OSError:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass


def _decode(data: str | bytes | None) -> str:
    if data is None:
        return ""
    return data.decode("utf-8", errors="replace") if isinstance(data, bytes) else data


def _run(cmd: list[str], timeout: float | None = None) -> tuple[int, str]:
    env = os.environ.copy()
    for k, v in (
        ("GIT_TERMINAL_PROMPT", "0"), ("PAGER", "cat"), ("PIP_NO_INPUT", "1"),
        ("PYTHONUTF8", "1"), ("PYTHONIOENCODING", "utf-8"), ("PYTHONUNBUFFERED", "1"),
    ):
        env.setdefault(k, v)
    kw: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE,
                "text": True, "encoding": "utf-8", "errors": "replace", "env": env}
    if os.name == "nt":
        kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    try:
        proc = subprocess.Popen(cmd, **kw)
    except FileNotFoundError as exc:
        return 127, f"not found: {exc}"
    eff_timeout = timeout if (timeout is not None and timeout > 0) else None
    try:
        out, err = proc.communicate(timeout=eff_timeout)
        return proc.returncode, _decode(out) + _decode(err)
    except subprocess.TimeoutExpired as exc:
        _kill_tree(proc.pid)
        partial = _decode(exc.stdout) + _decode(exc.stderr)
        try:
            out2, err2 = proc.communicate(timeout=3)
            partial += _decode(out2) + _decode(err2)
        except Exception:
            pass
        diag = "TIMEOUT_ACTIVE_PROGRESS" if partial.strip() else "STALL_HANG"
        return 124, f"{partial}\n[{diag}] timed out after {eff_timeout} s (process tree killed)".strip()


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
    ap.add_argument("--step-timeout", type=float, default=600.0,
                    help="Wall-clock timeout in seconds for each non-mutant step (default 600, 0 = unlimited).")
    ap.add_argument("--pythons", default="3.10,3.12,3.14,3.13t", help="Cross-version interpreters; empty skips.")
    a = ap.parse_args(argv)

    skills = _skills_dir()
    static = skills / "sandbox-build-verify-loop" / "scripts" / "run_static_gates.py"
    guard = skills / "sandbox-build-verify-loop" / "scripts" / "loop_guard.py"
    mut = skills / "sandbox-build-verify-loop" / "scripts" / "mutant_smoke.py"
    leak = skills / "perf-debug-engineering" / "scripts" / "leak_pattern_scan.py"
    root = pathlib.Path(a.root).resolve()
    py = sys.executable
    problems = preflight(skills, py, extended=not a.basic_operators)
    if problems:
        print(f"# regate root={root} source={a.source} skills={skills}\n\n## preflight", flush=True)
        for line in problems:
            print(f"  {line}", flush=True)
        print("preflight_exit=2\nOVERALL FAIL", flush=True)
        return 2
    os.chdir(root)
    ok = True

    def step(name: str, rc: int, out: str, good: bool | None = None) -> None:
        nonlocal ok
        print(f"## {name}\n{out.rstrip()}\n{name.replace(' ', '_')}_exit={rc}\n", flush=True)
        if not (rc == 0 if good is None else good):
            ok = False

    st = a.step_timeout if a.step_timeout > 0 else None
    print(f"# regate root={root} source={a.source} skills={skills} step_timeout={st}\n", flush=True)
    step("static gates", *_run([py, "-X", "utf8", "-B", str(static), "--strict-security",
                                *[p for p in a.static_paths.split(",") if p]], timeout=st))
    rc, out = _run([py, "-X", "utf8", "-B", "-m", "unittest", "discover", "-s", a.tests, "-v"], timeout=st)
    step("unittest", rc, out)
    passed = re.findall(r"^(test_\w+) \(.*\) \.\.\. ok$", out, re.M)
    failed = re.findall(r"^(test_\w+) \(.*\) \.\.\. (?:FAIL|ERROR)$", out, re.M)
    if a.edge_probe:
        step("edge probe", *_run([py, "-X", "utf8", "-B", a.edge_probe], timeout=st))
    gcmd = [py, "-X", "utf8", "-B", str(guard), "record", "--state", a.guard_state, "--root", ".",
            "--passed", ",".join(passed), "--failed", ",".join(failed), "--error-text", "stage-3 regression re-gate"]
    if a.allow_test_update:
        print(f"# allow-test-update: {a.allow_test_update}\n", flush=True)
        gcmd.append("--allow-test-update")
    step("loop_guard record", *_run(gcmd, timeout=st))
    mcmd = [py, "-X", "utf8", "-B", str(mut), "--root", ".", "--source", a.source,
            # -f: stop at the first failure, so a mutant that hangs every test (caught by a per-test watchdog)
            # fails within one watchdog period instead of running into the per-mutant timeout.
            "--test-cmd", f"{_quote(py)} -X utf8 -B -m unittest discover -s {_quote(a.tests)} -f",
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
        step("leak scan", *_run([py, "-B", str(leak), *[p for p in a.static_paths.split(",") if p][:1]], timeout=st))
    else:
        step("leak scan", 127, f"not found: {leak}")
    for ver, path in _parse_pythons(a.pythons).items():
        if path is None:
            rc, out = _run(["uv", "python", "find", ver], timeout=60)
            path = out.strip().splitlines()[-1] if rc == 0 and out.strip() else ""
        if not path:
            step(f"python {ver}", 127, "interpreter not found (`uv python install <version>` or --pythons VER=PATH)")
            continue
        _, hdr = _run([path, "-B", "-c", "import sys,unicodedata;print(sys.version.split()[0], 'UCD', "
                       "unicodedata.unidata_version, 'GIL', getattr(sys,'_is_gil_enabled',lambda:True)())"], timeout=30)
        rc, out = _run([path, "-X", "utf8", "-B", "-m", "unittest", "discover", "-s", a.tests], timeout=st)
        tail = out.strip().splitlines()
        step(f"python {ver}", rc, hdr.strip() + "\n" + (tail[-1] if tail else "") +
             ("  (" + tail[-3] + ")" if len(tail) >= 3 else ""))
    print("OVERALL", "PASS" if ok else "FAIL", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
