"""Browser side of A2: a local 127.0.0.1 server logs which escaped @import forms Chrome fetches."""
import http.server, threading, pathlib, subprocess, tempfile
from _chrome import CHROME, BUNDLE
hits = []
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        hits.append(self.path); self.send_response(200); self.send_header("Content-Type", "text/css"); self.end_headers(); self.wfile.write(b"p{color:#000}")
    def log_message(self, *a): pass
srv = http.server.HTTPServer(("127.0.0.1", 0), H); port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
css = f'@import "\\68ttp://127.0.0.1:{port}/string_escape.css"; @\\69mport "http://127.0.0.1:{port}/atkeyword_escape.css";'
# both @import rules must precede other rules; Chrome accepts consecutive @imports
with tempfile.TemporaryDirectory(dir=BUNDLE) as d:
    p = pathlib.Path(d) / "p.html"
    p.write_text(f'<!doctype html><html><head><style>{css}</style></head><body><p>x</p></body></html>', encoding="utf-8")
    subprocess.run([CHROME, "--headless=new", f"--user-data-dir={BUNDLE / 'chrome_profile'}", "--no-first-run",
                    "--virtual-time-budget=3000", "--dump-dom", p.as_uri()], capture_output=True, timeout=60)
print("requests seen by the local server:", sorted(hits))
