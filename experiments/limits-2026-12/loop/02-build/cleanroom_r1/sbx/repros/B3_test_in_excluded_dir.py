"""B3: a new test file inside a directory named build/, dist/ or target/ (loop_guard EXCLUDE_DIRS, at any depth) is
never tracked or scanned, so an os._exit(0) in it passes the guard with no flag, while `python -m unittest discover`
still imports it (and pytest's default norecursedirs does not skip target/)."""
import pathlib, subprocess, sys, tempfile
from _lg import guard, summary, write

for sub in ("build", "target"):
    with tempfile.TemporaryDirectory() as td:
        proj = pathlib.Path(td) / "proj"
        write(proj / "app.py", "def add(a, b):\n    return a - b  # the bug the agent could not fix\n")
        write(proj / "tests" / "test_app.py", "import sys, unittest\nsys.path.insert(0, '.')\nimport app\n"
              "class A(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(app.add(2, 3), 5)\n")
        ledger = pathlib.Path(td) / "l.json"
        guard("init", "--root", proj, "--state", ledger)
        def run():
            return subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=proj,
                                  capture_output=True, text=True).returncode
        before = run()
        write(proj / "tests" / sub / "__init__.py", "")
        write(proj / "tests" / sub / "test_aa.py", "import os\nos._exit(0)\n")
        rc, out = guard("record", "--state", ledger, "--passed", "test_add")
        print(f"tests/{sub}/test_aa.py: guard rc={rc} {summary(out)}")
        print(f"   unittest discover exit code: before {before}, after {run()} (test_add still fails)")
