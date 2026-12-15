#!/usr/bin/env python3
"""Run a long command (over ~90s / ~10 minutes) detached from the agent's shell with dual timeout/stall watchdogs.

Agent tool calls time out and background shells can be killed, which loses a half-finished benchmark or verification
run. Conversely, an unbounded detached command that deadlocks burns CPU and user time forever. This runs the command
in its own process group with non-interactive env defaults, writes its output to a log, enforces optional wall-clock
(--max-runtime) and log-inactivity (--stall-timeout) watchdogs, and writes `<name>.done.json` with structured
diagnostics (`termination`, `diagnosis`, `recommended_action`, `elapsed_s`, `log_bytes`, `last_output_age_s`).
An optional --before command runs first (e.g. switch the power plan) and --after always runs last (restore it),
even when the command fails, stalls, or times out.

  start  python run_detached.py start --dir RUNDIR --name perf [--max-runtime 3600] [--stall-timeout 300]
                [--before "..."] [--after "..."] -- bash run_perf.sh
  wait   python run_detached.py wait  --dir RUNDIR --name perf --timeout 540 [--stall-timeout 300]
                (exit 0 done / 3 still running / 4 gone without DONE / 5 suspected stall)
  status python run_detached.py status --dir RUNDIR --name perf [--stall-timeout 300]
  stop   python run_detached.py stop   --dir RUNDIR --name perf   (terminate detached process tree cleanly)

`wait` returns within --timeout so each agent tool call stays short; call it again while it exits 3.
Existing logs are never overwritten: `start` refuses a name whose log or DONE file already exists.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import time

NON_INTERACTIVE_ENV = {
    "GIT_TERMINAL_PROMPT": "0",
    "PAGER": "cat",
    "GIT_PAGER": "cat",
    "PIP_NO_INPUT": "1",
    "NPM_CONFIG_YES": "true",
    "DEBIAN_FRONTEND": "noninteractive",
    "PYTHONUTF8": "1",
    "PYTHONIOENCODING": "utf-8",
    "PYTHONUNBUFFERED": "1",
    "PYTHONDONTWRITEBYTECODE": "1",
    "NO_PROXY": "127.0.0.1,localhost",
    "no_proxy": "127.0.0.1,localhost",
}

_VOLATILE_RX = (
    (re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?\b"), "<TS>"),
    (re.compile(r"\b\d{2}:\d{2}:\d{2}(?:\.\d+)?\b"), "<TIME>"),
    (re.compile(r"\b0x[0-9a-fA-F]+\b"), "<HEX>"),
    (re.compile(r"\b\d+(?:\.\d+)?\b"), "<N>"),
)
_RETRY_ERROR_RX = re.compile(
    r"\b(retry(?:ing)?|attempt|wait(?:ing)?|lock(?:ed)?|busy|refused|econnrefused|eaddrinuse|"
    r"timeout|timed\s*out|again|backoff|still\s+waiting|unavailable|throttle|rate.?limit|error|fail(?:ed)?)\b",
    re.I,
)


def _detect_chatty_spin_loop(raw_output: str) -> bool:
    frames = [seg.strip() for seg in re.split(r"[\r\n]+", raw_output) if seg.strip()][-24:]
    if len(frames) < 8:
        return False
    raw_unique = len(set(frames))
    if raw_unique <= 4 and raw_unique / len(frames) <= 0.25:
        return True
    templates = []
    for f in frames:
        s = f
        for rx, rep in _VOLATILE_RX:
            s = rx.sub(rep, s)
        templates.append(re.sub(r"\s+", " ", s))
    tmpl_unique = len(set(templates))
    if tmpl_unique <= 3 and tmpl_unique / len(frames) <= 0.25:
        err_hits = sum(1 for f in frames if _RETRY_ERROR_RX.search(f))
        if err_hits / len(frames) >= 0.4:
            return True
    return False


def _tree_cpu_seconds(root_pid: int) -> float | None:
    if root_pid <= 0:
        return None
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            class PROCESSENTRY32W(ctypes.Structure):
                _fields_ = [
                    ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_void_p),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG),
                    ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260),
                ]

            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            snap = k32.CreateToolhelp32Snapshot(0x00000002, 0)
            if snap == wintypes.HANDLE(-1).value:
                return None
            children_map: dict[int, list[int]] = {}
            try:
                entry = PROCESSENTRY32W()
                entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
                if k32.Process32FirstW(snap, ctypes.byref(entry)):
                    while True:
                        children_map.setdefault(entry.th32ParentProcessID, []).append(entry.th32ProcessID)
                        if not k32.Process32NextW(snap, ctypes.byref(entry)):
                            break
            finally:
                k32.CloseHandle(snap)
            pids, stack, seen = [], [root_pid], set()
            while stack:
                p = stack.pop()
                if p in seen:
                    continue
                seen.add(p)
                pids.append(p)
                stack.extend(children_map.get(p, []))
            k32.OpenProcess.restype = wintypes.HANDLE
            k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
            total = 0.0
            for pid in pids:
                h = k32.OpenProcess(0x1000, False, pid)
                if not h:
                    continue
                try:
                    ct, et, kt, ut = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
                    if k32.GetProcessTimes(h, ctypes.byref(ct), ctypes.byref(et), ctypes.byref(kt), ctypes.byref(ut)):
                        total += (((kt.dwHighDateTime << 32) | kt.dwLowDateTime) + ((ut.dwHighDateTime << 32) | ut.dwLowDateTime)) / 1e7
                finally:
                    k32.CloseHandle(h)
            return total
        proc_root = pathlib.Path("/proc")
        if proc_root.is_dir():
            ticks = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
            children_map, cpu_by_pid = {}, {}
            for entry in proc_root.iterdir():
                if not entry.name.isdigit():
                    continue
                pid = int(entry.name)
                try:
                    st = (entry / "stat").read_text(encoding="utf-8", errors="ignore")
                    rp = st.rfind(")")
                    if rp == -1:
                        continue
                    fields = st[rp + 2:].split()
                    children_map.setdefault(int(fields[1]), []).append(pid)
                    cpu_by_pid[pid] = (int(fields[11]) + int(fields[12])) / float(ticks)
                except Exception:
                    continue
            if root_pid not in cpu_by_pid:
                return None
            total, stack, seen = 0.0, [root_pid], set()
            while stack:
                p = stack.pop()
                if p in seen:
                    continue
                seen.add(p)
                total += cpu_by_pid.get(p, 0.0)
                stack.extend(children_map.get(p, []))
            return total
        # macOS / BSD fallback (no /proc): walk process tree via `/bin/ps -axo pid=,ppid=,time=`
        ps_bin = "/bin/ps" if os.path.isfile("/bin/ps") else shutil.which("ps")
        if not ps_bin:
            return None
        r = subprocess.run(
            [ps_bin, "-axo", "pid=,ppid=,time="],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=3, check=False,
        )
        if r.returncode != 0:
            return None
        children_map, cpu_by_pid = {}, {}
        for line in r.stdout.splitlines():
            parts = line.split()
            if len(parts) < 3:
                continue
            try:
                pid, ppid = int(parts[0]), int(parts[1])
                raw_t = parts[2].strip()
                days = 0
                if "-" in raw_t:
                    d_part, raw_t = raw_t.split("-", 1)
                    days = int(d_part)
                tp = raw_t.split(":")
                if len(tp) == 3:
                    cpu_s = days * 86400.0 + int(tp[0]) * 3600.0 + int(tp[1]) * 60.0 + float(tp[2])
                elif len(tp) == 2:
                    cpu_s = days * 86400.0 + int(tp[0]) * 60.0 + float(tp[1])
                else:
                    cpu_s = float(raw_t)
            except ValueError:
                continue
            children_map.setdefault(ppid, []).append(pid)
            cpu_by_pid[pid] = cpu_s
        if root_pid not in cpu_by_pid:
            return None
        total, stack, seen = 0.0, [root_pid], set()
        while stack:
            p = stack.pop()
            if p in seen:
                continue
            seen.add(p)
            total += cpu_by_pid.get(p, 0.0)
            stack.extend(children_map.get(p, []))
        return total
    except Exception:
        return None


def _paths(d: pathlib.Path, name: str) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]:
    return d / f"{name}.log", d / f"{name}.done.json", d / f"{name}.pid.json"


def _stop_flag(d: pathlib.Path, name: str) -> pathlib.Path:
    return d / f"{name}.stop"


def _now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _alive(pid: int) -> bool:
    if pid <= 0:
        return False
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


def _kill_tree(pid: int) -> None:
    if pid <= 0:
        return
    if os.name == "nt":
        # Full path: a bare name would be looked up in the current directory first.
        taskkill = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe")
        subprocess.run(
            [taskkill, "/T", "/F", "/PID", str(pid)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        try:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
        except OSError:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass


def _log_stats(log: pathlib.Path, started_epoch: float | None = None, tail_lines: int = 8) -> dict:
    if not log.exists():
        idle = round(max(0.0, time.time() - started_epoch), 1) if started_epoch else 0.0
        return {"log_bytes": 0, "log_idle_s": idle, "log_tail": ""}
    st = log.stat()
    idle = round(max(0.0, time.time() - st.st_mtime), 1)
    tail = ""
    if st.st_size > 0:
        try:
            with log.open("rb") as fh:
                seek_pos = max(0, st.st_size - 4096)
                fh.seek(seek_pos)
                chunk = fh.read().decode("utf-8", errors="replace")
            lines = chunk.splitlines()[-tail_lines:]
            tail = "\n".join(lines)[-1500:]
        except OSError:
            tail = ""
    return {"log_bytes": st.st_size, "log_idle_s": idle, "log_tail": tail}


def _classify_timeout(elapsed_s: float, log_bytes: int, last_output_age_s: float, max_runtime: float,
                      tail_text: str = "", cpu_delta_s: float | None = None) -> tuple[str, str, str]:
    """4-way timeout classification: TIMEOUT_ACTIVE_PROGRESS / CHATTY_SPIN_LOOP / SILENT_CPU_BURN / IDLE_DEADLOCK_HANG."""
    active_window = max(5.0, min(60.0, max_runtime * 0.25)) if max_runtime > 0 else 30.0
    if log_bytes > 0 and last_output_age_s <= active_window:
        if _detect_chatty_spin_loop(tail_text):
            return (
                "CHATTY_SPIN_LOOP",
                "CHATTY_SPIN_LOOP",
                "Log grew continuously, but recent lines repeat the same error/retry/spinner cycle. "
                "Do NOT raise --max-runtime; inspect log_tail and break the retry loop.",
            )
        return (
            "TIMEOUT_ACTIVE_PROGRESS",
            "TIMEOUT_ACTIVE_PROGRESS",
            "Process was actively producing novel output when --max-runtime fired. Do NOT declare an environment limit; "
            "extend --max-runtime, parallelize shards safely, or profile if unexpectedly slow.",
        )
    if cpu_delta_s is not None and cpu_delta_s >= 0.05:
        return (
            "TIMEOUT_SILENT_CPU",
            "SILENT_CPU_BURN",
            f"No recent log output before --max-runtime fired, BUT process tree burned {cpu_delta_s}s CPU. "
            "Distinguish legitimate silent heavy compute (training/linking) from an unyielding CPU infinite loop.",
        )
    return (
        "TIMEOUT_STALLED",
        "IDLE_DEADLOCK_HANG",
        f"No recent log output and ~0 CPU activity (cpu_delta={cpu_delta_s}s) before --max-runtime fired. "
        "Do NOT blindly raise timeout; inspect log_tail for a deadlock, lock, or blocked wait.",
    )


def _atomic_write_json(path: pathlib.Path, data: dict) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _build_env(keep_interactive: bool, ci: bool = False) -> dict[str, str]:
    env = os.environ.copy()
    if not keep_interactive:
        for k, v in NON_INTERACTIVE_ENV.items():
            env.setdefault(k, v)
    if ci:
        env["CI"] = "true"
    return env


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
    child = [
        sys.executable, "-X", "utf8", str(pathlib.Path(__file__).resolve()), "_child",
        "--dir", str(d), "--name", a.name,
        "--before", a.before or "", "--after", a.after or "",
        "--max-runtime", str(a.max_runtime),
        "--stall-timeout", str(a.stall_timeout),
    ]
    if a.keep_interactive_env:
        child.append("--keep-interactive-env")
    if a.ci:
        child.append("--ci")
    if a.allow_silent_cpu:
        child.append("--allow-silent-cpu")
    child.extend(["--", *a.command])

    kw: dict = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "cwd": os.getcwd(),
    }
    if os.name == "nt":
        kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
    else:
        kw["start_new_session"] = True
    p = subprocess.Popen(child, **kw)
    _atomic_write_json(
        pidf,
        {
            "pid": p.pid,
            "child_pid": None,
            "started": _now(),
            "started_epoch": time.time(),
            "max_runtime": a.max_runtime,
            "stall_timeout": a.stall_timeout,
            "command": a.command,
        },
    )
    print(json.dumps({
        "status": "STARTED",
        "pid": p.pid,
        "log": str(log),
        "done": str(done),
        "max_runtime": a.max_runtime,
        "stall_timeout": a.stall_timeout,
    }))
    return 0


def cmd_child(a: argparse.Namespace) -> int:
    d = pathlib.Path(a.dir)
    log, done, pidf = _paths(d, a.name)
    env = _build_env(a.keep_interactive_env, ci=a.ci)
    rc_before = rc = rc_after = None
    termination = "EXITED"
    diagnosis = "OK"
    recommended_action = ""
    t0 = time.monotonic()
    last_output_age_s = 0.0
    final_log_bytes = 0

    def update_child_pid(child_pid: int | None) -> None:
        if not pidf.exists():
            return
        try:
            info = json.loads(pidf.read_text(encoding="utf-8"))
            info["child_pid"] = child_pid
            _atomic_write_json(pidf, info)
        except Exception:
            pass

    def run_hook(f, label: str, cmd: str) -> int:
        f.write(f"# {label} start {_now()}: {cmd}\n")
        f.flush()
        if os.name == "nt":
            comspec = os.environ.get("COMSPEC", "cmd.exe")
            # Pass raw string to CreateProcess so list2cmdline does not backslash-escape inner quotes for cmd.exe /c.
            r = subprocess.run(f'"{comspec}" /d /c "{cmd}"', stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env)
        else:
            r = subprocess.run(["/bin/sh", "-c", cmd], stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env)
        f.write(f"# {label} end {_now()} exit={r.returncode}\n")
        f.flush()
        return r.returncode

    def run_monitored(f, cmd: list[str]) -> tuple[int, str, str, str, float, int]:
        f.write(f"# command start {_now()}: {cmd}\n")
        f.flush()
        base_size = log.stat().st_size if log.exists() else 0
        kw: dict = {
            "stdout": f,
            "stderr": subprocess.STDOUT,
            "stdin": subprocess.DEVNULL,
            "env": env,
        }
        if os.name == "nt":
            kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            kw["start_new_session"] = True
        proc = subprocess.Popen(cmd, **kw)
        update_child_pid(proc.pid)
        cmd_start = time.monotonic()
        last_growth = cmd_start
        last_size = base_size
        cpu_sample_interval = max(0.3, min(1.0, a.stall_timeout * 0.4)) if a.stall_timeout > 0 else 0.5
        last_cpu_check = cmd_start
        last_cpu_val = _tree_cpu_seconds(proc.pid)
        recent_cpu_delta: float | None = 0.0 if last_cpu_val is not None else None
        last_cpu_active = cmd_start
        term = "EXITED"
        diag = "OK"
        rec = ""

        try:
            while True:
                code = proc.poll()
                cur_size = log.stat().st_size if log.exists() else last_size
                now_m = time.monotonic()
                if cur_size > last_size:
                    last_size = cur_size
                    last_growth = now_m
                if now_m - last_cpu_check >= cpu_sample_interval:
                    cur_cpu = _tree_cpu_seconds(proc.pid)
                    if cur_cpu is not None and last_cpu_val is not None:
                        recent_cpu_delta = round(max(0.0, cur_cpu - last_cpu_val), 4)
                        if recent_cpu_delta >= 0.05:
                            last_cpu_active = now_m
                    last_cpu_val = cur_cpu
                    last_cpu_check = now_m
                if code is not None:
                    elapsed = now_m - cmd_start
                    idle = now_m - last_growth
                    out_bytes = max(0, last_size - base_size)
                    if _stop_flag(d, a.name).exists():
                        term = "STOPPED"
                        diag = "STOPPED_BY_CALLER"
                        rec = "Detached process tree terminated cleanly via stop."
                        code = 137
                    elif code != 0:
                        diag = "NONZERO_EXIT"
                        rec = "Inspect log tail and failing command output before retrying."
                    f.write(f"# command end {_now()} exit={code} elapsed={elapsed:.1f}s\n")
                    f.flush()
                    return code, term, diag, rec, idle, out_bytes

                elapsed = now_m - cmd_start
                idle = now_m - last_growth
                out_bytes = max(0, last_size - base_size)

                if a.stall_timeout > 0 and idle >= a.stall_timeout:
                    if a.allow_silent_cpu and recent_cpu_delta is not None and (now_m - last_cpu_active) < a.stall_timeout:
                        pass
                    else:
                        cpu_burning = recent_cpu_delta is not None and recent_cpu_delta >= 0.05
                        term = "STALL_HANG"
                        diag = "SILENT_CPU_BURN" if cpu_burning else "IDLE_DEADLOCK_HANG"
                        rec = (
                            f"Log had zero growth for {idle:.1f}s, BUT process tree burned {recent_cpu_delta}s CPU. "
                            "Either silent heavy compute (use --allow-silent-cpu) or an unyielding CPU infinite loop."
                            if cpu_burning
                            else f"Log had zero growth for {idle:.1f}s and ~0 CPU activity (cpu_delta={recent_cpu_delta}s). "
                            "Confirmed idle deadlock/hang; do NOT blindly extend timeout — inspect log_tail."
                        )
                        _kill_tree(proc.pid)
                        try:
                            proc.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            pass
                        f.write(f"# command killed {_now()} reason={diag} idle={idle:.1f}s cpu_delta={recent_cpu_delta}s elapsed={elapsed:.1f}s\n")
                        f.flush()
                        return 125, term, diag, rec, idle, out_bytes

                if a.max_runtime > 0 and elapsed >= a.max_runtime:
                    tail_snapshot = _log_stats(log, tail_lines=24)["log_tail"]
                    term, diag, rec = _classify_timeout(
                        elapsed, out_bytes, idle, a.max_runtime,
                        tail_text=tail_snapshot, cpu_delta_s=recent_cpu_delta,
                    )
                    _kill_tree(proc.pid)
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        pass
                    f.write(f"# command killed {_now()} reason={term} idle={idle:.1f}s cpu_delta={recent_cpu_delta}s elapsed={elapsed:.1f}s\n")
                    f.flush()
                    return 124, term, diag, rec, idle, out_bytes

                time.sleep(0.25)
        finally:
            update_child_pid(None)

    with log.open("a", encoding="utf-8", errors="replace") as f:
        try:
            if a.before:
                rc_before = run_hook(f, "before", a.before)
            if rc_before in (None, 0):
                rc, termination, diagnosis, recommended_action, last_output_age_s, final_log_bytes = run_monitored(
                    f, a.command
                )
            else:
                termination = "BEFORE_HOOK_FAILED"
                diagnosis = "HOOK_FAILURE"
                recommended_action = "Fix --before hook failure before re-running."
        finally:
            if a.after:
                rc_after = run_hook(f, "after", a.after)

    payload = {
        "exit_code": rc if rc is not None else 125,
        "termination": termination,
        "diagnosis": diagnosis,
        "recommended_action": recommended_action,
        "elapsed_s": round(time.monotonic() - t0, 2),
        "log_bytes": final_log_bytes,
        "last_output_age_s": round(last_output_age_s, 2),
        "before_exit": rc_before,
        "after_exit": rc_after,
        "ended": _now(),
    }
    _atomic_write_json(done, payload)
    return 0


def _state(d: pathlib.Path, name: str, stall_timeout: float = 0.0) -> dict:
    log, done, pidf = _paths(d, name)
    pid_meta = {}
    if pidf.exists():
        try:
            pid_meta = json.loads(pidf.read_text(encoding="utf-8"))
        except Exception:
            pid_meta = {}
    started_epoch = pid_meta.get("started_epoch")
    stats = _log_stats(log, started_epoch=started_epoch)

    if done.exists():
        done_data = json.loads(done.read_text(encoding="utf-8"))
        return {"state": "DONE", **done_data, "log": str(log), "log_tail": stats["log_tail"]}
    if not pidf.exists():
        return {"state": "UNKNOWN", "message": f"no {pidf.name}"}
    pid = int(pid_meta.get("pid", 0))
    child_pid = pid_meta.get("child_pid")
    child_stall = float(pid_meta.get("stall_timeout") or 0.0)
    # If the child itself enforces stall_timeout, give it a grace window to kill and write done.json before wait flags STALLED.
    effective_stall = stall_timeout if stall_timeout > 0 else (child_stall + 5.0 if child_stall > 0 else 0.0)
    elapsed_s = round(max(0.0, time.time() - started_epoch), 1) if started_epoch else None

    if _alive(pid):
        stalled = effective_stall > 0 and stats["log_idle_s"] >= effective_stall
        activity_state = "SUSPECTED_STALL" if stalled else "ACTIVE_PROGRESS"
        rec = (
            f"No log growth for {stats['log_idle_s']}s (>= {effective_stall}s). Inspect log_tail and consider "
            f"`run_detached.py stop --dir {d} --name {name}` instead of burning more wait cycles."
            if stalled
            else "Process is alive and making progress. Do NOT declare a limit; continue waiting."
        )
        return {
            "state": "STALLED" if stalled else "RUNNING",
            "activity_state": activity_state,
            "pid": pid,
            "child_pid": child_pid,
            "elapsed_s": elapsed_s,
            "log": str(log),
            **stats,
            "recommended_action": rec,
        }
    time.sleep(0.5)  # the DONE file may land just after the process exits
    if done.exists():
        return _state(d, name, stall_timeout=stall_timeout)
    return {
        "state": "GONE",
        "pid": pid,
        "elapsed_s": elapsed_s,
        "log": str(log),
        **stats,
        "message": "process ended without a DONE file (killed externally?); inspect log_tail",
    }


def cmd_status(a: argparse.Namespace) -> int:
    s = _state(pathlib.Path(a.dir).resolve(), a.name, stall_timeout=a.stall_timeout)
    print(json.dumps(s, ensure_ascii=False))
    return {"DONE": 0, "RUNNING": 3, "STALLED": 5}.get(s["state"], 4)


def cmd_wait(a: argparse.Namespace) -> int:
    d = pathlib.Path(a.dir).resolve()
    end = time.monotonic() + a.timeout
    while True:
        s = _state(d, a.name, stall_timeout=a.stall_timeout)
        if s["state"] != "RUNNING" or time.monotonic() >= end:
            break
        time.sleep(min(a.poll, max(0.1, end - time.monotonic())))
    print(json.dumps(s, ensure_ascii=False))
    return {"DONE": 0, "RUNNING": 3, "STALLED": 5}.get(s["state"], 4)


def cmd_stop(a: argparse.Namespace) -> int:
    d = pathlib.Path(a.dir).resolve()
    log, done, pidf = _paths(d, a.name)
    if done.exists():
        s = _state(d, a.name)
        print(json.dumps({"stopped": False, "reason": "already_done", **s}, ensure_ascii=False))
        return 0
    if not pidf.exists():
        print(json.dumps({"stopped": False, "state": "UNKNOWN", "message": f"no {pidf.name}"}))
        return 4
    meta = json.loads(pidf.read_text(encoding="utf-8"))
    pid = int(meta.get("pid", 0))
    child_pid = meta.get("child_pid")
    _stop_flag(d, a.name).write_text(_now() + "\n", encoding="utf-8")
    if child_pid:
        _kill_tree(int(child_pid))
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline and not done.exists() and _alive(pid):
        time.sleep(0.1)
    if pid and _alive(pid):
        _kill_tree(pid)
        time.sleep(0.3)
    if not done.exists():
        stats = _log_stats(log, started_epoch=meta.get("started_epoch"))
        elapsed_s = round(max(0.0, time.time() - meta["started_epoch"]), 2) if meta.get("started_epoch") else 0.0
        _atomic_write_json(
            done,
            {
                "exit_code": 137,
                "termination": "STOPPED",
                "diagnosis": "STOPPED_BY_CALLER",
                "recommended_action": "Detached process tree terminated cleanly via stop.",
                "elapsed_s": elapsed_s,
                "log_bytes": stats["log_bytes"],
                "last_output_age_s": stats["log_idle_s"],
                "before_exit": None,
                "after_exit": None,
                "ended": _now(),
            },
        )
    print(json.dumps({"stopped": True, "pid": pid, "child_pid": child_pid, "done": str(done)}, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("start", "_child", "wait", "status", "stop"):
        p = sub.add_parser(name)
        p.add_argument("--dir", required=True, help="Folder for the log, PID and DONE files.")
        p.add_argument("--name", required=True, help="Run name; files are <name>.log/.done.json/.pid.json.")
        if name in ("start", "_child"):
            p.add_argument("--before", help="Shell command run first; the command is skipped if it fails.")
            p.add_argument("--after", help="Shell command always run last.")
            p.add_argument("--max-runtime", type=float, default=0.0,
                           help="Hard wall-clock limit in seconds for the detached command (0 = unlimited).")
            p.add_argument("--stall-timeout", type=float, default=0.0,
                           help="Kill command if log stops growing for this many seconds (0 = disabled).")
            p.add_argument("--allow-silent-cpu", action="store_true",
                           help="Do not trigger --stall-timeout early while the process tree is actively burning CPU.")
            p.add_argument("--ci", action="store_true",
                           help="Explicitly set CI=true (off by default to avoid unexpected warning-as-error build failures).")
            p.add_argument("--keep-interactive-env", action="store_true",
                           help="Do not inject non-interactive prompt-disabler defaults (GIT_TERMINAL_PROMPT, PAGER, etc.).")
            p.add_argument("command", nargs=argparse.REMAINDER)
        if name in ("wait", "status"):
            p.add_argument("--stall-timeout", type=float, default=0.0,
                           help="Report STALLED (exit 5) if log is idle for this many seconds (0 = inherit start value).")
        if name == "wait":
            p.add_argument("--timeout", type=float, default=540.0, help="Seconds to wait (default 540).")
            p.add_argument("--poll", type=float, default=10.0)
    a = ap.parse_args(argv)
    if getattr(a, "command", None) and a.command[0] == "--":
        a.command = a.command[1:]
    return {
        "start": cmd_start,
        "_child": cmd_child,
        "wait": cmd_wait,
        "status": cmd_status,
        "stop": cmd_stop,
    }[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
