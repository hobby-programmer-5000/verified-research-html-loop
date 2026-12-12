"""A4 probe (run-2 F5 area): other CommonMark link-destination forms that render as a link to an ungrounded URL.
Expected for each: ungrounded_url."""
import importlib.util, json, os, pathlib, sys, tempfile
HERE = pathlib.Path(__file__).resolve().parent
root = pathlib.Path(os.environ.get("VRH_ROOT", HERE.parent / "current"))
spec = importlib.util.spec_from_file_location("vel_rv", root / "scripts" / "verify_evidence_ledger.py")
vel = importlib.util.module_from_spec(spec); sys.modules["vel_rv"] = vel; spec.loader.exec_module(vel)
real = [{"source_id": "s1", "canonical_url": "https://example.org/real"}]
cases = {
    "angle_bracket_dest": "See [x](<https://hallucinated.example/p>) and https://example.org/real\n",
    "angle_bracket_entity": "See [x](<https&#58;//hallucinated.example/p>) and https://example.org/real\n",
    "autolink_entity": "See <https&#58;//hallucinated.example/p> and https://example.org/real\n",
    "ref_def_angle_entity": "See [x][r] and https://example.org/real\n\n[r]: <https&#58;//hallucinated.example/p>\n",
    "html_a_in_md_entity": 'See <a href="https&#58;//hallucinated.example/p">x</a> and https://example.org/real\n',
    "title_after_dest_entity": 'See [x](https&#58;//hallucinated.example/p "t") and https://example.org/real\n',
}
with tempfile.TemporaryDirectory() as d:
    d = pathlib.Path(d)
    lp = d / "ledger.json"; lp.write_text(json.dumps({"sources": real}), encoding="utf-8")
    for name, md in cases.items():
        r = d / "r.md"; r.write_text(md, encoding="utf-8")
        res = vel.verify_ledger(lp, [r])
        print(f"{name}: errors={[e['gate'] for e in res['errors']]}")
