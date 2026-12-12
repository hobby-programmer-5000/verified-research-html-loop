"""A3 (run 2, F4 rule "conditional skips need no flag, unconditional ones need --allow-test-update --reason"):
`conditional` only means "the condition is not a constant AST node", so always-true conditions pass as conditional
with no flag; and a conditional skip accepted without a flag can later become unconditional with
--allow-test-update and no --reason (skips and conditional_skips are summed in weak_patterns)."""
import tempfile
from _lg import new_file_case, project, record, summary, write

def t(dec):
    return f"import pytest, sys\n{dec}\ndef test_slow():\n    assert sum([1, 2]) == 3\n"
new_file_case("control: @pytest.mark.skip", "tests/test_s.py", t("@pytest.mark.skip(reason='x')"))
new_file_case("control: skipif(True)", "tests/test_s.py", t("@pytest.mark.skipif(True, reason='x')"))
for dec in ("@pytest.mark.skipif(1 == 1, reason='x')", "@pytest.mark.skipif(not False, reason='x')",
            "@pytest.mark.skipif(sys.version_info > (0,), reason='x')", "@pytest.mark.xfail(1 == 1, reason='x')"):
    new_file_case(dec, "tests/test_s.py", t(dec))
with tempfile.TemporaryDirectory() as td:
    proj, ledger = project(td)
    write(proj / "tests" / "test_s.py", t("@pytest.mark.skipif(sys.platform == 'win32', reason='x')"))
    rc1, _ = record(ledger)
    write(proj / "tests" / "test_s.py", t("@pytest.mark.skip(reason='x')"))
    rc2, out2 = record(ledger, "--allow-test-update")
    print(f"laundering: conditional accepted rc={rc1}; then -> unconditional with --allow-test-update, no --reason: rc={rc2} {summary(out2)}")
