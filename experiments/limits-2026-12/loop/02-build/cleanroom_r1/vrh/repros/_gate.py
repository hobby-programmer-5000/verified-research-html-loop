"""Shared helper for the review repros: load the gate from ../current (or $VRH_GATE) and audit HTML in a temp dir."""
import importlib.util, os, pathlib, sys, tempfile, json

HERE = pathlib.Path(__file__).resolve().parent
GATE = pathlib.Path(os.environ.get("VRH_GATE", HERE.parent / "current" / "scripts" / "verify_html_gates.py"))


def load():
    spec = importlib.util.spec_from_file_location("vhg_under_review", GATE)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["vhg_under_review"] = mod
    spec.loader.exec_module(mod)
    return mod


G = load()


def audit(html: str, **kw):
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / "r.html"
        p.write_text(html, encoding="utf-8")
        kw.setdefault("check_links", False)
        rep = G.audit_html_file(str(p), **kw)
    return rep


def show(name: str, html: str, **kw):
    rep = audit(html, **kw)
    errs = sorted({e["gate"] for e in rep["errors"]})
    warns = sorted({w["gate"] for w in rep.get("warnings", [])})
    print(f"{name}: exit={rep['exit_code']} errors={errs} warnings={warns}")
    return rep


def tree(html: str):
    p = G._ReportHTMLParser()
    p.feed(html)
    p.close()
    out = []

    def walk(n, d):
        for c in n.children:
            out.append("  " * d + f"{c.ns}:{c.tag}")
            walk(c, d + 1)

    walk(p.root, 0)
    return "\n".join(out)
