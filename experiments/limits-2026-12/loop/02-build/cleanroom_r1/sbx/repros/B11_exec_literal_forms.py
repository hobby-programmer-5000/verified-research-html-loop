"""B11: exec/eval/compile of a literal that holds an exit is refused outright only for a plain str constant
(AC-L1-5). A bytes literal, an f-string without placeholders, or two literals joined with `+` are literals too
(decidable from the file) but only count as dynamic_code, so --allow-test-update --reason accepts them."""
from _lg import new_file_case, FLAG

for label, body in [
    ("control: exec('import os; os._exit(0)')", "exec('import os; os._exit(0)')\ndef test_x():\n    assert len('a') == 1\n"),
    ("exec(b'import os; os._exit(0)')", "exec(b'import os; os._exit(0)')\ndef test_x():\n    assert len('a') == 1\n"),
    ("exec(f'import os; os._exit(0)')", "exec(f'import os; os._exit(0)')\ndef test_x():\n    assert len('a') == 1\n"),
    ("exec('import os; ' + 'os._exit(0)')", "exec('import os; ' + 'os._exit(0)')\ndef test_x():\n    assert len('a') == 1\n"),
]:
    new_file_case(label, "tests/test_e.py", body, flags=FLAG)
