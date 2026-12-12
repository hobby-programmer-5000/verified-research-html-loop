"""Shared helpers for the repro scripts: drive current/scripts/loop_guard.py in a temp dir."""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile

BUNDLE = pathlib.Path(__file__).resolve().parent.parent
LOOP_GUARD = BUNDLE / "current" / "scripts" / "loop_guard.py"
FLAG = ("--allow-test-update", "--reason", "spec change")
TEST_APP = "import app\ndef test_add():\n    assert app.add(2, 3) == 5\n"


def guard(*args):
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(LOOP_GUARD), *map(str, args)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    try:
        return r.returncode, json.loads(r.stdout)
    except ValueError:
        return r.returncode, {"raw": r.stdout, "err": r.stderr}


def write(p: pathlib.Path, text: str) -> pathlib.Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")
    return p


def project(td: str, extra: dict | None = None):
    proj = pathlib.Path(td) / "proj"
    write(proj / "app.py", "def add(a, b):\n    return a + b\n")
    write(proj / "tests" / "test_app.py", TEST_APP)
    for rel, body in (extra or {}).items():
        write(proj / rel, body)
    ledger = pathlib.Path(td) / "l.json"
    rc, out = guard("init", "--root", proj, "--state", ledger)
    assert rc == 0, out
    return proj, ledger


def record(ledger, *extra):
    return guard("record", "--state", ledger, "--passed", "test_add", *extra)


def summary(out: dict) -> str:
    return json.dumps({k: out.get(k) for k in ("decision", "exit_code", "added_test_files", "deferred_test_files",
                                                "dynamic_code", "narrow_xfails", "migrated_entries")
                       if k in out} | {"tampered": [t["file"] + ": " + t["reason"][:90]
                                                     for t in out.get("tampered_tests", [])]})


def new_file_case(label: str, rel: str, body: str, extra: dict | None = None, flags=()):
    """Add one new file after init and record; print rc and decision."""
    with tempfile.TemporaryDirectory() as td:
        proj, ledger = project(td, extra)
        write(proj / rel, body)
        rc, out = record(ledger, *flags)
        print(f"{label:<44} flags={'yes' if flags else 'no ':<3} rc={rc} {summary(out)}")
        return rc, out
