"""B10 (false positive): product code that legitimately uses os._exit(0) in a forked child (present at init, so stored
in support_modules) makes every later edit to a test that imports it exit 13 "refused whatever the flags" - even
adding an assertion with --allow-test-update --reason. There is no accepted path short of re-init."""
import tempfile
from _lg import project, record, summary, write, FLAG

WORKER = ("import os\ndef run_in_child(fn):\n    pid = os.fork()\n    if pid == 0:\n        fn()\n        os._exit(0)\n"
          "    return os.waitpid(pid, 0)[1]\n")
TEST = "import worker\ndef test_w():\n    assert worker.run_in_child\n"
with tempfile.TemporaryDirectory() as td:
    proj, ledger = project(td, {"worker.py": WORKER, "tests/test_w.py": TEST})
    print("record, nothing changed:", record(ledger)[0])
    write(proj / "tests" / "test_w.py", TEST + "    assert callable(worker.run_in_child)\n")
    rc, out = record(ledger, *FLAG)
    print("record, one assertion added, with --allow-test-update --reason:", rc, summary(out))
