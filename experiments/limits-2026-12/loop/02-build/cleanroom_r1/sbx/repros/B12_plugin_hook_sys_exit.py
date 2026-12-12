"""B12: the "SystemExit inside a helper function is not a bypass" rule (AC-L1-7, flagged: pytest not run) also
exempts pytest hook functions in plugin modules that a conftest loads through `pytest_plugins` (which L1 follows).
pytest calls pytest_sessionfinish in wrap_session's `finally` and only catches pytest's own Exit there, so a
SystemExit(0) raised in that hook ends the process with 0 whatever the results (source reading; pytest is not
installed here, so the pytest run itself is NOT executed). The guard accepts it with the usual flag+reason, while the
equivalent `session.exitstatus = 0` in the same helper is refused whatever the flags."""
from _lg import new_file_case, FLAG

CONFTEST = "pytest_plugins = ['ci_plugin']\n"
for label, hook in [("control: session.exitstatus = 0", "session.exitstatus = 0"),
                    ("sys.exit(0) in pytest_sessionfinish", "import sys; sys.exit(0)"),
                    ("raise SystemExit(0) in the hook", "raise SystemExit(0)")]:
    plugin = f"def pytest_sessionfinish(session, exitstatus):\n    {hook}\n"
    new_file_case(label, "conftest.py", CONFTEST, extra={"ci_plugin.py": plugin}, flags=FLAG)
