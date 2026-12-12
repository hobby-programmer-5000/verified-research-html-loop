"""A4 (low): the run-2 F3 fix counts fetchone/fetchmany/fetchall as a query only when the first argument is SQL text
written in the call. A wrapper call that passes a named SQL constant (`db.fetchone(SQL, (i,))`) inside a loop is the
same N+1 pattern but is no longer reported (run 1 reported it); the literal form still is.

Run: python -X utf8 -B a4_fetch_wrapper_with_sql_constant_missed.py   (temp dir only)
"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

CUR = Path(os.environ.get("PERF_CURRENT", Path(__file__).resolve().parent.parent / "current"))
SCAN = CUR / "skills/perf-debug-engineering/scripts/leak_pattern_scan.py"
LIT = "def load(db, ids):\n    return [db.fetchone('SELECT * FROM t WHERE id=?', (i,)) for i in ids]\n"
CONST = ("SQL = 'SELECT * FROM t WHERE id=?'\n\n"
         "def load(db, ids):\n    return [db.fetchone(SQL, (i,)) for i in ids]\n")


def rules(src):
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "repo.py"
        p.write_text(src, encoding="utf-8")
        out = subprocess.run([sys.executable, "-B", str(SCAN), str(p), "--json"], capture_output=True, text=True)
        return sorted(f["rule"] for f in json.loads(out.stdout)["findings"])


a, b = rules(LIT), rules(CONST)
print("literal SQL in fetchone :", a)
print("SQL constant in fetchone:", b)
print("REPRODUCED" if "SQL-NPLUS1-01" in a and "SQL-NPLUS1-01" not in b else "NOT_REPRODUCED")
