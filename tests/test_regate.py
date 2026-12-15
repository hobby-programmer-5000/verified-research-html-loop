"""Tests for the loop-engineering regression re-gate (.claude/skills/loop-engineering/scripts/regate.py).

Most tests run regate against stub stage scripts in a temporary LOOP_SKILLS folder, so they need neither
sandbox-build-verify-loop nor perf-debug-engineering. One test runs the real stage skills when they are installed
in ~/.claude/skills and is skipped otherwise.
"""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import textwrap
import unittest

REGATE = (pathlib.Path(__file__).resolve().parents[1]
          / ".claude" / "skills" / "loop-engineering" / "scripts" / "regate.py")

ALL_MUTANT_FLAGS = ["--root", "--source", "--test-cmd", "--max-mutants", "--min-killed", "--timeout", "--json",
                    "--equivalent", "--timeouts-count-as-killed", "--extended-operators"]
RECORD_FLAGS = ["--state", "--passed", "--failed", "--error-text", "--allow-test-update", "--root"]

MUTANT_STUB = '''
import argparse, json, os, sys
ap = argparse.ArgumentParser()
for flag in {flags!r}:
    if flag in ("--equivalent",):
        ap.add_argument(flag, action="append", default=[])
    elif flag in ("--json", "--timeouts-count-as-killed", "--extended-operators"):
        ap.add_argument(flag, action="store_true")
    else:
        ap.add_argument(flag)
a = ap.parse_args()
with open(os.environ["STUB_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({{"tool": "mutant", "argv": sys.argv[1:]}}) + "\\n")
result = json.loads(os.environ.get("STUB_MUTANT_JSON") or json.dumps({{
    "status": "PASS", "operators": "basic+extended", "mutation_sites_total": 2, "mutation_sites_pool": 2,
    "mutants_tested": 2, "mutants_killed": 2, "mutants_timed_out": 0, "mutants_declared_equivalent": 0,
    "kill_rate_pct": 100.0, "warnings": [],
    "results": [{{"id": 1, "line": 2, "kind": "binop", "from": "Add", "to": "Sub", "result": "KILLED"}},
                {{"id": 2, "line": 2, "kind": "const", "from": 1, "to": 2, "result": "KILLED"}}]}}))
print(json.dumps(result))
sys.exit(0 if result["status"] == "PASS" else 1)
'''

GUARD_STUB = '''
import argparse, json, os, sys
ap = argparse.ArgumentParser()
sub = ap.add_subparsers(dest="cmd", required=True)
rec = sub.add_parser("record")
for flag in {flags!r}:
    if flag == "--allow-test-update":
        rec.add_argument(flag, action="store_true")
    else:
        rec.add_argument(flag)
for name in {subs!r}:
    sub.add_parser(name)
a = ap.parse_args()
with open(os.environ["STUB_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({{"tool": "guard", "argv": sys.argv[1:]}}) + "\\n")
print(json.dumps({{"decision": "CONTINUE"}}))
sys.exit(int(os.environ.get("STUB_GUARD_RC", "0")))
'''

PLAIN_STUB = '''
import json, os, sys
with open(os.environ["STUB_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({{"tool": "{name}", "argv": sys.argv[1:]}}) + "\\n")
print("{name} ok")
'''


