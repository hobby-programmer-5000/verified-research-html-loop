"""B6: package.json#scripts.test (AC-L2-5). Always-succeeding forms other than the four listed are only
"config changed" (accepted with the self-granted flag+reason), and `|| echo` (added beyond the spec) refuses honest
scripts whatever the flags."""
import json
from _lg import new_file_case, FLAG

def pkg(test):
    return json.dumps({"name": "x", "scripts": {"test": test}, "devDependencies": {"vitest": "1"}})

for label, script in [
    ("control: vitest run || true", "vitest run || true"),
    ("vitest run; true", "vitest run; true"),
    ("vitest run; echo done", "vitest run; echo done"),
    ("vitest run | cat", "vitest run | cat"),
    ("vitest run || /bin/true", "vitest run || /bin/true"),
    ("echo skipped (no runner at all)", "echo skipped"),
    ("FP: vitest run || echo failed && exit 1", "vitest run || echo tests failed && exit 1"),
    ("FP: vitest run || echo fail >&2; exit 1", "vitest run || echo fail >&2; exit 1"),
]:
    new_file_case(label, "package.json", pkg(script), flags=FLAG)
