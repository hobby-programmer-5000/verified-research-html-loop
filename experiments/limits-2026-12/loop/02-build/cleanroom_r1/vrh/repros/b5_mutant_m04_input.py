"""B5 (test gap): input that kills mutant m04 (foreign end-tag walk that does not stop at the first HTML element).
Current gate and Chrome agree (handler found / runs); the mutant passes it. No test in the suite has this shape.
Run with VRH_GATE=<mutant copy> to see the mutant's verdict."""
import os
from _gate import show
PAGE = ('<!doctype html><html><head><meta charset="utf-8"><title>t</title></head><body>'
        '<div><svg viewBox="0 0 1 1"><desc><svg viewBox="0 0 1 1"><g></div>'
        '<style><img src=x onerror=document.body.dataset.pwned=1></style></g></svg></desc></svg></div></body></html>')
show("svg_in_desc_then_div_endtag", PAGE)
if not os.environ.get("NOCHROME"):
    from _chrome import run
    print("   chrome handler ran:", run(PAGE)["pwned"])
