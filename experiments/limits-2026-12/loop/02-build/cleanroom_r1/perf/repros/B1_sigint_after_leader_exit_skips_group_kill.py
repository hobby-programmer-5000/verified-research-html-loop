"""B1 (POSIX): AC-L6-3 holds only for the mocked interrupt. With a real Ctrl-C (SIGINT to bench_guard) while the
command's leader has already exited and a background child still holds the output pipes, Popen.communicate()'s own
KeyboardInterrupt handler waits up to 0.25 s and reaps the zombie leader; returncode is then set, so _kill_tree()
skips os.killpg() and the background child (still in the group) keeps running after bench_guard has exited.
The timeout path in the same situation does kill it (control).

Run: python3 -X utf8 -B b1_sigint_after_leader_exit_skips_group_kill.py   (temp dir only; kills its survivors)
"""
import os, signal, subprocess, sys, tempfile, time
from pathlib import Path

if os.name == "nt":
    print("SKIPPED: POSIX only"); sys.exit(0)
CUR = Path(os.environ.get("PERF_CURRENT", Path(__file__).resolve().parent.parent / "current"))
BENCH = CUR / "skills/perf-debug-engineering/scripts/bench_guard.py"


def state(pid):
    return subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()


def wait_pid(path):
    end = time.monotonic() + 10
    while time.monotonic() < end:
        t = path.read_text().strip() if path.exists() else ""
        if t.isdigit():
            return int(t)
        time.sleep(0.05)
    raise SystemExit("no pid")


def trial(interrupt: bool):
    with tempfile.TemporaryDirectory() as td:
        pidfile = Path(td) / "bg.pid"
        # The leader (sh) exits at once; the background sleep inherits stdout/stderr and stays in the group.
        cmd = f"sh -c 'sleep 30 & echo $! > {pidfile}'"
        p = subprocess.Popen([sys.executable, "-B", str(BENCH), "--cmd-before", cmd, "--timeout",
                              "60" if interrupt else "2", "--runs", "1", "--warmup-ms", "0", "--json"],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        pid = wait_pid(pidfile)
        if interrupt:
            time.sleep(1.0)
            p.send_signal(signal.SIGINT)  # what a terminal Ctrl-C delivers to bench_guard (the child has no tty)
        out, err = p.communicate(timeout=30)
        time.sleep(0.3)
        st = state(pid)
        alive = bool(st) and not st.startswith("Z")
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        tail = (err.strip().splitlines() or [""])[-1]
        return p.returncode, alive, st, tail


rc_t, alive_t, st_t, _ = trial(False)
rc_i, alive_i, st_i, tail = trial(True)
print(f"timeout path  : bench_guard rc={rc_t}, background sleep alive afterwards={alive_t} ({st_t!r})")
print(f"Ctrl-C path   : bench_guard rc={rc_i} ({tail}), background sleep alive afterwards={alive_i} ({st_i!r})")
print("REPRODUCED" if alive_i and not alive_t else "NOT_REPRODUCED")
