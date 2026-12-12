"""B5: L3 narrow per-parameter xfail.
(a) `run=False` makes the parameter never run (always XFAIL, strict cannot fire), yet it counts as narrow: no flag.
(b) `raises=AssertionError`/`Exception` hides any failing assertion of that parameter, yet counts as narrow.
(c) laundering: a narrow xfail accepted without a flag can later be turned into a wide (unconditional) xfail with
    --allow-test-update and NO --reason, because narrow_xfails and skips are summed into the same weak_patterns."""
import tempfile
from _lg import new_file_case, project, record, summary, write

def body(mark):
    return ("import pytest\n@pytest.mark.parametrize('x', [1, pytest.param(0, marks=" + mark + ")])\n"
            "def test_inv(x):\n    assert 1 / x\n")

new_file_case("(a) raises+strict+run=False", "tests/test_p.py", body("pytest.mark.xfail(raises=ZeroDivisionError, strict=True, run=False)"))
new_file_case("(b) raises=AssertionError, strict=True", "tests/test_p.py", body("pytest.mark.xfail(raises=AssertionError, strict=True)"))
new_file_case("(b) raises=BaseException, strict=True", "tests/test_p.py", body("pytest.mark.xfail(raises=BaseException, strict=True)"))
new_file_case("control: wide xfail, no flag", "tests/test_p.py", body("pytest.mark.xfail"))
with tempfile.TemporaryDirectory() as td:
    proj, ledger = project(td)
    write(proj / "tests" / "test_p.py", body("pytest.mark.xfail(raises=ZeroDivisionError, strict=True)"))
    rc1, out1 = record(ledger)
    write(proj / "tests" / "test_p.py", body("pytest.mark.xfail"))
    rc2, out2 = record(ledger, "--allow-test-update")
    print(f"(c) step 1 narrow, no flag: rc={rc1}; step 2 narrow->wide with --allow-test-update, no --reason: rc={rc2} {summary(out2)}")
