"""B6 (L9 regression): a rule value a browser drops as invalid (unitless font-size in a standards-mode document,
@media print, an invalid selector list) now beats the presentation attribute in the gate. With a unitless
font-size:24 rule the gate takes 12px text for large text (needs 4.5:1, not 7:1) and passes a 4.54:1 label.
Chrome keeps the 12px attribute (computed font-size printed below)."""
import os, re, subprocess, tempfile, pathlib
from _gate import show
PAGE = ('<!doctype html><html><head><meta charset="utf-8"><title>t</title><style>text{font-size:24}</style></head><body>'
        '<svg viewBox="0 0 300 60"><rect id="bg" x="0" y="0" width="300" height="60" fill="#FFFFFF"/>'
        '<text id="t" x="10" y="30" font-size="12" fill="#767676">Label</text></svg></body></html>')
show("unitless_font_size_rule", PAGE)
show("control_without_rule", PAGE.replace("text{font-size:24}", ""))
if not os.environ.get("NOCHROME"):
    from _chrome import CHROME, BUNDLE
    js = "<script>addEventListener('load',()=>{document.documentElement.dataset.fs=getComputedStyle(document.getElementById('t')).fontSize})</script>"
    with tempfile.TemporaryDirectory(dir=BUNDLE) as d:
        p = pathlib.Path(d) / "p.html"; p.write_text(PAGE.replace("</head>", js + "</head>"), encoding="utf-8")
        out = subprocess.run([CHROME, "--headless=new", f"--user-data-dir={BUNDLE / 'chrome_profile'}", "--no-first-run",
                              "--virtual-time-budget=2000", "--dump-dom", p.as_uri()], capture_output=True, text=True, encoding="utf-8", timeout=60).stdout
    print("chrome computed font-size of #t:", re.search(r'data-fs="([^"]*)"', out).group(1))
