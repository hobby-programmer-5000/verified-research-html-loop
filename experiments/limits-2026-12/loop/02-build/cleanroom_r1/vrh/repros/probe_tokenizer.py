"""Tokenizer-level differentials (pre-existing area): gate verdict vs Chrome running the handler."""
import os
from _gate import show
HEAD = '<!doctype html><html><head><meta charset="utf-8"><title>t</title></head><body>'
J = 'document.body.dataset.pwned=1'
cases = {
 "slash_sep": f'<img/src=x/onerror={J}>',
 "quote_junk": f'<img """ src=x onerror={J}>',
 "svg_cdata_then_style": f'<svg viewBox="0 0 1 1"><![CDATA[x]]><style><img src=x onerror={J}></style></svg>',
 "math_cdata_bogus": f'<math><![CDATA[</math><img src=x onerror={J}>]]></math>',
 "pi_bogus_comment": f'<?x <img src=x onerror={J}> ?>',
 "endtag_attrs": f'</p title="<img src=x onerror={J}>">',
 "bogus_endtag": f'</ <img src=x onerror={J}>>',
 "comment_short": f'<!--><img src=x onerror={J}>-->',
 "comment_short2": f'<!---><img src=x onerror={J}>-->',
 "nested_noscript_template": f'<template><style></template><img src=x onerror={J}></style>',
 "textarea_in_svg_fo": f'<svg viewBox="0 0 1 1"><foreignObject><textarea><img src=x onerror={J}></textarea></foreignObject></svg>',
}
if __name__ == "__main__":
    from _chrome import run
    for k, v in cases.items():
        page = HEAD + v + '</body></html>'
        show(k, page)
        if not os.environ.get("NOCHROME"):
            print("   chrome handler ran:", run(page)["pwned"])
