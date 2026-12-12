"""B4 (pre-existing, L9-adjacent): SVG presentation attributes that take url() (mask, cursor, fill, filter, clip-path,
marker-*) are not checked for network URLs; only the style attribute and <style> are. A local 127.0.0.1 server
records which ones Chrome fetches; the gate is run on the same page with an https://evil.example host instead."""
import http.server, threading, pathlib, subprocess, tempfile, os
from _gate import show
ATTRS = ["mask", "cursor", "fill", "filter", "clip-path", "marker-start", "stroke"]
def page(host):
    shapes = "".join(f'<rect x="0" y="0" width="10" height="10" {a}="url({host}/{a}.svg#x)"/>' for a in ATTRS)
    return f'<!doctype html><html><head><meta charset="utf-8"><title>t</title></head><body><svg viewBox="0 0 10 10">{shapes}</svg></body></html>'
show("gate_with_network_urls", page("https://evil.example"))
if not os.environ.get("NOCHROME"):
    from _chrome import CHROME, BUNDLE
    hits = []
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path); self.send_response(404); self.end_headers()
        def log_message(self, *a): pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H); port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(dir=BUNDLE) as d:
        p = pathlib.Path(d) / "p.html"; p.write_text(page(f"http://127.0.0.1:{port}"), encoding="utf-8")
        subprocess.run([CHROME, "--headless=new", f"--user-data-dir={BUNDLE / 'chrome_profile'}", "--no-first-run",
                        "--virtual-time-budget=3000", "--dump-dom", p.as_uri()], capture_output=True, timeout=60)
    print("chrome fetched:", sorted(hits))
