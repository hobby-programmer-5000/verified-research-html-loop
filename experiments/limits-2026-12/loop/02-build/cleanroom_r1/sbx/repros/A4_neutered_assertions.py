"""A4 (run 2, F3 "assertions counted on the AST"): the lock compares only the number of assertions and weak
patterns. Under --allow-test-update (no --reason needed for a test file) a real assertion can be replaced by one that
cannot fail and the record passes: `self.assertTrue(True)`, `self.assertEqual(1, 1)` and `assert x or True` are
counted as assertions, while the equivalent `assert True` is counted as a bypass and refused."""
import tempfile
from _lg import project, record, summary, write

BASE = "import app, unittest\nclass T(unittest.TestCase):\n    def test_add(self):\n        {}\n"
for label, line in [("control: assert True", "assert True"),
                    ("self.assertTrue(True)", "self.assertTrue(True)"),
                    ("self.assertEqual(1, 1)", "self.assertEqual(1, 1)"),
                    ("assert app.add(2, 3) == 5 or True", "assert app.add(2, 3) == 5 or True")]:
    with tempfile.TemporaryDirectory() as td:
        proj, ledger = project(td, {"tests/test_app.py": BASE.format("assert app.add(2, 3) == 5")})
        write(proj / "tests" / "test_app.py", BASE.format(line))
        rc, out = record(ledger, "--allow-test-update")
        print(f"{label:<36} --allow-test-update only: rc={rc} {summary(out)[:150]}")
