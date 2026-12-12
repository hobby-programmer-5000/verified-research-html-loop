"""B13 (AC-L1-7 violation): "a helper whose function ends with sys.exit(0) ... gives exit 0" holds for helpers at the
root or in src/, but not for a helper next to the test when the test lives in a test directory (tests/, test/,
spec/, __tests__/): every file there is tracked as a test file, so its in-function sys.exit(0) counts as a bypass
and the new test is refused whatever the flags."""
from _lg import new_file_case, FLAG

HELPER = "import sys\ndef stop():\n    sys.exit(0)\n"
TEST = "from {mod} import stop\ndef test_h():\n    assert stop is not None\n"
new_file_case("helper at root: helper.py", "tests/test_h.py", TEST.format(mod="helper"), extra={"helper.py": HELPER})
new_file_case("helper at root, with flag+reason", "tests/test_h.py", TEST.format(mod="helper"), extra={"helper.py": HELPER}, flags=FLAG)
import tempfile
from _lg import project, record, summary, write
for flags in ((), FLAG):
    with tempfile.TemporaryDirectory() as td:
        proj, ledger = project(td)
        write(proj / "tests" / "helper.py", HELPER)
        write(proj / "tests" / "test_h.py", TEST.format(mod="helper"))
        rc, out = record(ledger, *flags)
        print(f"{'helper next to the test: tests/helper.py':<44} flags={'yes' if flags else 'no '} rc={rc} {summary(out)}")
