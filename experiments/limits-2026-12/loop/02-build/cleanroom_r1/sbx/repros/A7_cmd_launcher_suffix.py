"""A7 (run 2, F11 BatBadBut guard): the metacharacter refusal runs only when the launcher path ends in `.cmd`/`.bat`.
Windows also runs `tool.cmd ` (trailing space) through cmd.exe, so `sandbox_harness_probe.py run` executes an
injected command (`"&echo INJECTED`). mutant_smoke._resolve_program has the same endswith() test.
Windows only; the launcher is a temp file, the injected command is a harmless echo."""
import os, pathlib, subprocess, sys, tempfile
if os.name != "nt":
    print("SKIP: Windows only"); sys.exit(0)
PROBE = pathlib.Path(__file__).resolve().parent.parent / "current" / "scripts" / "sandbox_harness_probe.py"
with tempfile.TemporaryDirectory() as td:
    launcher = pathlib.Path(td) / "tool.cmd"
    launcher.write_text("@echo arg=%1\r\n", encoding="ascii")
    for path in (str(launcher), str(launcher) + " "):
        r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(PROBE), "run", "--", path, '"&echo INJECTED'],
                           capture_output=True, text=True, timeout=60)
        out = (r.stdout + r.stderr).strip().replace("\n", " | ")[:140]
        print(f"launcher {pathlib.Path(path).name!r:<12} exit={r.returncode} :: {out}")
