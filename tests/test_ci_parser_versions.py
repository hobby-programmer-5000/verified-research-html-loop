"""The HTML gate must read the same elements as raw text on every Python patch release.

Older html.parser releases list only `script` and `style` in HTMLParser.CDATA_CONTENT_ELEMENTS. The python.org
CPython 3.12.10 and 3.10.11 that GitHub's Windows and macOS runners install are such releases, so a gate that took
the list from the stdlib read markup inside <xmp>, <iframe>, <noembed> and <noframes> as elements there and missed
a handler a browser runs (CI of PR #6, 2026-12-13; experiments/limits-2026-12/loop/02-build/ci_fix_r3/). These
tests load a fresh copy of the gate while html.parser looks like an old release, so they check that case on any
Python.

VRH_GATE_UNDER_TEST=<path to a verify_html_gates.py> runs the tests against another copy of the gate.
"""
from __future__ import annotations

import html.parser
import importlib.util
import os
import pathlib
import tempfile
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
GATE = pathlib.Path(os.environ.get("VRH_GATE_UNDER_TEST") or REPO_ROOT / "scripts" / "verify_html_gates.py")

CSP = "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">"
HEAD = f'<!doctype html><html><head><meta charset="utf-8">{CSP}<title>p</title>'
H = "onerror=document.body.dataset.pwned=1"
RAW_TEXT = ("script", "style", "xmp", "iframe", "noembed", "noframes", "noscript")


def _load_gate_with_old_parser():  # type: ignore[no-untyped-def]
    """A fresh module instance of the gate, imported while html.parser lists only script and style."""
    with mock.patch.object(html.parser.HTMLParser, "CDATA_CONTENT_ELEMENTS", ("script", "style")):
        spec = importlib.util.spec_from_file_location("vhg_old_parser", GATE)
        mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        return mod


class TestRawTextOnOldParsers(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self._td.name)

    def tearDown(self) -> None:
        self._td.cleanup()

    def _gates(self, gate, body: str) -> list[str]:  # type: ignore[no-untyped-def]
        p = self.dir / "r.html"
        p.write_text(f"{HEAD}</head><body>{body}</body></html>", encoding="utf-8")
        with mock.patch.object(html.parser.HTMLParser, "CDATA_CONTENT_ELEMENTS", ("script", "style")):
            rep = gate.audit_html_file(str(p), check_links=False)
        return sorted({e["gate"] for e in rep["errors"]})

    def test_ci_raw_text_list_does_not_come_from_the_stdlib(self) -> None:
        gate = _load_gate_with_old_parser()
        self.assertEqual(set(gate._ReportHTMLParser.CDATA_CONTENT_ELEMENTS), set(RAW_TEXT))

    def test_ci_handler_after_raw_text_end_tag_in_attribute_is_found_on_old_parsers(self) -> None:
        # In a browser the raw text ends at the "</tag>" inside the attribute value, so the <img> is live.
        gate = _load_gate_with_old_parser()
        for tag in ("xmp", "iframe", "noembed", "noframes", "noscript", "style"):
            for close in ("", "/"):
                body = f'<{tag}{close}><a title="</{tag}><img src=x {H}>"></a>'
                with self.subTest(body=body):
                    self.assertIn("inline_handler", self._gates(gate, body))

    def test_ci_markup_inside_raw_text_stays_inert_on_old_parsers(self) -> None:
        # Text that only looks like a handler inside raw text is inert in a browser, so the gate must not flag it.
        gate = _load_gate_with_old_parser()
        for tag in ("xmp", "noembed", "noframes"):
            body = f"<{tag}><img src=x {H}></{tag}>"
            with self.subTest(body=body):
                self.assertNotIn("inline_handler", self._gates(gate, body))


if __name__ == "__main__":
    unittest.main()
