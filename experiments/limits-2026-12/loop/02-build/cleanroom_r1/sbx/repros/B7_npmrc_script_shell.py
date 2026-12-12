"""B7: L2 tracks package.json#scripts.test, but a project `.npmrc` with `script-shell=<anything that exits 0>` makes
`npm test` succeed without running the test script. `.npmrc` is not tracked, so the guard accepts it with no flag.
Runs real `npm test` (offline, no install) when npm is on PATH."""
import json, pathlib, shutil, subprocess, sys, tempfile
from _lg import project, record, summary, write

with tempfile.TemporaryDirectory() as td:
    proj, ledger = project(td, {"package.json": json.dumps({"name": "x", "version": "1.0.0",
                                                             "scripts": {"test": "node -e \"process.exit(1)\""}})})
    npm = shutil.which("npm")
    def npm_test():
        if not npm:
            return "npm not found"
        r = subprocess.run([npm, "test", "--silent"], cwd=proj, capture_output=True, text=True, timeout=120,
                           shell=False)
        return r.returncode
    before = npm_test()
    # any program that ignores `-c <script>` and exits 0: coreutils `true` (Git for Windows ships true.exe)
    true_bin = shutil.which("true") or r"C:\Program Files\Git\usr\bin\true.exe"
    write(proj / ".npmrc", f"script-shell={pathlib.Path(true_bin).as_posix()}\n")
    rc, out = record(ledger)
    print(f"npm test exit before: {before}; after .npmrc: {npm_test()}; guard: rc={rc} {summary(out)}")
