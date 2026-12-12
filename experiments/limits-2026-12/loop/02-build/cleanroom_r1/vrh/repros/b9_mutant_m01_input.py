"""B9 (test gap): an input that tells the current gate from mutant m01 (HTML scope markers dropped from the
button scope used by </p>). The current gate builds Chrome's tree; the suite has no case with a table cell (or
another HTML scope marker) between the </p> and an open <p>, so m01 survives."""
import json, os
from _gate import tree
HTML = '<p id="o"><table><tbody><tr><td></p>x</td></tr></tbody></table>'
print("gate tree:\n" + tree("<body>" + HTML))
if not os.environ.get("NOCHROME"):
    from _chrome import run
    print("chrome tree (under body):", run('<!doctype html><html><head><title>t</title></head><body>' + HTML + '</body></html>')["tree"])
