#!/usr/bin/env python3
"""Optional zero-dependency offline Chromium/Edge CDP DOM SVG getBBox()+getCTM() probe.

Launches a local headless browser with offline host isolation (`MAP * ~NOTFOUND , EXCLUDE 127.0.0.1`),
waits until the tab has loaded the report itself (not the initial about:blank), measures exact rendered
`<svg>` `<text>` bounding boxes via `getBBox()` + `getCTM()`, and verifies viewBox clipping and
text-to-text overlaps. A run that never reaches the report document is an ERROR, never a PASS. Gracefully
reports SKIPPED if no local Chromium/Edge binary is available.

Exit codes:
  0  PASS (or SKIPPED when --allow-missing and browser unavailable)
  2  Rendered SVG clipping, fewer SVGs measured than expected, or severe overlap detected
  4  Invalid CLI usage or file missing (checked before looking for a browser)
  5  Browser launch / CDP timeout, report document never loaded, or browser unavailable (without --allow-missing)
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import http.server
import json
import os
import pathlib
import secrets
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def _safe_which(name: str) -> str | None:
    """shutil.which without the current directory, which Windows searches before PATH.

    A folder the gate is run from could otherwise supply its own chrome.bat, taskkill.exe and so on.
    A current directory that is itself listed in PATH is still searched, in PATH order."""
    found = shutil.which(name)
    if not found or os.name != "nt" or os.path.dirname(name):
        return found
    here = os.path.normcase(os.path.abspath(os.curdir))
    if os.path.normcase(os.path.dirname(os.path.abspath(found))) != here:
        return found
    exts = [e for e in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(os.pathsep) if e]
    names = [name] if os.path.splitext(name)[1].lower() in {e.lower() for e in exts} else [name + e for e in exts]
    for d in os.environ.get("PATH", "").split(os.pathsep):
        for n in names:
            if d and os.path.isfile(os.path.join(d, n)):
                return os.path.join(d, n)
    return None


def find_chromium_binary() -> str | None:
    for name in ("chrome", "google-chrome", "chromium", "chromium-browser", "msedge"):
        found = _safe_which(name)
        if found:
            return found
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ]
    for c in candidates:
        if pathlib.Path(c).exists():
            return c
    return None


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _kill_tree(pid: int) -> None:
    if os.name == "nt":
        # Full path: a bare name would be looked up in the current directory first.
        taskkill = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe")
        subprocess.run([taskkill, "/T", "/F", "/PID", str(pid)], capture_output=True, check=False)
    else:
        try:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
        except OSError:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass


class _MinimalCDPWebSocket:
    """Tiny RFC 6455 loopback WebSocket client using stdlib socket only."""

    def __init__(self, ws_url: str, timeout: float = 10.0) -> None:
        parsed = urllib.parse.urlparse(ws_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        path = parsed.path + (f"?{parsed.query}" if parsed.query else "")
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode("ascii"))
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("Closed during WS handshake")
            buf += chunk
        if b" 101 " not in buf.split(b"\r\n", 1)[0]:
            raise RuntimeError(f"WS handshake rejected: {buf[:120]!r}")
        self._buf = buf.split(b"\r\n\r\n", 1)[1]
        self._msg_id = 0

    def _recv_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise RuntimeError("WS closed unexpectedly")
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        mask = os.urandom(4)
        header = bytearray([0x80 | (opcode & 0x0F)])
        length = len(payload)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        header.extend(mask)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def _send_text(self, text: str) -> None:
        self._send_frame(0x1, text.encode("utf-8"))

    def _recv_frame(self) -> tuple[bool, int, bytes]:
        b1, b2 = self._recv_exact(2)
        fin = bool(b1 & 0x80)
        opcode = b1 & 0x0F
        masked = bool(b2 & 0x80)
        length = b2 & 0x7F
        if length == 126:
            length = struct.unpack("!H", self._recv_exact(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", self._recv_exact(8))[0]
        mask = self._recv_exact(4) if masked else b""
        data = self._recv_exact(length)
        if masked:
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        return fin, opcode, data

    def call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._msg_id += 1
        cid = self._msg_id
        self._send_text(json.dumps({"id": cid, "method": method, "params": params or {}}))
        fragments: list[bytes] = []
        in_text_msg = False
        while True:
            fin, op, data = self._recv_frame()
            if op == 0x8:
                raise RuntimeError("WS closed by peer")
            if op == 0x9:
                # RFC 6455: reply to Ping with Pong carrying identical payload
                self._send_frame(0xA, data)
                continue
            if op == 0xA:
                continue
            if op == 0x1:
                fragments = [data]
                in_text_msg = True
            elif op == 0x0 and in_text_msg:
                fragments.append(data)
            else:
                continue
            if fin and in_text_msg:
                full_data = b"".join(fragments)
                fragments = []
                in_text_msg = False
                msg = json.loads(full_data.decode("utf-8", errors="replace"))
                if msg.get("id") == cid:
                    return msg

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass


SVG_INSPECT_JS = r"""
(() => {
  const results = [];
  const svgs = Array.from(document.querySelectorAll('svg'));
  svgs.forEach((svg, idx) => {
    const vb = svg.viewBox && svg.viewBox.baseVal;
    if (!vb || vb.width <= 0 || vb.height <= 0) {
      results.push({ svgIndex: idx + 1, error: 'missing_or_invalid_viewBox' });
      return;
    }
    const rootCtm = svg.getScreenCTM();
    if (!rootCtm) {
      results.push({ svgIndex: idx + 1, skipped: 'no_screen_ctm', textCount: 0, clips: [], overlaps: [] });
      return;
    }
    const invRoot = rootCtm.inverse();
    const minX = vb.x, minY = vb.y, maxX = vb.x + vb.width, maxY = vb.y + vb.height;
    const boxes = [];
    const clips = [];
    const overlaps = [];
    svg.querySelectorAll('text').forEach((el) => {
      const txt = (el.textContent || '').trim();
      if (!txt) return;
      const bb = el.getBBox();
      const ctm = el.getScreenCTM();
      if (!bb || !ctm) return;
      const localToVb = invRoot.multiply(ctm);
      const pts = [
        new DOMPoint(bb.x, bb.y).matrixTransform(localToVb),
        new DOMPoint(bb.x + bb.width, bb.y).matrixTransform(localToVb),
        new DOMPoint(bb.x, bb.y + bb.height).matrixTransform(localToVb),
        new DOMPoint(bb.x + bb.width, bb.y + bb.height).matrixTransform(localToVb),
      ];
      const bx0 = Math.min(...pts.map(p => p.x));
      const bx1 = Math.max(...pts.map(p => p.x));
      const by0 = Math.min(...pts.map(p => p.y));
      const by1 = Math.max(...pts.map(p => p.y));
      const tol = 2.0;
      if (bx0 < minX - tol || bx1 > maxX + tol || by0 < minY - tol || by1 > maxY + tol) {
        clips.push({
          text: txt.slice(0, 60),
          box: [Number(bx0.toFixed(1)), Number(by0.toFixed(1)), Number(bx1.toFixed(1)), Number(by1.toFixed(1))],
          viewBox: [minX, minY, maxX, maxY]
        });
      }
      boxes.push({ text: txt.slice(0, 40), bx0, by0, bx1, by1 });
    });
    for (let i = 0; i < boxes.length; i++) {
      for (let j = i + 1; j < boxes.length; j++) {
        const a = boxes[i], b = boxes[j];
        const ox = Math.min(a.bx1, b.bx1) - Math.max(a.bx0, b.bx0);
        const oy = Math.min(a.by1, b.by1) - Math.max(a.by0, b.by0);
        if (ox > 4.0 && oy > 4.0) {
          overlaps.push({ a: a.text, b: b.text, ox: Number(ox.toFixed(1)), oy: Number(oy.toFixed(1)) });
        }
      }
    }
    results.push({ svgIndex: idx + 1, textCount: boxes.length, clips, overlaps });
  });
  return results;
})()
"""


def _probe_error(exit_code: int, gate: str, message: str) -> dict[str, Any]:
    return {
        "status": "ERROR",
        "exit_code": exit_code,
        "svgs": [],
        "errors": [{"category": "svg", "gate": gate, "line": 1, "message": message}],
        "warnings": [],
    }


def _same_document(href: Any, target_url: str) -> bool:
    return isinstance(href, str) and urllib.parse.unquote(href) == urllib.parse.unquote(target_url)


def _wait_for_document(ws: "_MinimalCDPWebSocket", target_url: str, deadline: float) -> str:
    """Wait until the tab shows target_url with readyState 'complete'; return the last location seen.

    Chrome starts every tab on about:blank, whose readyState is already 'complete', so readyState alone
    would measure an empty document. If the tab has not left about:blank after a while, navigate it."""
    last_href = ""
    navigated = False
    started = time.monotonic()
    while time.monotonic() < deadline:
        r_state = ws.call(
            "Runtime.evaluate",
            {"expression": "JSON.stringify([location.href, document.readyState])", "returnByValue": True},
        )
        raw = r_state.get("result", {}).get("result", {}).get("value")
        try:
            href, state = json.loads(raw) if isinstance(raw, str) else ("", "")
        except ValueError:
            href, state = "", ""
        last_href = str(href)
        if _same_document(href, target_url) and state == "complete":
            return last_href
        if not navigated and not _same_document(href, target_url) and time.monotonic() - started > 3.0:
            ws.call("Page.navigate", {"url": target_url})
            navigated = True
        time.sleep(0.1)
    return last_href


def probe_html_svg_bbox(html_path: str, timeout: float = 12.0, expected_svgs: int | None = None) -> dict[str, Any]:
    """Measure live rendered SVG text bounding boxes using offline headless Chromium/Edge.

    expected_svgs: number of top-level <svg> elements a static parse found; measuring fewer is an error."""
    fp = pathlib.Path(html_path).resolve()
    if not fp.is_file():
        return _probe_error(4, "file_exists", f"Not found: {fp}")

    browser = find_chromium_binary()
    if not browser:
        return {"status": "SKIPPED", "skipped_tool": "chromium/msedge", "svgs": [], "errors": [], "warnings": []}

    # Serve single HTML directory on 127.0.0.1:0, under a random path prefix that only this run's browser knows.
    # A request with another Host header (a page in the user's own browser reaching the port through DNS
    # rebinding) or without the prefix (another local process) gets 404, and folders are never listed.
    url_token = secrets.token_urlsafe(16)

    class _QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a: Any, **kw: Any) -> None:
            super().__init__(*a, directory=str(fp.parent), **kw)

        def log_message(self, *_: Any) -> None:
            pass

        def _strip_token(self) -> bool:
            port = self.server.server_address[1]
            if self.headers.get("Host") != f"127.0.0.1:{port}" or not self.path.startswith(f"/{url_token}/"):
                self.send_error(404)
                return False
            self.path = self.path[len(url_token) + 1:]
            return True

        def do_GET(self) -> None:
            if self._strip_token():
                super().do_GET()

        def do_HEAD(self) -> None:
            if self._strip_token():
                super().do_HEAD()

        def list_directory(self, path: Any) -> None:
            self.send_error(404)
            return None

    class _QuietServer(http.server.HTTPServer):
        def handle_error(self, request: Any, client_address: Any) -> None:
            # Suppress benign ConnectionResetError / BrokenPipeError during browser teardown
            exc = sys.exc_info()[1]
            if isinstance(exc, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError, OSError)):
                return
            super().handle_error(request, client_address)

    srv = _QuietServer(("127.0.0.1", 0), _QuietHandler)
    http_port = srv.server_address[1]
    srv_thread = threading.Thread(target=srv.serve_forever, daemon=True)
    srv_thread.start()

    cdp_port = _free_port()
    user_data_dir = tempfile.mkdtemp(prefix="vrl_bbox_")
    target_url = f"http://127.0.0.1:{http_port}/{url_token}/{urllib.parse.quote(fp.name)}"

    cmd = [
        browser,
        "--headless=new",
        f"--remote-debugging-port={cdp_port}",
        f"--user-data-dir={user_data_dir}",
        "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
        # Not "<-loopback>": that removes Chromium's built-in loopback bypass and sends the report to a proxy.
        "--proxy-bypass-list=127.0.0.1;localhost",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-background-networking",
        "--disable-gpu",
        "--window-size=1280,900",
        target_url,
    ]
    env = os.environ.copy()
    env["NO_PROXY"] = "127.0.0.1,localhost"
    env["no_proxy"] = "127.0.0.1,localhost"

    kwargs: dict[str, Any] = {
        "env": env,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if os.name != "nt":
        kwargs["start_new_session"] = True
    else:
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP

    proc = subprocess.Popen(cmd, **kwargs)
    ws: _MinimalCDPWebSocket | None = None
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        deadline = time.monotonic() + timeout
        ws_url = None
        while time.monotonic() < deadline:
            try:
                with opener.open(f"http://127.0.0.1:{cdp_port}/json/list", timeout=1.5) as resp:
                    targets = json.loads(resp.read().decode("utf-8", errors="replace"))
                pages = [t for t in targets if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
                # Prefer the tab that already shows the report over a stray about:blank tab.
                pages.sort(key=lambda t: not _same_document(t.get("url"), target_url))
                if pages:
                    ws_url = pages[0]["webSocketDebuggerUrl"]
                    break
            except Exception:
                pass
            time.sleep(0.2)
        if not ws_url:
            return _probe_error(5, "browser_cdp_timeout", f"Timed out after {timeout:g}s waiting for headless browser CDP")

        try:
            ws = _MinimalCDPWebSocket(ws_url, timeout=timeout)
            last_href = _wait_for_document(ws, target_url, deadline)
            if not _same_document(last_href, target_url):
                return _probe_error(
                    5,
                    "browser_document_timeout",
                    f"Browser never loaded the report within {timeout:g}s (tab still at {last_href or 'no document'}); nothing was measured",
                )
            expr = "JSON.stringify({href: location.href, svgs: " + SVG_INSPECT_JS.strip() + "})"
            ev = ws.call("Runtime.evaluate", {"expression": expr, "returnByValue": True})
        except (OSError, RuntimeError, ValueError) as exc:
            return _probe_error(5, "browser_cdp_error", f"CDP session failed: {exc}")
        raw_val = ev.get("result", {}).get("result", {}).get("value")
        try:
            measured = json.loads(raw_val) if isinstance(raw_val, str) else {}
        except ValueError:
            measured = {}
        if not _same_document(measured.get("href"), target_url):
            return _probe_error(
                5, "browser_document_timeout", f"Measurement ran on {measured.get('href') or 'no document'}, not the report"
            )
        svgs = measured.get("svgs") or []
        errors: list[dict[str, Any]] = []
        warnings: list[dict[str, Any]] = []
        if expected_svgs is not None and len(svgs) < expected_svgs:
            errors.append(
                {
                    "category": "svg",
                    "gate": "browser_svg_count_mismatch",
                    "line": 1,
                    "message": f"Browser measured {len(svgs)} SVG(s) but the document has {expected_svgs}",
                }
            )
        for s in svgs:
            sidx = s.get("svgIndex")
            if s.get("error"):
                errors.append({"category": "svg", "gate": "browser_svg_viewbox", "line": 1, "message": f"SVG{sidx}: {s['error']}"})
            for cl in s.get("clips", []):
                errors.append(
                    {
                        "category": "svg",
                        "gate": "browser_svg_clip",
                        "line": 1,
                        "message": f"SVG{sidx} rendered DOM clip: '{cl['text']}' box={cl['box']} outside viewBox={cl['viewBox']}",
                    }
                )
            for ov in s.get("overlaps", []):
                warnings.append(
                    {
                        "category": "svg",
                        "gate": "browser_svg_overlap",
                        "line": 1,
                        "message": f"SVG{sidx} rendered DOM overlap ({ov['ox']}x{ov['oy']}px): '{ov['a']}' vs '{ov['b']}'",
                    }
                )
        return {
            "status": "PASS" if not errors else "FAIL",
            "exit_code": 0 if not errors else 2,
            "browser": pathlib.Path(browser).name,
            "svg_count": len(svgs),
            "svgs": svgs,
            "errors": errors,
            "warnings": warnings,
        }
    finally:
        if ws is not None:
            ws.close()
        _kill_tree(proc.pid)
        try:
            proc.wait(timeout=3)
        except Exception:
            pass
        srv.shutdown()
        srv.server_close()
        shutil.rmtree(user_data_dir, ignore_errors=True)


class _UsageExit4Parser(argparse.ArgumentParser):
    """argparse exits 2 on bad usage; this script documents (and uses 2 for) rendered clipping, so usage is 4."""

    def error(self, message: str) -> None:  # type: ignore[override]
        self.print_usage(sys.stderr)
        self.exit(4, f"{self.prog}: error: {message}\n")


def main(argv: list[str] | None = None) -> int:
    p = _UsageExit4Parser(description="Offline headless Chromium/Edge SVG getBBox()+getCTM() verifier.")
    p.add_argument("html_file", help="Path to static HTML report.")
    p.add_argument("--timeout", type=float, default=12.0, help="Hard timeout in seconds (default: 12).")
    p.add_argument("--allow-missing", action="store_true", help="Exit 0 with SKIPPED if no browser binary is installed.")
    p.add_argument("--json", action="store_true", help="Emit JSON to stdout.")
    args = p.parse_args(argv)

    res = probe_html_svg_bbox(args.html_file, timeout=args.timeout)
    if res["status"] == "SKIPPED":
        rc = 0 if args.allow_missing else 5
    else:
        rc = int(res.get("exit_code", 0))
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        for w in res.get("warnings", []):
            print(f"[WARN][{w['gate']}] {w['message']}", file=sys.stderr)
        for e in res.get("errors", []):
            print(f"[FAIL][{e['gate']}] {e['message']}", file=sys.stderr)
        if res["status"] == "PASS":
            print(f"[PASS] Browser DOM bbox ({res.get('browser')}): {res.get('svg_count', 0)} SVG(s) verified with 0 clips.")
        elif res["status"] == "SKIPPED":
            print("[SKIP] No local Chromium/Edge binary found for --browser-bbox.", file=sys.stderr)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
