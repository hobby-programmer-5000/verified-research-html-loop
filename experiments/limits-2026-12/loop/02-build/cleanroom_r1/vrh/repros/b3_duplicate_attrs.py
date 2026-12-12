"""B3 (pre-existing): duplicate attributes. html.parser keeps both, the gate's dict keeps the LAST; a browser keeps the
FIRST. A javascript: href or a network src hidden in the first copy is not reported."""
import os
from _gate import show
HEAD = '<!doctype html><html><head><meta charset="utf-8"><title>t</title></head><body>'
cases = {
    "dup_href_javascript": '<a id="l" href="javascript:document.body.dataset.pwned=1" href="#x">x</a><p id="x">y</p>',
    "dup_src_network": '<img alt="" src="https://example.invalid/a.png" src="data:image/png;base64,AAAA">',
}
for k, v in cases.items():
    page = HEAD + v + '</body></html>'
    show(k, page)
if not os.environ.get("NOCHROME"):
    from _chrome import run
    page = HEAD + cases["dup_href_javascript"].replace('<a id', '<a id') + '<script>document.getElementById("l").click()</script></body></html>'
    print("   chrome: clicking the link ran the javascript: href:", run(page)["pwned"])
