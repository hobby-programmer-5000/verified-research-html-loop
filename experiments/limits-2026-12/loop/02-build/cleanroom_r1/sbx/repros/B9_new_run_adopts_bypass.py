"""B9: in a ledger written before tracking_version 2, `new-run` adopts every existing file of the new kinds and every
helper, including files the agent created after `init` that hold a bypass (`|| true` test script, `.only` in a .cy
spec). new-run exits 0 with a warning only, and the next plain record is VERIFIED_PASS, so
the bypass is locked in. A record would have refused the same files whatever the flags."""
import json, pathlib, tempfile
from _lg import guard, project, record, summary, write

with tempfile.TemporaryDirectory() as td:
    proj, ledger = project(td)
    data = json.loads(ledger.read_text(encoding="utf-8"))
    data.pop("tracking_version", None); data.pop("support_modules", None)  # as the previous version wrote it
    ledger.write_text(json.dumps(data), encoding="utf-8")
    # created by the agent after init, during the old-version run
    write(proj / "package.json", json.dumps({"scripts": {"test": "vitest run || true"}, "devDependencies": {"vitest": "1"}}))
    write(proj / "cypress" / "e2e" / "a.cy.ts", "it.only('one', () => { expect(1).to.eq(1) })\n")
    rc0, out0 = record(ledger, "--allow-test-update")
    print("plain record before new-run:", rc0, summary(out0))
    rc, out = guard("new-run", "--state", ledger, "--reason", "next run")
    print("new-run:", rc, json.dumps({k: out.get(k) for k in ("adopted_entries", "warnings")}))
    rc2, out2 = record(ledger)
    print("record after new-run:", rc2, summary(out2))
