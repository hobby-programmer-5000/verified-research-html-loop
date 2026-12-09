"""Tests for the loop-engineering stage ledger (.claude/skills/loop-engineering/scripts/loop_state.py)."""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest

LOOP_STATE = (pathlib.Path(__file__).resolve().parents[1]
              / ".claude" / "skills" / "loop-engineering" / "scripts" / "loop_state.py")


class LoopStateTests(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self._td.name)

    def tearDown(self) -> None:
        self._td.cleanup()

    def run_ls(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-X", "utf8", "-B", str(LOOP_STATE), *args],
            cwd=self.dir, capture_output=True, text=True, encoding="utf-8", check=False,
        )

    def artifact(self, name: str, age_s: float = 0.0) -> str:
        p = self.dir / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("evidence\n", encoding="utf-8")
        if age_s:
            t = time.time() - age_s
            os.utime(p, (t, t))
        return name

    def pass_stage(self, stage: str, *extra: str) -> subprocess.CompletedProcess[str]:
        self.assertEqual(self.run_ls("start", "--stage", stage).returncode, 0)
        return self.run_ls("finish", "--stage", stage, "--status", "VERIFIED_PASS",
                           "--artifact", self.artifact(f"{stage}.md"), *extra)

    def test_order_violation_and_full_pass(self) -> None:
        self.assertEqual(self.run_ls("init", "--goal", "g").returncode, 0)
        self.assertEqual(self.run_ls("start", "--stage", "build").returncode, 20)
        self.assertEqual(self.pass_stage("research").returncode, 0)
        self.assertEqual(self.pass_stage("build").returncode, 0)
        r = self.pass_stage("perf", "--regression-evidence", self.artifact("reg.log"))
        self.assertEqual(r.returncode, 0, r.stderr)
        st = self.run_ls("status", "--markdown")
        self.assertEqual(st.returncode, 0)
        self.assertIn("status: COMPLETE\n", st.stdout)

    def test_partial_stage_is_not_reported_as_plain_complete(self) -> None:
        self.run_ls("init")
        self.pass_stage("research")
        self.pass_stage("build")
        self.run_ls("start", "--stage", "perf")
        r = self.run_ls("finish", "--stage", "perf", "--status", "PARTIAL_VERIFIED",
                        "--artifact", self.artifact("bench.json"),
                        "--regression-evidence", self.artifact("reg.log"), "--note", "P-1 missed")
        self.assertEqual(r.returncode, 0, r.stderr)
        st = self.run_ls("status", "--markdown")
        self.assertEqual(st.returncode, 3)
        self.assertIn("COMPLETE_WITH_PARTIAL", st.stdout)
        self.assertEqual(json.loads(self.run_ls("status", "--json").stdout)["exit_code"], 3)

    def test_evidence_older_than_start_is_rejected(self) -> None:
        self.run_ls("init")
        old = self.artifact("loop/01-research/spec.md", age_s=600)
        self.run_ls("start", "--stage", "research")
        r = self.run_ls("finish", "--stage", "research", "--status", "VERIFIED_PASS", "--artifact", old)
        self.assertEqual(r.returncode, 24, r.stdout + r.stderr)
        self.assertIn("STALE_EVIDENCE", r.stderr)
        # stage stays IN_PROGRESS, so it can still be finished properly
        r2 = self.run_ls("finish", "--stage", "research", "--status", "VERIFIED_PASS", "--artifact", old,
                         "--allow-preexisting", "spec carried over from run 1")
        self.assertEqual(r2.returncode, 0, r2.stderr)
        md = self.run_ls("status", "--markdown").stdout
        self.assertIn("reused pre-existing evidence", md)
        self.assertIn("spec carried over from run 1", md)

    def test_stale_directory_and_regression_evidence(self) -> None:
        self.run_ls("init")
        self.pass_stage("research")
        self.pass_stage("build")
        self.run_ls("start", "--stage", "perf")
        old_log = self.artifact("reg.log", age_s=600)
        r = self.run_ls("finish", "--stage", "perf", "--status", "VERIFIED_PASS",
                        "--artifact", self.artifact("bench/out.json"), "--regression-evidence", old_log)
        self.assertEqual(r.returncode, 24, r.stderr)
        self.artifact("reg.log")  # re-produced inside the stage
        r2 = self.run_ls("finish", "--stage", "perf", "--status", "VERIFIED_PASS",
                         "--artifact", "bench", "--regression-evidence", "reg.log")
        self.assertEqual(r2.returncode, 0, r2.stderr)

    def test_missing_evidence_and_backedge_budget(self) -> None:
        self.run_ls("init", "--max-backedges", "1")
        self.run_ls("start", "--stage", "research")
        r = self.run_ls("finish", "--stage", "research", "--status", "VERIFIED_PASS", "--artifact", "nope.md")
        self.assertEqual(r.returncode, 21)
        self.run_ls("finish", "--stage", "research", "--status", "VERIFIED_PASS", "--artifact", self.artifact("a.md"))
        self.pass_stage("build")
        self.assertEqual(self.run_ls("backedge", "--from", "build", "--to", "research", "--reason", "x").returncode, 0)
        self.pass_stage("research")
        self.pass_stage("build")
        self.assertEqual(self.run_ls("backedge", "--from", "build", "--to", "research", "--reason", "y").returncode, 22)
        self.assertEqual(self.run_ls("status").returncode, 2)


if __name__ == "__main__":
    unittest.main()
