"""A5 (run 2, F10 "build/ excluded at any depth"): the fix rescues only Python packages (a build/ with __init__.py).
A source folder named build/ or out/ below the root that holds JS/TS, Go, shell or YAML (tools/build/, src/out/)
is still skipped, so a syntax error or a secret in it passes; a src/target/ folder of a Rust workspace member too."""
import json, pathlib, subprocess, sys, tempfile
GATES = pathlib.Path(__file__).resolve().parent.parent / "current" / "scripts" / "run_static_gates.py"

for sub in ("tools/build/bundle.js", "src/out/emit.ts", "pkg/build/__init__.py"):
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td) / "proj"
        (root / "src").mkdir(parents=True)
        (root / "src" / "ok.py").write_text("x = 1\n", encoding="utf-8")
        f = root / sub
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("function f( {\n  return 1\n" if not sub.endswith(".py") else "def f(:\n", encoding="utf-8")
        r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(GATES), "--json", str(root)], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=300)
        try:
            out = json.loads(r.stdout)
        except ValueError:
            out = {"raw": r.stdout[-300:]}
        print(f"{sub:<24} exit={r.returncode} status={out.get('status')} errors={len(out.get('errors', []))} "
              f"excluded={[pathlib.Path(e).name for e in out.get('excluded_dirs', [])]}")
