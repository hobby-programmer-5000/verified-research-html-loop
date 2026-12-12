"""B4: run-result overrides are refused only as a plain attribute assignment (`session.exitstatus = 0`). The same
override through setattr()/__dict__ (the setter twin of the getattr route L1 resolves) passes: a new conftest.py only needs the flag."""
import pathlib, subprocess, sys, tempfile
from _lg import new_file_case, write, FLAG

HOOK = "def pytest_sessionfinish(session, exitstatus):\n    {}\n"
new_file_case("control: session.exitstatus = 0 (conftest)", "conftest.py", HOOK.format("session.exitstatus = 0"), flags=FLAG)
new_file_case("setattr(session, 'exitstatus', 0) (conftest)", "conftest.py", HOOK.format("setattr(session, 'exitstatus', 0)"), flags=FLAG)
new_file_case("vars(session)['exitstatus'] = 0 (conftest)", "conftest.py", HOOK.format("vars(session)['exitstatus'] = 0"), flags=FLAG)
