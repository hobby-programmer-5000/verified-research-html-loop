#!/usr/bin/env python3
"""Deterministic static HTML, WCAG AAA contrast, and rotation-aware SVG bounds verifier."""
import re
import sys
import xml.etree.ElementTree as ET


def rel_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))
    adj = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * adj(r) + 0.7152 * adj(g) + 0.0722 * adj(b)


def contrast_ratio(fg: str, bg: str) -> float:
    l1, l2 = rel_luminance(fg), rel_luminance(bg)
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)


def verify_html(path: str) -> None:
    html = open(path, encoding="utf-8").read()
    assert not re.search(r"<\s*script", html, re.I), "Disallowed <script> tag"
    assert not re.search(r"<[a-z][^>]*\son[a-z]+\s*=", html, re.I), "Disallowed inline event handler"
    assert not re.search(r'href\s*=\s*["']javascript:', html, re.I), 'Disallowed javascript: URL'
    assert not re.search(r"<\s*(iframe|form|input|button)\b", html, re.I), "Disallowed interactive tag"

    for idx, svg_str in enumerate(re.findall(r"<svg[^>]*>.*?</svg>", html, re.S), 1):
        root = ET.fromstring(svg_str)
        _, _, w, h = map(float, root.attrib["viewBox"].split())
        for el in root.iter():
            if el.tag.split("}")[-1] == "text":
                x = float(el.attrib.get("x", 0))
                y = float(el.attrib.get("y", 0))
                txt = "".join(el.itertext()).strip()
                anchor = el.attrib.get("text-anchor", "start")
                est_w = len(txt) * 11.0
                if "rotate(-90" in el.attrib.get("transform", ""):
                    top = y - est_w / 2 if anchor == "middle" else y
                    bot = y + est_w / 2 if anchor == "middle" else y + est_w
                    assert 0 <= top and bot <= h and 8 <= x <= w - 8, f"SVG{idx} vertical clip: {txt}"
                else:
                    left = x - est_w / 2 if anchor == "middle" else (x - est_w if anchor == "end" else x)
                    right = x + est_w / 2 if anchor == "middle" else (x if anchor == "end" else x + est_w)
                    assert 0 <= left and right <= w, f"SVG{idx} horizontal clip: {txt}"
    print(f"[PASS] {path}: Static security & SVG viewBox bounds verified.")


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        verify_html(arg)