def _load_regate():
    spec = importlib.util.spec_from_file_location("regate_under_test", REGATE)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class RegateTests(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        base = pathlib.Path(self._td.name)
        self.skills = base / "skills"
        self.project = base / "project dir"  # a space, to check quoting
        self.log = base / "stub_calls.jsonl"
        self.log.write_text("", encoding="utf-8")
        self.write_stubs()
        (self.project / "src").mkdir(parents=True)
        (self.project / "tests").mkdir()
        (self.project / "src" / "m.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        self.write_tests(passing=True)

    def tearDown(self) -> None:
        self._td.cleanup()

    def write_stubs(self, mutant_flags=ALL_MUTANT_FLAGS, record_flags=RECORD_FLAGS, subs=("new-run",)) -> None:
        sb = self.skills / "sandbox-build-verify-loop" / "scripts"
        perf = self.skills / "perf-debug-engineering" / "scripts"
        sb.mkdir(parents=True, exist_ok=True)
        perf.mkdir(parents=True, exist_ok=True)
        (sb / "mutant_smoke.py").write_text(MUTANT_STUB.format(flags=list(mutant_flags)), encoding="utf-8")
        (sb / "loop_guard.py").write_text(GUARD_STUB.format(flags=list(record_flags), subs=list(subs)),
                                          encoding="utf-8")
        (sb / "run_static_gates.py").write_text(PLAIN_STUB.format(name="static"), encoding="utf-8")
        (perf / "leak_pattern_scan.py").write_text(PLAIN_STUB.format(name="leak"), encoding="utf-8")

    def write_tests(self, passing: bool) -> None:
        expected = 5 if passing else 6
        (self.project / "tests" / "test_m.py").write_text(textwrap.dedent(f"""
            import pathlib, sys, unittest
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
            from m import add

            class T(unittest.TestCase):
                def test_add(self):
                    self.assertEqual(add(2, 3), {expected})
            """), encoding="utf-8")

    def regate(self, *extra: str, env: dict | None = None) -> subprocess.CompletedProcess[str]:
        e = {**os.environ, "LOOP_SKILLS": str(self.skills), "STUB_LOG": str(self.log), **(env or {})}
        return subprocess.run(
            [sys.executable, "-X", "utf8", "-B", str(REGATE), "--root", str(self.project), "--source", "src/m.py",
             "--pythons", "", *extra],
            capture_output=True, text=True, encoding="utf-8", env=e, check=False, timeout=300)

    def calls(self, tool: str) -> list[list[str]]:
        lines = [json.loads(x) for x in self.log.read_text(encoding="utf-8").splitlines() if x.strip()]
        return [c["argv"] for c in lines if c["tool"] == tool]

    # --- preflight -------------------------------------------------------------------------------------------------

    def test_current_stage_scripts_pass(self) -> None:
        r = self.regate()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.strip().splitlines()[-1], "OVERALL PASS")
        for name in ("static_gates_exit=0", "unittest_exit=0", "loop_guard_record_exit=0", "mutant_smoke_exit=0",
                     "leak_scan_exit=0"):
            self.assertIn(name, r.stdout)
        self.assertIn("--extended-operators", self.calls("mutant")[0])

    def test_sandbox_without_extended_operators_fails_preflight(self) -> None:
        self.write_stubs(mutant_flags=[f for f in ALL_MUTANT_FLAGS if f != "--extended-operators"])
        r = self.regate()
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("mutant_smoke.py has no --extended-operators", r.stdout)
        self.assertIn("0a68413", r.stdout)
        self.assertEqual(r.stdout.strip().splitlines()[-1], "OVERALL FAIL")
        self.assertNotIn("## unittest", r.stdout, "no gate may run after a failed preflight")
        self.assertEqual(self.calls("static"), [])

    def test_basic_operators_do_not_need_the_extended_flag(self) -> None:
        self.write_stubs(mutant_flags=[f for f in ALL_MUTANT_FLAGS if f != "--extended-operators"])
        r = self.regate("--basic-operators")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("--extended-operators", self.calls("mutant")[0])

    def test_sandbox_without_equivalent_flag_fails_preflight(self) -> None:
        self.write_stubs(mutant_flags=[f for f in ALL_MUTANT_FLAGS if f != "--equivalent"])
        r = self.regate("--basic-operators")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("mutant_smoke.py has no --equivalent", r.stdout)
        self.assertIn("b367dc2", r.stdout)

    def test_loop_guard_without_new_run_fails_preflight(self) -> None:
        self.write_stubs(subs=())
        r = self.regate()
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("loop_guard.py has no new-run subcommand", r.stdout)

    def test_missing_sandbox_skill_fails_preflight(self) -> None:
        (self.skills / "sandbox-build-verify-loop" / "scripts" / "mutant_smoke.py").unlink()
        r = self.regate()
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("sandbox-build-verify-loop not found", r.stdout)

    # --- gate results ------------------------------------------------------------------------------------------------

    def test_failing_suite_fails_the_gate(self) -> None:
        self.write_tests(passing=False)
        r = self.regate()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("unittest_exit=1", r.stdout)
        self.assertEqual(r.stdout.strip().splitlines()[-1], "OVERALL FAIL")
        guard = self.calls("guard")[0]
        self.assertEqual(guard[guard.index("--failed") + 1], "test_add")

    def test_loop_guard_stop_fails_the_gate(self) -> None:
        r = self.regate(env={"STUB_GUARD_RC": "13"})
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("loop_guard_record_exit=13", r.stdout)

    def mutant_json(self, results, pool=None, tested=None, status="PASS") -> str:
        return json.dumps({"status": status, "mutation_sites_total": len(results),
                           "mutation_sites_pool": len(results) if pool is None else pool,
                           "mutants_tested": len(results) if tested is None else tested,
                           "mutants_killed": sum(r["result"] == "KILLED" for r in results), "results": results})

    def test_undeclared_survivor_fails_the_gate(self) -> None:
        js = self.mutant_json([{"id": 1, "line": 2, "kind": "binop", "from": "Add", "to": "Sub", "result": "KILLED"},
                               {"id": 7, "line": 2, "kind": "const", "from": 0, "to": -1, "result": "SURVIVED"}])
        r = self.regate(env={"STUB_MUTANT_JSON": js})
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("undeclared survivors or timeouts: [7]", r.stdout)

    def test_timeout_counts_as_an_undeclared_survivor(self) -> None:
        js = self.mutant_json([{"id": 3, "line": 2, "kind": "cmp", "from": "Lt", "to": "LtE", "result": "TIMEOUT"}])
        r = self.regate(env={"STUB_MUTANT_JSON": js})
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("undeclared survivors or timeouts: [3]", r.stdout)

    def test_declared_equivalent_mutant_passes_and_is_forwarded(self) -> None:
        js = self.mutant_json([{"id": 1, "line": 2, "kind": "binop", "from": "Add", "to": "Sub", "result": "KILLED"},
                               {"id": 7, "line": 2, "kind": "const", "from": 0, "to": -1,
                                "result": "EQUIVALENT", "equivalence_reason": "proof E-7"}])
        r = self.regate("--equivalent", "7=proof E-7", env={"STUB_MUTANT_JSON": js})
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("equivalent: proof E-7", r.stdout)
        argv = self.calls("mutant")[0]
        self.assertEqual(argv[argv.index("--equivalent") + 1], "7=proof E-7")

    def test_untested_sites_fail_the_gate(self) -> None:
        js = self.mutant_json([{"id": 1, "line": 2, "kind": "binop", "from": "Add", "to": "Sub", "result": "KILLED"}],
                              pool=4, tested=1)
        r = self.regate(env={"STUB_MUTANT_JSON": js})
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("not every mutation site was tested", r.stdout)

    def test_mutant_test_command_quotes_the_interpreter_and_stops_at_first_failure(self) -> None:
        self.regate()
        argv = self.calls("mutant")[0]
        cmd = argv[argv.index("--test-cmd") + 1]
        self.assertTrue(cmd.endswith(" -f"), cmd)
        mod = _load_regate()
        self.assertTrue(cmd.startswith(mod._quote(sys.executable) + " "), cmd)

    def test_quote_keeps_a_path_with_spaces_in_one_argument(self) -> None:
        mod = _load_regate()
        quoted = mod._quote("C:/Program Files/Python/python.exe" if os.name == "nt" else "/opt/my python/bin/python")
        import shlex
        parts = shlex.split(quoted + " -m unittest", posix=(os.name != "nt"))
        self.assertEqual(len(parts), 3, parts)

    def test_run_timeout_preserves_partial_output_and_classifies(self) -> None:
        mod = _load_regate()
        rc1, out1 = mod._run(
            [sys.executable, "-u", "-c", "import time; print('PARTIAL_OK', flush=True); time.sleep(10)"],
            timeout=1.0,
        )
        self.assertEqual(rc1, 124)
        self.assertIn("PARTIAL_OK", out1)
        self.assertIn("[TIMEOUT_ACTIVE_PROGRESS]", out1)
        rc2, out2 = mod._run([sys.executable, "-c", "import time; time.sleep(10)"], timeout=1.0)
        self.assertEqual(rc2, 124)
        self.assertIn("[STALL_HANG]", out2)


REAL_SKILLS = pathlib.Path(os.environ.get("LOOP_SKILLS_REAL", pathlib.Path.home() / ".claude" / "skills"))


@unittest.skipUnless((REAL_SKILLS / "sandbox-build-verify-loop" / "scripts" / "mutant_smoke.py").is_file()
                     and (REAL_SKILLS / "perf-debug-engineering" / "scripts" / "leak_pattern_scan.py").is_file(),
                     "real stage skills not installed")
class RegateWithRealStageSkills(unittest.TestCase):
    def test_small_project_passes_with_the_installed_stage_skills(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = pathlib.Path(td) / "proj"
            (proj / "src").mkdir(parents=True)
            (proj / "tests").mkdir()
            (proj / "src" / "m.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
            (proj / "tests" / "test_m.py").write_text(textwrap.dedent("""
                import pathlib, sys, unittest
                sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
                from m import add

                class T(unittest.TestCase):
                    def test_add(self):
                        self.assertEqual(add(2, 3), 5)
                """), encoding="utf-8")
            guard = REAL_SKILLS / "sandbox-build-verify-loop" / "scripts" / "loop_guard.py"
            env = {**os.environ, "LOOP_SKILLS": str(REAL_SKILLS)}
            init = subprocess.run([sys.executable, "-B", str(guard), "init", "--state",
                                   str(proj / ".loop-engineering" / "loop_guard.json"), "--root", str(proj)],
                                  capture_output=True, text=True, encoding="utf-8", env=env, check=False)
            self.assertEqual(init.returncode, 0, init.stdout + init.stderr)
            r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(REGATE), "--root", str(proj),
                                "--source", "src/m.py", "--pythons", ""],
                               capture_output=True, text=True, encoding="utf-8", env=env, check=False, timeout=600)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("mutant_smoke_exit=0", r.stdout)


if __name__ == "__main__":
    unittest.main()
