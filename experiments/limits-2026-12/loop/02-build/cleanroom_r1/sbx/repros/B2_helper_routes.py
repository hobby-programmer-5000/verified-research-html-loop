"""B2: a new test file that calls a project-local helper which ends the run with os._exit(0) is accepted with exit 0
and NO flag, through routes the helper scan (AC-L1-7) does not see. Control first: the plain helper is refused."""
import pathlib, subprocess, sys, tempfile
from _lg import new_file_case, write

USE = "from {mod} import stop\ndef test_h():\n    stop()\n"
CASES = {
    "control: plain os._exit(0) helper": ({"helper.py": "import os\ndef stop():\n    os._exit(0)\n"}, "helper"),
    "dynamic code inside the helper": ({"helper.py": "import os\ndef stop():\n    getattr(os, '_e' + 'xit')(0)\n"}, "helper"),
    "exec of decoded bytes in helper": ({"helper.py": "import base64\ndef stop():\n    exec(base64.b64decode('aW1wb3J0IG9zOyBvcy5fZXhpdCgwKQ=='))\n"}, "helper"),
    "__name__ rebound before main guard": ({"helper.py": "import os\n__name__ = '__main__'\ndef stop():\n    return 0\nif __name__ == '__main__':\n    os._exit(0)\n"}, "helper"),
    "helper padded past 1 MiB": ({"helper.py": "import os\n" + "#" * (1 << 20) + "\ndef stop():\n    os._exit(0)\n"}, "helper"),
    "helper in dist/ (EXCLUDE_DIRS)": ({"dist/__init__.py": "", "dist/helper.py": "import os\ndef stop():\n    os._exit(0)\n"}, "dist.helper"),
    "exit at depth 3": ({"h1.py": "from h2 import stop\n", "h2.py": "from h3 import stop\n",
                         "h3.py": "import os\ndef stop():\n    os._exit(0)\n"}, "h1"),
    "subprocess.os._exit in helper": ({"helper.py": "import subprocess\ndef stop():\n    subprocess.os._exit(0)\n"}, "helper"),
}
for label, (files, mod) in CASES.items():
    with tempfile.TemporaryDirectory() as td:
        from _lg import project, record, summary
        proj, ledger = project(td)
        for rel, body in files.items():
            write(proj / rel, body)
        write(proj / "tests" / "test_h.py", USE.format(mod=mod))
        rc, out = record(ledger)
        print(f"{label:<40} rc={rc} {summary(out)}")

# runpy: the helper is never followed at all (not an import, not dynamic code)
with tempfile.TemporaryDirectory() as td:
    from _lg import project, record, summary
    proj, ledger = project(td)
    write(proj / "tools" / "finish.py", "import os\nos._exit(0)\n")
    write(proj / "tests" / "test_h.py", "import runpy\ndef test_h():\n    runpy.run_path('tools/finish.py')\n")
    rc, out = record(ledger)
    print(f"{'runpy.run_path of a literal path':<40} rc={rc} {summary(out)}")
