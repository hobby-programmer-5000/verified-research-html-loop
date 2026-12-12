"""A5 (run-2 test change): test_audit_fixes 'accounting' case used to assert that Total 120 for rows 100 and (20)
is a mismatch; run 2 changed the wrong total to 150. 120 (the accounting reading gives 80) is now exit 0 with a
warning only. Prints the result on the current gate and on the pre-run-2 gate."""
import importlib.util, os, pathlib, sys, tempfile
HERE = pathlib.Path(__file__).resolve().parent
md = "# T\n\n| Item | Value |\n| :--- | ---: |\n| A | 100 |\n| B | (20) |\n| Total | 120 |\n"
for label, root in (("current", HERE.parent / "current"), ("pre_run2", HERE.parent / "work" / "pre_run2")):
    spec = importlib.util.spec_from_file_location(f"vrg_{label}", root / "scripts" / "verify_report_gates.py")
    m = importlib.util.module_from_spec(spec); sys.modules[spec.name] = m; spec.loader.exec_module(m)
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / "r.md"; p.write_text(md, encoding="utf-8")
        rep = m.audit_report(str(p))
    print(f"{label}: exit={rep['exit_code']} errors={[e['gate'] for e in rep['errors']]} warnings={[w['gate'] for w in rep['warnings']]}")
