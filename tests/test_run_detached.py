"""Tests for the detached runner (.claude/skills/loop-engineering/scripts/run_detached.py)."""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

RUN_DETACHED = (pathlib.Path(__file__).resolve().parents[1]
                / ".claude" / "skills" / "loop-engineering" / "scripts" / "run_detached.py")


def _shell_py(code: str) -> str:
    """A shell command (for --before/--after) that runs `code` with this interpreter, on cmd.exe or sh."""
    exe = f'"{sys.executable}"'
    return f'{exe} -c "{code}"'


class RunDetachedTests(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self._td.name) / "runs"

    def tearDown(self) -> None:
        self._td.cleanup()

    def rd(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-X", "utf8", "-B", str(RUN_DETACHED), *args],
                              capture_output=True, text=True, encoding="utf-8", check=False, timeout=120)

    def start(self, name: str, *cmd: str, before: str | None = None, after: str | None = None):
        args = ["start", "--dir", str(self.dir), "--name", name]
        if before is not None:
            args += ["--before", before]
        if after is not None:
            args += ["--after", after]
        return self.rd(*args, "--", *cmd)

    def wait(self, name: str, timeout: float = 60.0) -> tuple[int, dict]:
        r = self.rd("wait", "--dir", str(self.dir), "--name", name, "--timeout", str(timeout), "--poll", "0.2")
        return r.returncode, json.loads(r.stdout)

    def test_command_runs_detached_and_writes_log_and_done_file(self) -> None:
        r = self.start("ok", sys.executable, "-c", "print('hello from child')")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["status"], "STARTED")
        rc, s = self.wait("ok")
        self.assertEqual((rc, s["state"], s["exit_code"]), (0, "DONE", 0), s)
        log = (self.dir / "ok.log").read_text(encoding="utf-8")
        self.assertIn("hello from child", log)
        self.assertIn("# command end", log)
        self.assertTrue((self.dir / "ok.pid.json").exists())

    def test_command_exit_code_is_recorded(self) -> None:
        self.start("fail", sys.executable, "-c", "import sys; sys.exit(7)")
        rc, s = self.wait("fail")
        self.assertEqual((rc, s["exit_code"]), (0, 7), s)

    def test_after_runs_even_when_the_command_fails(self) -> None:
        marker = pathlib.Path(self._td.name) / "after_ran.txt"
        self.start("after", sys.executable, "-c", "import sys; sys.exit(3)",
                   after=_shell_py(f"open(r'{marker}', 'w').write('x')"))
        rc, s = self.wait("after")
        self.assertEqual((s["exit_code"], s["after_exit"]), (3, 0), s)
        self.assertTrue(marker.exists())

    def test_failed_before_skips_the_command_but_runs_after(self) -> None:
        marker = pathlib.Path(self._td.name) / "command_ran.txt"
        self.start("before", sys.executable, "-c", f"open(r'{marker}', 'w').write('x')",
                   before=_shell_py("import sys; sys.exit(5)"), after=_shell_py("pass"))
        rc, s = self.wait("before")
        self.assertEqual((s["before_exit"], s["exit_code"], s["after_exit"]), (5, 125, 0), s)
        self.assertFalse(marker.exists(), "the command must not run after a failed --before")

    def test_start_refuses_to_overwrite_an_earlier_run(self) -> None:
        self.start("once", sys.executable, "-c", "pass")
        self.wait("once")
        before = (self.dir / "once.log").read_text(encoding="utf-8")
        r = self.start("once", sys.executable, "-c", "print('second')")
        self.assertEqual(r.returncode, 2)
        self.assertIn("refusing", r.stderr)
        self.assertEqual((self.dir / "once.log").read_text(encoding="utf-8"), before)

    def test_start_without_a_command_is_refused(self) -> None:
        r = self.rd("start", "--dir", str(self.dir), "--name", "empty")
        self.assertEqual(r.returncode, 2)
        self.assertIn("no command", r.stderr)

    def test_wait_returns_3_while_running_then_0_when_done(self) -> None:
        self.start("slow", sys.executable, "-c", "import time; time.sleep(4)")
        rc, s = self.wait("slow", timeout=0.5)
        self.assertEqual((rc, s["state"]), (3, "RUNNING"), s)
        r = self.rd("status", "--dir", str(self.dir), "--name", "slow")
        self.assertIn(r.returncode, (0, 3))
        rc, s = self.wait("slow", timeout=60)
        self.assertEqual((rc, s["state"]), (0, "DONE"), s)

    def test_status_without_any_run_files_is_unknown(self) -> None:
        self.dir.mkdir(parents=True)
        r = self.rd("status", "--dir", str(self.dir), "--name", "nothing")
        self.assertEqual(r.returncode, 4)
        self.assertEqual(json.loads(r.stdout)["state"], "UNKNOWN")

    def test_process_gone_without_done_file_is_reported(self) -> None:
        self.dir.mkdir(parents=True)
        p = subprocess.Popen([sys.executable, "-c", "pass"])
        p.wait()
        (self.dir / "ghost.pid.json").write_text(json.dumps({"pid": p.pid}), encoding="utf-8")
        r = self.rd("status", "--dir", str(self.dir), "--name", "ghost")
        self.assertEqual(r.returncode, 4, r.stdout)
        self.assertEqual(json.loads(r.stdout)["state"], "GONE")

    def test_max_runtime_classifies_active_progress_and_runs_after(self) -> None:
        marker = pathlib.Path(self._td.name) / "after_max.txt"
        r = self.rd(
            "start", "--dir", str(self.dir), "--name", "max_active",
            "--max-runtime", "1.5", "--after", _shell_py(f"open(r'{marker}', 'w').write('ok')"), "--",
            sys.executable, "-u", "-c",
            "import time\nfor i in range(100):\n    print('step', i, flush=True)\n    time.sleep(0.1)\n",
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        rc, s = self.wait("max_active", timeout=60)
        self.assertEqual((rc, s["exit_code"], s["termination"], s["diagnosis"]),
                         (0, 124, "TIMEOUT_ACTIVE_PROGRESS", "TIMEOUT_ACTIVE_PROGRESS"), s)
        self.assertTrue(marker.exists())

    def test_max_runtime_detects_chatty_spin_loop(self) -> None:
        r = self.rd(
            "start", "--dir", str(self.dir), "--name", "spin_loop", "--max-runtime", "1.4", "--",
            sys.executable, "-u", "-c",
            "import time\nwhile True:\n    print('Retrying connection...', flush=True)\n    time.sleep(0.05)\n",
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        rc, s = self.wait("spin_loop", timeout=60)
        self.assertEqual((rc, s["termination"], s["diagnosis"]), (0, "CHATTY_SPIN_LOOP", "CHATTY_SPIN_LOOP"), s)

    def test_stall_watchdog_kills_idle_deadlock_and_stop_cleans_up(self) -> None:
        r = self.rd(
            "start", "--dir", str(self.dir), "--name", "idle_dead",
            "--max-runtime", "20", "--stall-timeout", "1.2", "--",
            sys.executable, "-c", "import time; time.sleep(20)",
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        rc, s = self.wait("idle_dead", timeout=60)
        self.assertEqual((rc, s["exit_code"], s["termination"], s["diagnosis"]),
                         (0, 125, "STALL_HANG", "IDLE_DEADLOCK_HANG"), s)

        r2 = self.rd(
            "start", "--dir", str(self.dir), "--name", "manual_stop", "--",
            sys.executable, "-c", "import time; time.sleep(30)",
        )
        self.assertEqual(r2.returncode, 0, r2.stderr)
        rw = self.rd("wait", "--dir", str(self.dir), "--name", "manual_stop",
                     "--timeout", "10", "--poll", "0.2", "--stall-timeout", "1.2")
        self.assertEqual(rw.returncode, 5, rw.stdout + rw.stderr)
        self.assertEqual(json.loads(rw.stdout)["state"], "STALLED")
        rs = self.rd("stop", "--dir", str(self.dir), "--name", "manual_stop")
        self.assertEqual(rs.returncode, 0, rs.stdout + rs.stderr)
        st = self.rd("status", "--dir", str(self.dir), "--name", "manual_stop")
        self.assertEqual(json.loads(st.stdout)["termination"], "STOPPED")


if __name__ == "__main__":
    unittest.main()
