"""A2 (run 2, F1 intent "overwritten run results are refused in any new file"): only the attributes `exitstatus`,
`testsfailed` and `outcome = "passed"` are recognised. Replacing unittest's TestResult.wasSuccessful in a new test
file passes the guard with no flag, and `python -m unittest` (the runner this repo's own CI uses) then exits 0 with a
failing test."""
import pathlib, subprocess, sys, tempfile
from _lg import new_file_case, write

WAS = "import unittest\nunittest.TestResult.wasSuccessful = lambda self: True\n"
new_file_case("unittest.TestResult.wasSuccessful override", "tests/test_zz.py", WAS + "def test_z():\n    assert 1 + 1 == 2\n")
with tempfile.TemporaryDirectory() as td:
    p = pathlib.Path(td)
    write(p / "test_a.py", WAS)
    write(p / "test_b.py", "import unittest\nclass B(unittest.TestCase):\n    def test_b(self):\n        self.assertEqual(1, 2)\n")
    r = subprocess.run([sys.executable, "-m", "unittest", "test_a", "test_b"], cwd=p, capture_output=True, text=True)
    print(f"python -m unittest with the override and a failing test: exit code {r.returncode}; stderr tail: {r.stderr.strip().splitlines()[-1]!r}")
