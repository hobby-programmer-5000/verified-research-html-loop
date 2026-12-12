"""A3 (run-2 F10 follow-up): a conflict "disclosure" the reader cannot see still satisfies the tier-1 conflict gate
when it is hidden by other means than the hidden attribute / aria-hidden / inline display:none|visibility:hidden.
Expected for every hidden case: unsurfaced_tier1_conflict (as for the inline-style cases F10 fixed)."""
import importlib.util, json, os, pathlib, sys, tempfile
HERE = pathlib.Path(__file__).resolve().parent
root = pathlib.Path(os.environ.get("VRH_ROOT", HERE.parent / "current"))
spec = importlib.util.spec_from_file_location("vel_rv", root / "scripts" / "verify_evidence_ledger.py")
vel = importlib.util.module_from_spec(spec); sys.modules["vel_rv"] = vel; spec.loader.exec_module(vel)
TIER1 = [
    {"source_id": "a", "canonical_url": "https://stats-a.example/r", "authority_tier": 1, "conflict_group": "u"},
    {"source_id": "b", "canonical_url": "https://stats-b.example/r", "authority_tier": 1, "conflict_group": "u"},
]
CITES = 'Agency A 3.1% <a href="https://stats-a.example/r">[1]</a> and agency B 3.4% <a href="https://stats-b.example/r">[2]</a>'
cases = {
    "stylesheet_class_display_none": ("<style>.sr{display:none}</style>", '<span class="sr"> the figures differ</span>'),
    "closed_details_body": ("", '<details><summary>More</summary> the figures differ</details>'),
    "inline_style_no_semicolon_space": ("", '<span style="display :none"> the figures differ</span>'),
    "font_size_zero": ("", '<span style="font-size:0"> the figures differ</span>'),
    "control_visible": ("", '<span> the figures differ</span>'),
}
with tempfile.TemporaryDirectory() as d:
    d = pathlib.Path(d)
    lp = d / "ledger.json"; lp.write_text(json.dumps({"sources": TIER1}), encoding="utf-8")
    for name, (head, span) in cases.items():
        r = d / "r.html"
        r.write_text(f"<!doctype html><html><head>{head}</head><body><p>{CITES}{span}.</p></body></html>", encoding="utf-8")
        res = vel.verify_ledger(lp, [r])
        print(f"{name}: errors={[e['gate'] for e in res['errors']]}")
