"""B1: HTML end tags still pop past HTML special elements / scope markers, and </body>, </hN> differ from WHATWG.
The gate then leaves foreign content earlier (or later) than a browser; a <style> after it is read in the wrong
mode and a live onerror handler is hidden. Expected (browser): every case runs the handler -> gate must exit 1."""
from _gate import show, tree

PAY_SVG_STYLE = '<style><img src=x onerror=document.title=1></style>'          # live if <style> is an SVG element
PAY_HTML_STYLE = '<style><a title="</style><img src=x onerror=document.title=1>"></a></style>'  # live if HTML rawtext
HEAD = '<!doctype html><html><head><meta charset="utf-8"><title>t</title></head><body>'
cases = {
    # browser: </span> walks svg -> div (special) -> token ignored; svg stays open -> <style> is SVG -> img breaks out
    "span_over_div": '<span><div><svg viewBox="0 0 1 1"></span>' + PAY_SVG_STYLE,
    # browser: </div> needs div in (default) scope; td is a scope marker -> ignored; svg stays open
    "div_over_td": '<div><table><tr><td><svg viewBox="0 0 1 1"></div>' + PAY_SVG_STYLE,
    # browser: </body> only switches to "after body", pops nothing; svg stays open
    "body_endtag": '<svg viewBox="0 0 1 1"></body>' + PAY_SVG_STYLE,
    # browser: </h1> closes an open h2 (any h1-h6) and the svg inside it; <style> is HTML rawtext
    "h1_closes_h2": '<h2><svg viewBox="0 0 1 1"></h1>' + PAY_HTML_STYLE,
}
for name, body in cases.items():
    show(name, HEAD + body + '</body></html>')
print("tree span_over_div:\n" + tree('<body><span><div><svg></span><style><img></style>'))
