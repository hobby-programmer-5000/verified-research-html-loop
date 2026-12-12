"""Section A spot checks of the run-2 fixes named in the triage (F1, F6, F7, F8 inputs written fresh by the reviewer)."""
from _gate import show
HEAD = '<!doctype html><html><head><meta charset="utf-8">{csp}<title>t</title></head><body>'
J = 'document.body.dataset.pwned=1'
for name, csp, body, want in [
    ("F1_svg_title", "", f'<svg viewBox="0 0 1 1"><title><img src=x onerror={J}></title></svg>', 1),
    ("F1_math_title", "", f'<math><title><img src=x onerror={J}></title></math>', 1),
    ("F1_svg_desc_style_html_rawtext_ok", "", f'<svg viewBox="0 0 1 1"><desc><style>p{{color:#000}}</style></desc></svg>', 0),
    ("F6_script_src_attr_unsafe_inline", '<meta http-equiv="Content-Security-Policy" content="script-src \'none\'; script-src-attr \'unsafe-inline\'">', '<p>x</p>', 1),
    ("F6_script_src_elem_star", '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src-elem *">', '<p>x</p>', 1),
    ("F7_image_set_string", "", '<div style="background-image:image-set(\'https://e.example/a.png\' 1x)">x</div>', 1),
]:
    rep = show(name, HEAD.format(csp=csp) + body + "</body></html>", require_csp=bool(csp))
    print("   OK" if (rep["exit_code"] == want) else f"   UNEXPECTED (want exit {want})")
