#!/usr/bin/env python3
"""Run a long command (over ~10 minutes) detached from the agent's shell and check its end by a DONE file.

Agent tool calls time out and background shells can be killed, which loses a half-finished benchmark. This runs
the command in its own process group, writes its output to a log, and writes `<name>.done.json` with the exit code
when it ends. An optional --before command runs first (e.g. switch the power plan) and --after always runs last
(restore it), even when the command fails.

  start  python run_detached.py start --dir RUNDIR --name perf --before "..." --after "..." -- bash run_perf.sh
  wait   python run_detached.py wait  --dir RUNDIR --name perf --timeout 540   (exit 0 done / 3 still running /
                                                                             4 gone without a DONE file)
  status python run_detached.py status --dir RUNDIR --name perf

`wait` returns within --timeout so each agent tool call stays short; call it again while it exits 3.
Existing logs are never overwritten: `start` refuses a name whose log or DONE file already exists.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import subprocess
import sys
import time


def _paths(d: pathlib.Path, name: str) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]:
    return d / f"{name}.log", d / f"{name}.done.json", d / f"{name}.pid.json"


def _now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _alive(pid: int) -> bool:
    if os.name == "nt":
        # Ask the kernel directly: `tasklist` prints localized text (CP949 on Korean Windows), which failed to decode
        # under -X utf8 exactly when the process was gone.
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        k32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
        k32.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ctypes.get_last_error() == 5  # ERROR_ACCESS_DENIED: it exists but belongs to someone else
        try:
            code = wintypes.DWORD()
            if not k32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == 259  # STILL_ACTIVE
        finally:
            k32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def cmd_start(a: argparse.Namespace) -> int:
    d = pathlib.Path(a.dir).resolve()
    d.mkdir(parents=True, exist_ok=True)
    log, done, pidf = _paths(d, a.name)
    if log.exists() or done.exists():
        print(f"refusing: {log.name} or {done.name} already exists in {d}; pick a new --name", file=sys.stderr)
        return 2
    if not a.command:
        print("no command after --", file=sys.stderr)
        return 2
    child = [sys.executable, "-X", "utf8", str(pathlib.Path(__file__).resolve()), "_child", "--dir", str(d),
             "--name", a.name, "--before", a.before or "", "--after", a.after or "", "--", *a.command]
    kw: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
                "cwd": os.getcwd()}
    if os.name == "nt":
        kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
    else:
        kw["start_new_session"] = True
    p = subprocess.Popen(child, **kw)
    pidf.write_text(json.dumps({"pid": p.pid, "started": _now(), "command": a.command}, indent=2), encoding="utf-8")
    print(json.dumps({"status": "STARTED", "pid": p.pid, "log": str(log), "done": str(done)}))
    return 0


def cmd_child(a: argparse.Namespace) -> int:
    d = pathlib.Path(a.dir)
    log, done, _ = _paths(d, a.name)
    rc_before = rc = rc_after = None
    with log.open("a", encoding="utf-8", errors="replace") as f:
        def run(label: str, cmd, shell: bool) -> int:
            f.write(f"# {label} start {_now()}: {cmd}\n")
            f.flush()
            r = subprocess.run(cmd, shell=shell, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
            f.write(f"# {label} end {_now()} exit={r.returncode}\n")
            f.flush()
            return r.returncode
        try:
            if a.before:
                rc_before = run("before", a.before, True)
            if rc_before in (None, 0):
                rc = run("command", a.command, False)
        finally:
            if a.after:
                rc_after = run("after", a.after, True)
    done.write_text(json.dumps({"exit_code": rc if rc is not None else 125, "before_exit": rc_before,
                                "after_exit": rc_after, "ended": _now()}, indent=2), encoding="utf-8")
    return 0


def _state(d: pathlib.Path, name: str) -> dict:
    log, done, pidf = _paths(d, name)
    if done.exists():
        return {"state": "DONE", **json.loads(done.read_text(encoding="utf-8")), "log": str(log)}
    if not pidf.exists():
        return {"state": "UNKNOWN", "message": f"no {pidf.name}"}
    pid = json.loads(pidf.read_text(encoding="utf-8"))["pid"]
    if _alive(pid):
        return {"state": "RUNNING", "pid": pid, "log": str(log)}
    time.sleep(2)  # the DONE file may land just after the process exits
    if done.exists():
        return _state(d, name)
    return {"state": "GONE", "pid": pid, "log": str(log),
            "message": "process ended without a DONE file (killed?); read the log tail"}


def cmd_status(a: argparse.Namespace) -> int:
    s = _state(pathlib.Path(a.dir).resolve(), a.name)
    print(json.dumps(s))
    return {"DONE": 0, "RUNNING": 3}.get(s["state"], 4)


def cmd_wait(a: argparse.Namespace) -> int:
    d = pathlib.Path(a.dir).resolve()
    end = time.monotonic() + a.timeout
    while True:
        s = _state(d, a.name)
        if s["state"] != "RUNNING" or time.monotonic() >= end:
            break
        time.sleep(min(a.poll, max(0.1, end - time.monotonic())))
    print(json.dumps(s))
    return {"DONE": 0, "RUNNING": 3}.get(s["state"], 4)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("start", "_child", "wait", "status"):
        p = sub.add_parser(name)
        p.add_argument("--dir", required=True, help="Folder for the log, PID and DONE files.")
        p.add_argument("--name", required=True, help="Run name; files are <name>.log/.done.json/.pid.json.")
        if name in ("start", "_child"):
            p.add_argument("--before", help="Shell command run first; the command is skipped if it fails.")
            p.add_argument("--after", help="Shell command always run last.")
            p.add_argument("command", nargs=argparse.REMAINDER)
        if name == "wait":
            p.add_argument("--timeout", type=float, default=540.0, help="Seconds to wait (default 540).")
            p.add_argument("--poll", type=float, default=10.0)
    a = ap.parse_args(argv)
    if getattr(a, "command", None) and a.command[0] == "--":
        a.command = a.command[1:]
    return {"start": cmd_start, "_child": cmd_child, "wait": cmd_wait, "status": cmd_status}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
