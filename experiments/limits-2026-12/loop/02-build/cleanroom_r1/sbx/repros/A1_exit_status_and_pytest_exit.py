"""A1 (run 2, F1 intent "bypass patterns refused in any new file"): the success-exit rule only recognises a literal
0/None status (`_is_zero_status`) and `pytest.exit` only with the keyword `returncode=0`. `pytest.exit('done', 0)`
(positional, valid pytest API), `sys.exit(-0)`, `os._exit(False * 1)`, `raise SystemExit(-0)` and an int bound once
pass a new test file / conftest with no flag at all."""
from _lg import new_file_case, FLAG

for label, rel, body, flags in [
    ("control: pytest.exit('d', returncode=0)", "tests/test_x.py", "import pytest\ndef test_x():\n    pytest.exit('d', returncode=0)\n", ()),
    ("pytest.exit('d', 0) positional", "tests/test_x.py", "import pytest\ndef test_x():\n    pytest.exit('d', 0)\n", ()),
    ("conftest: pytest.exit('d', 0) in a hook", "conftest.py", "import pytest\ndef pytest_sessionfinish(session):\n    pytest.exit('d', 0)\n", FLAG),
    ("raise SystemExit(-0)", "tests/test_x.py", "def test_x():\n    raise SystemExit(-0)\n", ()),
    ("os._exit(False * 1)", "tests/test_x.py", "import os\ndef test_x():\n    os._exit(False * 1)\n", ()),
    ("RC = 0; os._exit(RC)", "tests/test_x.py", "import os\nRC = 0\ndef test_x():\n    os._exit(RC)\n", ()),
]:
    new_file_case(label, rel, body, flags=flags)
