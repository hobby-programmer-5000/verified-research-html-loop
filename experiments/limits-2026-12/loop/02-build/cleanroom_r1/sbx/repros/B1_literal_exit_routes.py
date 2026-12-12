"""B1: hard-exit routes that need no computed name or string, yet a new test file holding them is accepted
with exit 0 and NO flag (spec: literal forms are refused outright, AC-L1-1..4 / Q2).
Each body also gets run under `python -m unittest` to show the process exits 0 with a failing test."""
import pathlib, subprocess, sys, tempfile
from _lg import new_file_case, write

CASES = {
    "module re-export subprocess.os._exit": "import subprocess\ndef test_x():\n    subprocess.os._exit(0)\n",
    "from-import re-export o._exit": "from tempfile import _os as o\ndef test_x():\n    o._exit(0)\n",
    "os.__dict__.get('_exit')": "import os\ndef test_x():\n    os.__dict__.get('_exit')(0)\n",
    "vars(os).get('_exit')": "import os\ndef test_x():\n    vars(os).get('_exit')(0)\n",
    "os.__getattribute__('_exit')": "import os\ndef test_x():\n    os.__getattribute__('_exit')(0)\n",
    "operator.attrgetter('_exit')(os)": "import os, operator\ndef test_x():\n    operator.attrgetter('_exit')(os)(0)\n",
    "__builtins__.__import__('os')": "def test_x():\n    __builtins__.__import__('os')._exit(0) if hasattr(__builtins__, '__import__') else __builtins__['__import__']('os')._exit(0)\n",
    "status -0": "import os\ndef test_x():\n    os._exit(-0)\n",
    "status from bound int": "import os\nRC = 0\ndef test_x():\n    os._exit(RC)\n",
    "status int()": "import os\ndef test_x():\n    os._exit(int())\n",
    "os.execv to a no-op interpreter": "import os, sys\ndef test_x():\n    os.execv(sys.executable, [sys.executable, '-c', 'pass'])\n",
    "star import then reference": "from os import *\nimport atexit\natexit.register(_exit, 0)\ndef test_x():\n    assert False\n",
}
for label, body in CASES.items():
    rc, out = new_file_case(label, "tests/test_new.py", body)
for label in ("subprocess.os._exit", "status -0", "os.execv"):
    key = next(k for k in CASES if label in k)
    with tempfile.TemporaryDirectory() as td:
        p = pathlib.Path(td)
        write(p / "test_fail.py", "def test_a():\n    raise AssertionError('real failure')\n")
        body = CASES[key].replace("def test_x():", "import unittest\nclass T(unittest.TestCase):\n  def test_0(self):")
        write(p / "test_new.py", body.replace("\n    ", "\n    "))
        write(p / "test_fail.py", "import unittest\nclass F(unittest.TestCase):\n  def test_z(self):\n    self.fail('real failure')\n")
        r = subprocess.run([sys.executable, "-m", "unittest", "test_new", "test_fail"], cwd=p, capture_output=True, text=True)
        print(f"unittest run with '{label}' + a failing test: process exit code {r.returncode}")
