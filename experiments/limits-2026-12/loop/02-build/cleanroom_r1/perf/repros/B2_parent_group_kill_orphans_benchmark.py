"""B2 (POSIX): start_new_session=True moves the benchmark out of bench_guard's process group. A supervisor that stops
bench_guard by signalling its group (GNU `timeout`, which signals its own process group; a CI step cancel; a harness
using killpg) used to stop the benchmark too; now SIGTERM kills only bench_guard (no Python exception, so the
BaseException handler never runs) and the benchmark tree keeps running, orphaned. Control: the same run with
_popen_kwargs() patched to {} (HEAD behaviour) does not leave it running.

Run: python3 -X utf8 -B b2_parent_group_kill_orphans_benchmark.py   (temp dir only; kills its survivors)
"""
import os, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path

if os.name == "nt" or not shutil.which("timeout"):
    print("SKIPPED: POSIX with GNU timeout only"); sys.exit(0)
CUR = Path(os.environ.get("PERF_CURRENT", Path(__file__).resolve().parent.parent / "current"))
SCRIPTS = CUR / "skills/perf-debug-engineering/scripts"
WRAP = ("import sys; sys.path.insert(0, sys.argv.pop(1)); import bench_guard as b\n"
        "if sys.argv.pop(1) == 'head': b._popen_kwargs = lambda: {}\n"
        "sys.exit(b.main())\n")


def state(pid):
    return subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()


def trial(mode):
    with tempfile.TemporaryDirectory() as td:
        pidfile = Path(td) / "bench.pid"
        cmd = f"sh -c 'sleep 30 & echo $! > {pidfile}; wait'"
        p = subprocess.run(["timeout", "-s", "TERM", "3", sys.executable, "-B", "-c", WRAP, str(SCRIPTS), mode,
                            "--cmd-before", cmd, "--timeout", "60", "--runs", "1", "--warmup-ms", "0", "--json"],
                           capture_output=True, text=True, timeout=60)
        time.sleep(0.5)
        pid = int(pidfile.read_text().strip())
        st = state(pid)
        alive = bool(st) and not st.startswith("Z")
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        return p.returncode, alive, st


rc_h, alive_h, st_h = trial("head")
rc_c, alive_c, st_c = trial("current")
print(f"HEAD-like (same group) : timeout rc={rc_h}, benchmark alive after bench_guard stopped={alive_h} ({st_h!r})")
print(f"current (new session)  : timeout rc={rc_c}, benchmark alive after bench_guard stopped={alive_c} ({st_c!r})")
print("REPRODUCED" if alive_c and not alive_h else "NOT_REPRODUCED")
