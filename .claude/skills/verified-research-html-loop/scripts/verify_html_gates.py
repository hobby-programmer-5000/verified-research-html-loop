#!/usr/bin/env python3
"""Comprehensive static HTML, WCAG 2.2 (+ advisory APCA), CSS4 color, SVG 2 CTM/UAX#11,
link/citation grounding, CSP3, and hygiene verifier for verified-research-html-loop.

Zero-dependency Python 3.10+ stdlib implementation.
Preserves backward-compatible Python API (`rel_luminance`, `contrast_ratio`, `verify_html`).

Exit codes:
  0  All gates passed
  1  Static security, CSP, or self-containment failure
  2  WCAG 2.2 contrast or SVG 2 layout/bounds/overlap failure
  3  Link/anchor/redirect/DOI, invisible-Unicode, placeholder, or PII failure
  4  Invalid CLI usage or file not found
"""
from __future__ import annotations

import argparse
import html as html_lib
import html.parser
import json
import math
import pathlib
import re
import sys
import unicodedata
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# ---------------------------------------------------------------------------
# 1. W3C CSS Color 4 Parser + WCAG 2.2 Relative Luminance (0.04045) + APCA Lc
# ---------------------------------------------------------------------------

NAMED_COLORS: dict[str, tuple[int, int, int, float]] = {
    "black": (0, 0, 0, 1.0),
    "white": (255, 255, 255, 1.0),
    "red": (255, 0, 0, 1.0),
    "green": (0, 128, 0, 1.0),
    "blue": (0, 0, 255, 1.0),
    "gray": (128, 128, 128, 1.0),
    "grey": (128, 128, 128, 1.0),
    "navy": (0, 0, 128, 1.0),
    "teal": (0, 128, 128, 1.0),
    "maroon": (128, 0, 0, 1.0),
    "purple": (128, 0, 128, 1.0),
    "olive": (128, 128, 0, 1.0),
    "silver": (192, 192, 192, 1.0),
    "yellow": (255, 255, 0, 1.0),
    "orange": (255, 165, 0, 1.0),
    "transparent": (0, 0, 0, 0.0),
}


def _clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)


def _linear_to_srgb_channel(c: float) -> float:
    c = _clamp01(c)
    if c <= 0.0031308:
        return 12.92 * c
    return 1.055 * (c ** (1.0 / 2.4)) - 0.055


def _oklab_to_srgb(L: float, a: float, b: float) -> tuple[int, int, int]:
    # Normative W3C CSS Color Module Level 4 matrices (OKLab -> LMS -> XYZ D65 -> linear sRGB)
    l_ = L + 0.3963377773761749 * a + 0.2158037573099136 * b
    m_ = L - 0.1055613458156586 * a - 0.0638541728258133 * b
    s_ = L - 0.0894841775298119 * a - 1.2914855480194092 * b
    l3, m3, s3 = l_ ** 3, m_ ** 3, s_ ** 3
    x = 1.2268798758459243 * l3 - 0.5578149944602171 * m3 + 0.2813910456659647 * s3
    y = -0.0405757452148008 * l3 + 1.1122868032803170 * m3 - 0.0717110580655164 * s3
    z = -0.0763729366746601 * l3 - 0.4214933324022432 * m3 + 1.5869240198367816 * s3
    r_lin = (12831.0 / 3959.0) * x - (329.0 / 214.0) * y - (1974.0 / 3959.0) * z
    g_lin = (-851781.0 / 878810.0) * x + (1648619.0 / 878810.0) * y + (36519.0 / 878810.0) * z
    b_lin = (705.0 / 12673.0) * x - (2585.0 / 12673.0) * y + (705.0 / 667.0) * z
    return (
        round(_linear_to_srgb_channel(r_lin) * 255),
        round(_linear_to_srgb_channel(g_lin) * 255),
        round(_linear_to_srgb_channel(b_lin) * 255),
    )


def _hsl_to_srgb(h_deg: float, s: float, l: float) -> tuple[int, int, int]:
    h = (h_deg % 360.0) / 360.0
    if s == 0.0:
        v = round(_clamp01(l) * 255)
        return (v, v, v)
    q = l * (1.0 + s) if l < 0.5 else l + s - l * s
    p = 2.0 * l - q

    def hue2rgb(t: float) -> float:
        t = t % 1.0
        if t < 1.0 / 6.0:
            return p + (q - p) * 6.0 * t
        if t < 0.5:
            return q
        if t < 2.0 / 3.0:
            return p + (q - p) * (2.0 / 3.0 - t) * 6.0
        return p

    return (
        round(_clamp01(hue2rgb(h + 1.0 / 3.0)) * 255),
        round(_clamp01(hue2rgb(h)) * 255),
        round(_clamp01(hue2rgb(h - 1.0 / 3.0)) * 255),
    )


def _parse_css_angle_deg(tok: str) -> float:
    s = tok.strip().lower()
    if s == "none":
        return 0.0
    if s.endswith("grad"):
        return float(s[:-4]) * 0.9
    if s.endswith("deg"):
        return float(s[:-3])
    if s.endswith("rad"):
        return math.degrees(float(s[:-3]))
    if s.endswith("turn"):
        return float(s[:-4]) * 360.0
    return float(s)
def _parse_alpha(tok: str) -> float:
    tok = tok.strip()
    if tok.endswith("%"):
        return _clamp01(float(tok[:-1]) / 100.0)
    return _clamp01(float(tok))


def parse_css_color(value: str) -> tuple[int, int, int, float] | None:
    """Parse hex (#rgb/#rrggbb/#rgba/#rrggbbaa), named, rgb/rgba, hsl/hsla, oklab, oklch."""
    s = value.strip().lower()
    if not s or s in {"none", "currentcolor", "inherit", "initial", "unset"}:
        return None
    if s in NAMED_COLORS:
        return NAMED_COLORS[s]
    if s.startswith("#"):
        h = s[1:]
        if not re.fullmatch(r"[0-9a-f]+", h):
            return None
        if len(h) == 3:
            return (int(h[0] * 2, 16), int(h[1] * 2, 16), int(h[2] * 2, 16), 1.0)
        if len(h) == 4:
            return (int(h[0] * 2, 16), int(h[1] * 2, 16), int(h[2] * 2, 16), int(h[3] * 2, 16) / 255.0)
        if len(h) == 6:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 1.0)
        if len(h) == 8:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), int(h[6:8], 16) / 255.0)
        return None

    m = re.fullmatch(r"(rgba?|hsla?|oklab|oklch)\(([^)]+)\)", s)
    if not m:
        return None
    fn, body = m.group(1), m.group(2).strip()
    alpha = 1.0
    if "/" in body:
        body, a_part = body.split("/", 1)
        alpha = _parse_alpha(a_part)
    parts = [p for p in re.split(r"[\s,]+", body.strip()) if p]
    try:
        if fn in {"rgb", "rgba"} and len(parts) in {3, 4}:
            if len(parts) == 4:
                alpha = _parse_alpha(parts[3])
            rgb = []
            for p in parts[:3]:
                if p.endswith("%"):
                    rgb.append(round(_clamp01(float(p[:-1]) / 100.0) * 255))
                else:
                    rgb.append(max(0, min(255, round(float(p)))))
            return (rgb[0], rgb[1], rgb[2], alpha)
        if fn in {"hsl", "hsla"} and len(parts) in {3, 4}:
            if len(parts) == 4:
                alpha = _parse_alpha(parts[3])
            h_deg = _parse_css_angle_deg(parts[0])
            sat = float(parts[1].rstrip("%")) / 100.0
            lig = float(parts[2].rstrip("%")) / 100.0
            r, g, b = _hsl_to_srgb(h_deg, _clamp01(sat), _clamp01(lig))
            return (r, g, b, alpha)
        if fn == "oklab" and len(parts) == 3:
            L = float(parts[0][:-1]) / 100.0 if parts[0].endswith("%") else float(parts[0])
            a_v = float(parts[1][:-1]) * 0.004 if parts[1].endswith("%") else float(parts[1])
            b_v = float(parts[2][:-1]) * 0.004 if parts[2].endswith("%") else float(parts[2])
            r, g, b = _oklab_to_srgb(L, a_v, b_v)
            return (r, g, b, alpha)
        if fn == "oklch" and len(parts) == 3:
            L = float(parts[0][:-1]) / 100.0 if parts[0].endswith("%") else float(parts[0])
            C = float(parts[1][:-1]) * 0.004 if parts[1].endswith("%") else float(parts[1])
            h_deg = _parse_css_angle_deg(parts[2])
            rad = math.radians(h_deg)
            r, g, b = _oklab_to_srgb(L, C * math.cos(rad), C * math.sin(rad))
            return (r, g, b, alpha)
    except ValueError:
        return None
    return None


def _composite(fg: tuple[int, int, int, float], bg: tuple[int, int, int, float]) -> tuple[int, int, int]:
    a = fg[3]
    if a >= 0.999:
        return (fg[0], fg[1], fg[2])
    return (
        round(a * fg[0] + (1.0 - a) * bg[0]),
        round(a * fg[1] + (1.0 - a) * bg[1]),
        round(a * fg[2] + (1.0 - a) * bg[2]),
    )


def _rgb_luminance(r8: int, g8: int, b8: int) -> float:
    # Normative W3C WCAG 2.2 / IEC 61966-2-1 threshold: 0.04045
    def lin(v8: int) -> float:
        c = v8 / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(r8) + 0.7152 * lin(g8) + 0.0722 * lin(b8)


def rel_luminance(color: str) -> float:
    """Compute WCAG 2.2 relative luminance for any CSS Color 4 string (backward compatible)."""
    rgba = parse_css_color(color)
    if rgba is None:
        raise ValueError(f"Unsupported color format: {color!r}")
    return _rgb_luminance(rgba[0], rgba[1], rgba[2])


def contrast_ratio(fg: str, bg: str) -> float:
    """Compute WCAG 2.2 contrast ratio with alpha compositing over background."""
    fg_c = parse_css_color(fg)
    bg_c = parse_css_color(bg)
    if fg_c is None or bg_c is None:
        raise ValueError(f"Unsupported color pair: ({fg!r}, {bg!r})")
    fg_rgb = _composite(fg_c, bg_c)
    l1 = _rgb_luminance(*fg_rgb)
    l2 = _rgb_luminance(bg_c[0], bg_c[1], bg_c[2])
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)


def apca_lc(fg: str, bg: str) -> float:
    """Advisory APCA-W3 Lc estimate (non-blocking diagnostic; WCAG 3.0 algorithm is TBD)."""
    fg_c = parse_css_color(fg)
    bg_c = parse_css_color(bg)
    if fg_c is None or bg_c is None:
        return 0.0
    fr, fg_, fb = _composite(fg_c, bg_c)
    br, bg_, bb = bg_c[0], bg_c[1], bg_c[2]

    def y_apca(r: int, g: int, b: int) -> float:
        y = 0.2126729 * ((r / 255.0) ** 2.4) + 0.7151522 * ((g / 255.0) ** 2.4) + 0.0721750 * ((b / 255.0) ** 2.4)
        return y if y >= 0.022 else y + (0.022 - y) ** 1.414

    yt = y_apca(fr, fg_, fb)
    yb = y_apca(br, bg_, bb)
    if abs(yb - yt) < 0.0005:
        return 0.0
    if yb > yt:
        sapc = (yb ** 0.56 - yt ** 0.57) * 1.14
        return 0.0 if sapc < 0.1 else round((sapc - 0.027) * 100.0, 1)
    sapc = (yb ** 0.65 - yt ** 0.62) * 1.14
    return 0.0 if sapc > -0.1 else round((sapc + 0.027) * 100.0, 1)


# ---------------------------------------------------------------------------
# 2. CSS Custom Property & Rule Extraction
# ---------------------------------------------------------------------------

def _resolve_var(val: str, tokens: dict[str, str], depth: int = 0) -> str:
    """Resolve CSS var(--name[, fallback]) with balanced-paren parsing for nested var()/rgb()/oklch()."""
    if depth > 8 or "var(" not in val:
        return val.strip()
    out: list[str] = []
    i = 0
    n = len(val)
    while i < n:
        idx = val.find("var(", i)
        if idx == -1:
            out.append(val[i:])
            break
        out.append(val[i:idx])
        j = idx + 4
        pdepth = 1
        while j < n and pdepth > 0:
            if val[j] == "(":
                pdepth += 1
            elif val[j] == ")":
                pdepth -= 1
            j += 1
        if pdepth != 0:
            out.append(val[idx:])
            break
        inner = val[idx + 4 : j - 1].strip()
        # Split on first top-level comma
        c_pos = -1
        cd = 0
        for k, ch in enumerate(inner):
            if ch == "(":
                cd += 1
            elif ch == ")":
                cd -= 1
            elif ch == "," and cd == 0:
                c_pos = k
                break
        if c_pos != -1:
            name = inner[:c_pos].strip()
            fallback = inner[c_pos + 1 :].strip()
        else:
            name, fallback = inner, ""
        if name in tokens:
            out.append(_resolve_var(tokens[name], tokens, depth + 1))
        elif fallback:
            out.append(_resolve_var(fallback, tokens, depth + 1))
        else:
            out.append(val[idx:j])
        i = j
    return "".join(out).strip()


def _parse_style_decls(block: str) -> dict[str, str]:
    decls: dict[str, str] = {}
    cleaned = re.sub(r"/\*.*?\*/", "", block, flags=re.S)
    for item in cleaned.split(";"):
        if ":" not in item:
            continue
        prop, val = item.split(":", 1)
        prop = prop.strip().lower()
        val = re.sub(r"\s*!important\s*$", "", val.strip(), flags=re.I)
        if prop and val:
            decls[prop] = val
    return decls


def _split_css_blocks(css: str) -> list[tuple[str, str]]:
    """Brace-stack CSS top-level block parser ignoring quotes inside strings like content: '}'."""
    blocks: list[tuple[str, str]] = []
    i = 0
    n = len(css)
    buf_start = 0
    while i < n:
        ch = css[i]
        if ch in ('"', "'"):
            q = ch
            i += 1
            while i < n:
                if css[i] == "\\":
                    i += 2
                    continue
                if css[i] == q:
                    i += 1
                    break
                i += 1
            continue
        if ch == "{":
            header = css[buf_start:i].strip()
            depth = 1
            body_start = i + 1
            i += 1
            while i < n and depth > 0:
                c = css[i]
                if c in ('"', "'"):
                    q = c
                    i += 1
                    while i < n:
                        if css[i] == "\\":
                            i += 2
                            continue
                        if css[i] == q:
                            i += 1
                            break
                        i += 1
                    continue
                if c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                i += 1
            body = css[body_start : i - 1].strip()
            blocks.append((header, body))
            buf_start = i
        elif ch == ";":
            buf_start = i + 1
            i += 1
        else:
            i += 1
    return blocks


def _extract_css_info(
    css_text: str,
) -> tuple[dict[str, str], list[tuple[str, dict[str, str]]], dict[str, str], list[tuple[str, dict[str, str]]], list[str]]:
    """Return (light_tokens, light_rules, dark_tokens, dark_rules, external_urls)."""
    cleaned = re.sub(r"/\*.*?\*/", "", css_text, flags=re.S)
    external_urls: list[str] = []
    for m in re.finditer(r"@import\s+(?:url\(\s*)?['\"]?(https?://[^'\"\)\s;]+)", cleaned, re.I):
        external_urls.append(m.group(1))
    for m in re.finditer(r"url\(\s*['\"]?(https?://[^'\"\)\s]+)", cleaned, re.I):
        external_urls.append(m.group(1))

    raw_light: dict[str, str] = {}
    light_rules: list[tuple[str, dict[str, str]]] = []
    raw_dark: dict[str, str] = {}
    dark_rules: list[tuple[str, dict[str, str]]] = []

    def _ingest(blocks: list[tuple[str, str]], is_dark: bool) -> None:
        for hdr, body in blocks:
            lh = hdr.lower()
            if lh.startswith("@media"):
                sub_dark = is_dark or bool(re.search(r"prefers-color-scheme\s*:\s*dark", lh))
                _ingest(_split_css_blocks(body), sub_dark)
            elif lh.startswith("@supports") or lh.startswith("@layer"):
                _ingest(_split_css_blocks(body), is_dark)
            elif lh.startswith("@"):
                continue
            else:
                decls = _parse_style_decls(body)
                if is_dark:
                    dark_rules.append((hdr, decls))
                    if ":root" in hdr or hdr.strip() in {"html", "body"}:
                        for k, v in decls.items():
                            if k.startswith("--"):
                                raw_dark[k] = v
                else:
                    light_rules.append((hdr, decls))
                    if ":root" in hdr or hdr.strip() in {"html", "body"}:
                        for k, v in decls.items():
                            if k.startswith("--"):
                                raw_light[k] = v

    _ingest(_split_css_blocks(cleaned), False)
    light_tokens = {k: _resolve_var(v, raw_light) for k, v in raw_light.items()}
    merged_dark = {**raw_light, **raw_dark}
    dark_tokens = {k: _resolve_var(v, merged_dark) for k, v in merged_dark.items()} if (raw_dark or dark_rules) else {}
    return light_tokens, light_rules, dark_tokens, dark_rules, external_urls


def _check_contrast_policy(
    fg: str,
    bg: str,
    *,
    large: bool,
    level: str,
    policy: str,
) -> tuple[bool, float, float, str]:
    """Pluggable contrast evaluator (wcag22 or wcag22+apca). Returns (ok, wcag_ratio, apca, reason)."""
    cr = contrast_ratio(fg, bg)
    lc = apca_lc(fg, bg)
    req_wcag = (4.5 if large else 7.0) if level == "aaa" else (3.0 if large else 4.5)
    if cr < req_wcag:
        return False, cr, lc, f"< {req_wcag:.1f}:1 WCAG 2.2 {level.upper()} (APCA Lc={lc})"
    if policy == "wcag22+apca":
        req_lc = 60.0 if large else 75.0
        if abs(lc) < req_lc:
            return False, cr, lc, f"WCAG {cr:.2f}:1 OK but |APCA Lc|={abs(lc):.1f} < {req_lc:.0f} (wcag22+apca policy)"
    return True, cr, lc, ""


def _parse_px_size(val: str | None, fallback: float) -> float:
    if not val:
        return fallback
    s = val.strip().lower()
    m = re.match(r"^([0-9]+(?:\.[0-9]+)?)(px|pt|rem|em)?$", s)
    if not m:
        return fallback
    num = float(m.group(1))
    unit = m.group(2) or "px"
    if unit == "pt":
        return num * (96.0 / 72.0)
    if unit in {"rem", "em"}:
        return num * fallback
    return num


def _is_large_text(font_size_px: float, font_weight: str | None) -> bool:
    bold = False
    if font_weight:
        fw = font_weight.strip().lower()
        if fw in {"bold", "bolder"}:
            bold = True
        elif fw.isdigit() and int(fw) >= 600:
            bold = True
    return font_size_px >= 24.0 or (bold and font_size_px >= 18.66)


# ---------------------------------------------------------------------------
# 3. SVG 2 Affine Transform Stack & UAX #11 Text Bounds Engine
# ---------------------------------------------------------------------------

Mat3 = tuple[float, float, float, float, float, float]  # (a, b, c, d, e, f)
IDENTITY_MAT: Mat3 = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def _mat_mul(m1: Mat3, m2: Mat3) -> Mat3:
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + c1 * b2,
        b1 * a2 + d1 * b2,
        a1 * c2 + c1 * d2,
        b1 * c2 + d1 * d2,
        a1 * e2 + c1 * f2 + e1,
        b1 * e2 + d1 * f2 + f1,
    )


def _apply_mat(m: Mat3, x: float, y: float) -> tuple[float, float]:
    a, b, c, d, e, f = m
    return (a * x + c * y + e, b * x + d * y + f)


def _parse_svg_transform(transform_str: str) -> Mat3:
    mat = IDENTITY_MAT
    for m in re.finditer(r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^)]*)\)", transform_str, re.I):
        fn = m.group(1).lower()
        nums = [float(x) for x in re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", m.group(2))]
        t = IDENTITY_MAT
        if fn == "translate" and len(nums) >= 1:
            tx = nums[0]
            ty = nums[1] if len(nums) >= 2 else 0.0
            t = (1.0, 0.0, 0.0, 1.0, tx, ty)
        elif fn == "scale" and len(nums) >= 1:
            sx = nums[0]
            sy = nums[1] if len(nums) >= 2 else sx
            t = (sx, 0.0, 0.0, sy, 0.0, 0.0)
        elif fn == "rotate" and len(nums) >= 1:
            rad = math.radians(nums[0])
            co, si = math.cos(rad), math.sin(rad)
            rot: Mat3 = (co, si, -si, co, 0.0, 0.0)
            if len(nums) >= 3:
                cx, cy = nums[1], nums[2]
                t = _mat_mul(_mat_mul((1.0, 0.0, 0.0, 1.0, cx, cy), rot), (1.0, 0.0, 0.0, 1.0, -cx, -cy))
            else:
                t = rot
        elif fn == "skewx" and len(nums) >= 1:
            t = (1.0, 0.0, math.tan(math.radians(nums[0])), 1.0, 0.0, 0.0)
        elif fn == "skewy" and len(nums) >= 1:
            t = (1.0, math.tan(math.radians(nums[0])), 0.0, 1.0, 0.0, 0.0)
        elif fn == "matrix" and len(nums) == 6:
            t = (nums[0], nums[1], nums[2], nums[3], nums[4], nums[5])
        mat = _mat_mul(mat, t)
    return mat


NARROW_CHARS = frozenset("ilIjtfr1.,:;!|()[]{}'\"` ")
WIDE_CHARS = frozenset("MWmw@%#&")


def estimate_text_width(text: str, font_size: float, font_weight: str = "", font_family: str = "") -> float:
    """Estimate rendered text width using Unicode UAX #11 East Asian Width + proportional Latin ratios."""
    if not text:
        return 0.0
    is_mono = "mono" in font_family.lower() or "courier" in font_family.lower() or "consolas" in font_family.lower()
    total = 0.0
    for ch in text:
        eaw = unicodedata.east_asian_width(ch)
        if eaw in {"W", "F"}:
            total += 0.98 * font_size
        elif is_mono:
            total += 0.60 * font_size
        elif ch in NARROW_CHARS:
            total += 0.34 * font_size
        elif ch in WIDE_CHARS:
            total += 0.80 * font_size
        elif eaw == "A":
            total += 0.72 * font_size
        else:
            total += 0.56 * font_size
    fw = font_weight.strip().lower()
    if fw in {"bold", "bolder"} or (fw.isdigit() and int(fw) >= 600):
        total *= 1.05
    return total


# ---------------------------------------------------------------------------
# 4. Unified HTML5 + Inline SVG DOM Auditor
# ---------------------------------------------------------------------------

DISALLOWED_TAGS = frozenset(
    {
        "script",
        "foreignobject",
        "iframe",
        "object",
        "embed",
        "applet",
        "base",
        "form",
        "input",
        "button",
        "textarea",
        "select",
        "animate",
        "set",
        "animatetransform",
        "animatemotion",
    }
)

URI_ATTRS = frozenset({"href", "xlink:href", "src", "action", "formaction", "poster", "data"})
SAFE_DATA_IMG_RX = re.compile(r"^data:image/(?:png|jpeg|jpg|webp|gif);base64,[A-Za-z0-9+/=\s]+$", re.I)

REDIRECT_DOMAINS = (
    "vertexaisearch.cloud.google.com/grounding-api-redirect",
    "google.com/url?",
    "www.google.com/url?",
    "bing.com/ck/a",
)

INVISIBLE_UNICODE_RX = re.compile(r"[\u200B-\u200D\u2060\u00AD\u202A-\u202E\u2066-\u2069]")
PLACEHOLDER_RX = re.compile(
    r"(?:\[\s*citation\s+needed\s*\]|\bTODO\b|\bTBD\b|__[A-Z0-9_]{3,}__)", re.I
)
PII_PATTERNS = [
    ("personal_email", re.compile(r"[A-Za-z0-9._%+-]+@(?:gmail|naver|daum|kakao|yahoo|hotmail|outlook)\.com\b", re.I)),
    ("local_user_path", re.compile(r"(?:[A-Za-z]:[/\\]{1,2}Users[/\\]{1,2}|/Users/[A-Za-z0-9._-]+/)", re.I)),
    ("uuid_leak", re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)),
]


class _Node:
    def __init__(self, tag: str, attrs: dict[str, str], line: int) -> None:
        self.tag = tag
        self.attrs = attrs
        self.line = line
        self.children: list[_Node] = []
        self.text_parts: list[str] = []


VOID_HTML_TAGS = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
)


class _ReportHTMLParser(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _Node("document", {}, 1)
        self.stack: list[_Node] = [self.root]
        self.all_ids: set[str] = set()
        self.duplicate_ids: list[tuple[str, int]] = []
        self.seen_id_lines: dict[str, int] = {}
        self.styles: list[str] = []
        self.head_children: list[tuple[str, dict[str, str], int]] = []
        self.svgs: list[_Node] = []
        self.links: list[tuple[str, int, bool]] = []  # (href, line, in_sources)
        self.data_lang_counts: dict[str, int] = {}
        self.security_errors: list[dict[str, Any]] = []
        self._in_style = False
        self._style_buf: list[str] = []
        self._in_head = False
        self._sources_depth = 0
        self._svg_depth = 0

    def _is_sources_container(self, tag: str, attrs: dict[str, str]) -> bool:
        ident = (attrs.get("id", "") + " " + attrs.get("class", "")).lower()
        return tag in {"section", "div", "ol", "ul", "footer"} and bool(
            re.search(r"\b(?:sources?|refs?|references?|bibliography)\b", ident)
        )

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        line, _ = self.getpos()
        amap = {k.lower(): (v if v is not None else "") for k, v in attrs}

        if self._in_head:
            self.head_children.append((t, amap, line))
        if t == "head":
            self._in_head = True
        if t == "style":
            self._in_style = True
            self._style_buf = []

        # Track IDs
        dom_id = amap.get("id", "").strip()
        if dom_id:
            if dom_id in self.all_ids:
                self.duplicate_ids.append((dom_id, line))
            self.all_ids.add(dom_id)
            self.seen_id_lines.setdefault(dom_id, line)

        # Track multilingual parity
        if "data-lang" in amap and amap["data-lang"].strip():
            lg = amap["data-lang"].strip().lower()
            self.data_lang_counts[lg] = self.data_lang_counts.get(lg, 0) + 1

        # Security checks: disallowed elements
        if t in DISALLOWED_TAGS:
            self.security_errors.append(
                {"category": "security", "gate": "disallowed_tag", "line": line, "message": f"Disallowed <{t}> tag"}
            )
        if t == "meta" and amap.get("http-equiv", "").strip().lower() == "refresh":
            self.security_errors.append(
                {"category": "security", "gate": "meta_refresh", "line": line, "message": "Disallowed <meta http-equiv='refresh'>"}
            )

        # Inline event handlers & dangerous/external URI attributes
        for k, v in amap.items():
            if k.startswith("on") and len(k) > 2:
                self.security_errors.append(
                    {"category": "security", "gate": "inline_handler", "line": line, "message": f"Disallowed inline handler '{k}' on <{t}>"}
                )
            if k == "srcdoc":
                self.security_errors.append(
                    {"category": "security", "gate": "srcdoc", "line": line, "message": f"Disallowed srcdoc attribute on <{t}>"}
                )
            if k in URI_ATTRS:
                decoded = html_lib.unescape(v)
                norm = re.sub(r"[\x00-\x20]+", "", decoded).lower()
                if norm.startswith(("javascript:", "vbscript:")):
                    self.security_errors.append(
                        {"category": "security", "gate": "dangerous_uri", "line": line, "message": f"Disallowed URI scheme in {k} on <{t}>"}
                    )
                elif norm.startswith("data:"):
                    if not (t in {"img", "image"} and SAFE_DATA_IMG_RX.match(decoded.strip())):
                        self.security_errors.append(
                            {"category": "security", "gate": "dangerous_data_uri", "line": line, "message": f"Disallowed data: URI in {k} on <{t}>"}
                        )
                elif norm.startswith(("http://", "https://", "//")):
                    if t in {"link", "img", "image", "use"}:
                        self.security_errors.append(
                            {
                                "category": "security",
                                "gate": "external_resource",
                                "line": line,
                                "message": f"External resource leakage on <{t} {k}='{v[:80]}'> breaks offline self-containment",
                            }
                        )
            if k == "style" and re.search(r"(?:expression\s*\(|-moz-binding|behavior\s*:)", v, re.I):
                self.security_errors.append(
                    {"category": "security", "gate": "unsafe_inline_css", "line": line, "message": f"Disallowed legacy CSS expression on <{t}>"}
                )

        in_sources = self._sources_depth > 0 or self._is_sources_container(t, amap)
        if t == "a" and "href" in amap:
            self.links.append((amap["href"], line, in_sources))

        node = _Node(t, amap, line)
        self.stack[-1].children.append(node)
        if t == "svg":
            if self._svg_depth == 0:
                self.svgs.append(node)
            self._svg_depth += 1

        if t not in VOID_HTML_TAGS:
            self.stack.append(node)
            if self._is_sources_container(t, amap):
                self._sources_depth += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        t = tag.lower()
        if t not in VOID_HTML_TAGS and len(self.stack) > 1 and self.stack[-1].tag == t:
            self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        if self._in_style:
            self._style_buf.append(data)
        self.stack[-1].text_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "head":
            self._in_head = False
        if t == "style" and self._in_style:
            self.styles.append("".join(self._style_buf))
            self._in_style = False
        if t == "svg" and self._svg_depth > 0:
            self._svg_depth -= 1
        for idx in range(len(self.stack) - 1, 0, -1):
            if self.stack[idx].tag == t:
                if self._sources_depth > 0 and self._is_sources_container(t, self.stack[idx].attrs):
                    self._sources_depth -= 1
                del self.stack[idx:]
                break


def _node_style_prop(node: _Node, prop: str, tokens: dict[str, str], css_rules: list[tuple[str, dict[str, str]]]) -> str | None:
    # 1. Inline style takes highest precedence
    if "style" in node.attrs:
        decls = _parse_style_decls(node.attrs["style"])
        if prop in decls:
            return _resolve_var(decls[prop], tokens)
    # 2. Direct SVG presentation attribute
    if prop in node.attrs:
        return _resolve_var(node.attrs[prop], tokens)
    # 3. Simple CSS class/tag rules
    classes = set(node.attrs.get("class", "").split())
    matched_val: str | None = None
    for sel, decls in css_rules:
        if prop not in decls:
            continue
        for part in sel.split(","):
            s = part.strip()
            if s == node.tag or s == f"svg {node.tag}" or any(s == f".{c}" or s.endswith(f".{c}") for c in classes):
                matched_val = _resolve_var(decls[prop], tokens)
    return matched_val


def _parse_svg_coord(raw: str | None, *, default: float, origin: float, span: float, font_size: float = 14.0) -> float:
    """Parse SVG coordinate supporting plain numbers, px/pt/em/rem, and % of viewBox span."""
    if not raw or not raw.strip():
        return default
    tok = re.split(r"[\s,]+", raw.strip())[0]
    if not tok:
        return default
    s = tok.lower()
    try:
        if s.endswith("%"):
            return origin + (float(s[:-1]) / 100.0) * span
        if s.endswith("px"):
            return float(s[:-2])
        if s.endswith("pt"):
            return float(s[:-2]) * (96.0 / 72.0)
        if s.endswith("rem"):
            return float(s[:-3]) * 16.0
        if s.endswith("em"):
            return float(s[:-2]) * font_size
        return float(s)
    except ValueError:
        return default


def _extract_bg_color_token(bg_raw: str) -> str:
    """Extract a CSS color token from background shorthand (supports #hex, rgb/hsl/oklab/oklch, named)."""
    s = bg_raw.strip()
    if parse_css_color(s) is not None:
        return s
    m = re.search(r"(?:rgba?|hsla?|oklab|oklch)\([^)]+\)", s, re.I)
    if m and parse_css_color(m.group(0)) is not None:
        return m.group(0)
    for tok in s.split():
        if parse_css_color(tok) is not None:
            return tok
    return s


def _audit_svg(
    svg_node: _Node,
    idx: int,
    tokens: dict[str, str],
    css_rules: list[tuple[str, dict[str, str]]],
    paper_bg: str,
    level: str,
    check_overlaps: bool,
    contrast_policy: str = "wcag22",
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    vb = svg_node.attrs.get("viewbox", "").strip()
    if not vb:
        errors.append({"category": "svg", "gate": "svg_viewbox_missing", "line": svg_node.line, "message": f"SVG{idx}: missing viewBox attribute"})
        return errors, warnings
    vb_parts = [p for p in re.split(r"[\s,]+", vb) if p]
    if len(vb_parts) != 4:
        errors.append({"category": "svg", "gate": "svg_viewbox_invalid", "line": svg_node.line, "message": f"SVG{idx}: malformed viewBox '{vb}'"})
        return errors, warnings
    try:
        min_x, min_y, w, h = map(float, vb_parts)
    except ValueError:
        errors.append({"category": "svg", "gate": "svg_viewbox_invalid", "line": svg_node.line, "message": f"SVG{idx}: non-numeric viewBox '{vb}'"})
        return errors, warnings
    if w <= 0 or h <= 0:
        errors.append({"category": "svg", "gate": "svg_viewbox_invalid", "line": svg_node.line, "message": f"SVG{idx}: non-positive viewBox dimensions {w}x{h}"})
        return errors, warnings

    # Detect explicit full-canvas background rect inside SVG
    svg_bg = paper_bg
    for ch in svg_node.children:
        if ch.tag == "rect":
            rw = ch.attrs.get("width", "")
            rh = ch.attrs.get("height", "")
            fill = _node_style_prop(ch, "fill", tokens, css_rules)
            if fill and parse_css_color(fill) and (rw in {"100%", str(int(w)), str(w)} or rh in {"100%", str(int(h)), str(h)}):
                svg_bg = fill
                break

    # Collect rects for local background lookup (e.g. badge/box behind text)
    bg_rects: list[tuple[float, float, float, float, str]] = []
    text_boxes: list[tuple[float, float, float, float, str, int]] = []

    def walk(
        node: _Node,
        ctm: Mat3,
        inh_fs: float,
        inh_fw: str,
        inh_ff: str,
        inh_anchor: str,
        inh_base: str,
        inh_fill: str | None,
    ) -> None:
        if node.tag == "defs":
            return
        local_t = _parse_svg_transform(node.attrs.get("transform", ""))
        cur_ctm = _mat_mul(ctm, local_t)
        fs_prop = _node_style_prop(node, "font-size", tokens, css_rules)
        cur_fs = _parse_px_size(fs_prop, inh_fs)
        cur_fw = _node_style_prop(node, "font-weight", tokens, css_rules) or inh_fw
        cur_ff = _node_style_prop(node, "font-family", tokens, css_rules) or inh_ff
        cur_anchor = (_node_style_prop(node, "text-anchor", tokens, css_rules) or inh_anchor).lower()
        cur_base = (_node_style_prop(node, "dominant-baseline", tokens, css_rules) or inh_base).lower()
        cur_fill = _node_style_prop(node, "fill", tokens, css_rules) or inh_fill

        if node.tag == "rect":
            fill_c = cur_fill
            if fill_c and parse_css_color(fill_c) and parse_css_color(fill_c)[3] >= 0.8:  # type: ignore[index]
                try:
                    rx = float(node.attrs.get("x", 0))
                    ry = float(node.attrs.get("y", 0))
                    rw = float(node.attrs.get("width", 0))
                    rh = float(node.attrs.get("height", 0))
                    if rw > 0 and rh > 0:
                        p1 = _apply_mat(cur_ctm, rx, ry)
                        p2 = _apply_mat(cur_ctm, rx + rw, ry + rh)
                        bg_rects.append((min(p1[0], p2[0]), min(p1[1], p2[1]), max(p1[0], p2[0]), max(p1[1], p2[1]), fill_c))
                except ValueError:
                    pass

        if node.tag == "text":
            base_x = _parse_svg_coord(node.attrs.get("x"), default=0.0, origin=min_x, span=w, font_size=cur_fs)
            base_y = _parse_svg_coord(node.attrs.get("y"), default=0.0, origin=min_y, span=h, font_size=cur_fs)

            # Build per-line chunks from direct text and <tspan> children
            chunks: list[tuple[str, float, float, float, str, str, str, str | None]] = []
            direct_txt = "".join(node.text_parts).strip()
            if direct_txt:
                chunks.append((direct_txt, base_x, base_y, cur_fs, cur_fw, cur_anchor, cur_base, cur_fill))

            cur_tx, cur_ty = base_x, base_y
            for child in node.children:
                if child.tag != "tspan":
                    continue
                t_fs = _parse_px_size(_node_style_prop(child, "font-size", tokens, css_rules), cur_fs)
                t_fw = _node_style_prop(child, "font-weight", tokens, css_rules) or cur_fw
                t_anchor = (_node_style_prop(child, "text-anchor", tokens, css_rules) or cur_anchor).lower()
                t_base = (_node_style_prop(child, "dominant-baseline", tokens, css_rules) or cur_base).lower()
                t_fill = _node_style_prop(child, "fill", tokens, css_rules) or cur_fill
                if "x" in child.attrs and child.attrs["x"].strip():
                    cur_tx = _parse_svg_coord(child.attrs["x"], default=cur_tx, origin=min_x, span=w, font_size=t_fs)
                if "y" in child.attrs and child.attrs["y"].strip():
                    cur_ty = _parse_svg_coord(child.attrs["y"], default=cur_ty, origin=min_y, span=h, font_size=t_fs)
                if "dx" in child.attrs and child.attrs["dx"].strip():
                    cur_tx += _parse_px_size(child.attrs["dx"], t_fs)
                if "dy" in child.attrs and child.attrs["dy"].strip():
                    cur_ty += _parse_px_size(child.attrs["dy"], t_fs)
                ctext = "".join(child.text_parts).strip()
                if ctext:
                    chunks.append((ctext, cur_tx, cur_ty, t_fs, t_fw, t_anchor, t_base, t_fill))

            for txt, tx, ty, t_fs, t_fw, t_anchor, t_base, t_fill in chunks:
                est_w = estimate_text_width(txt, t_fs, t_fw, cur_ff)
                if t_anchor == "middle":
                    x0, x1 = tx - est_w / 2.0, tx + est_w / 2.0
                elif t_anchor == "end":
                    x0, x1 = tx - est_w, tx
                else:
                    x0, x1 = tx, tx + est_w

                if t_base in {"middle", "central"}:
                    y0, y1 = ty - 0.52 * t_fs, ty + 0.52 * t_fs
                elif t_base in {"hanging", "text-before-edge"}:
                    y0, y1 = ty, ty + 1.05 * t_fs
                else:
                    y0, y1 = ty - 0.85 * t_fs, ty + 0.25 * t_fs

                corners = [
                    _apply_mat(cur_ctm, x0, y0),
                    _apply_mat(cur_ctm, x1, y0),
                    _apply_mat(cur_ctm, x0, y1),
                    _apply_mat(cur_ctm, x1, y1),
                ]
                bx0 = min(p[0] for p in corners)
                bx1 = max(p[0] for p in corners)
                by0 = min(p[1] for p in corners)
                by1 = max(p[1] for p in corners)

                # Bounds check with 2px subpixel grace
                tol = 2.0
                if bx0 < min_x - tol or bx1 > min_x + w + tol:
                    errors.append(
                        {
                            "category": "svg",
                            "gate": "svg_horizontal_clip",
                            "line": node.line,
                            "message": (
                                f"SVG{idx} horizontal clip: '{txt}' "
                                f"(box x=[{bx0:.1f}, {bx1:.1f}] outside viewBox [{min_x:.1f}, {min_x + w:.1f}], fs={t_fs:.1f}px)"
                            ),
                        }
                    )
                if by0 < min_y - tol or by1 > min_y + h + tol:
                    errors.append(
                        {
                            "category": "svg",
                            "gate": "svg_vertical_clip",
                            "line": node.line,
                            "message": (
                                f"SVG{idx} vertical clip: '{txt}' "
                                f"(box y=[{by0:.1f}, {by1:.1f}] outside viewBox [{min_y:.1f}, {min_y + h:.1f}], fs={t_fs:.1f}px)"
                            ),
                        }
                    )
                text_boxes.append((bx0, by0, bx1, by1, txt, node.line))

                # SVG text WCAG contrast check against enclosing rect or svg_bg
                if t_fill and parse_css_color(t_fill):
                    cx, cy = (bx0 + bx1) / 2.0, (by0 + by1) / 2.0
                    local_bg = svg_bg
                    # Last painted enclosing rect wins
                    for rx0, ry0, rx1, ry1, rfill in bg_rects:
                        if rx0 <= cx <= rx1 and ry0 <= cy <= ry1:
                            local_bg = rfill
                    try:
                        large = _is_large_text(t_fs, t_fw)
                        ok, cr, lc, reason = _check_contrast_policy(
                            t_fill, local_bg, large=large, level=level, policy=contrast_policy
                        )
                        if not ok:
                            svg_gate = f"svg_wcag_{level}" if contrast_policy == "wcag22" else f"svg_{contrast_policy}_{level}"
                            errors.append(
                                {
                                    "category": "contrast",
                                    "gate": svg_gate,
                                    "line": node.line,
                                    "message": (
                                        f"SVG{idx} text '{txt[:40]}' fill {t_fill} on {local_bg} = {cr:.2f}:1 ({reason})"
                                    ),
                                }
                            )
                    except ValueError:
                        pass
            return

        for child in node.children:
            walk(child, cur_ctm, cur_fs, cur_fw, cur_ff, cur_anchor, cur_base, cur_fill)

    walk(svg_node, IDENTITY_MAT, 14.0, "", "", "start", "auto", None)

    # Pairwise text-label overlap check (requires >4px overlap in both axes)
    if check_overlaps and len(text_boxes) > 1:
        for i in range(len(text_boxes)):
            ax0, ay0, ax1, ay1, atxt, aline = text_boxes[i]
            for j in range(i + 1, len(text_boxes)):
                bx0, by0, bx1, by1, btxt, _ = text_boxes[j]
                ox = min(ax1, bx1) - max(ax0, bx0)
                oy = min(ay1, by1) - max(ay0, by0)
                if ox > 4.0 and oy > 4.0:
                    warnings.append(
                        {
                            "category": "svg",
                            "gate": "svg_text_overlap",
                            "line": aline,
                            "message": f"SVG{idx} potential text overlap ({ox:.1f}x{oy:.1f}px): '{atxt[:30]}' vs '{btxt[:30]}'",
                        }
                    )

    return errors, warnings


def _extract_visible_prose(node: _Node, out: list[str]) -> None:
    if node.tag in {"style", "script", "svg", "code", "pre"}:
        return
    out.extend(node.text_parts)
    for ch in node.children:
        _extract_visible_prose(ch, out)


def audit_html_file(
    path: str,
    *,
    level: str = "aaa",
    contrast_policy: str = "wcag22",
    require_csp: bool = False,
    check_links: bool = True,
    check_overlaps: bool = True,
    browser_bbox: bool = False,
    no_pii: bool = False,
) -> dict[str, Any]:
    """Run all HTML/CSS4/WCAG2.2(+APCA)/SVG2/link/hygiene checks and return a structured report."""
    p = pathlib.Path(path)
    raw = p.read_text(encoding="utf-8")
    parser = _ReportHTMLParser()
    parser.feed(raw)
    parser.close()

    errors: list[dict[str, Any]] = list(parser.security_errors)
    warnings: list[dict[str, Any]] = []
    skipped_tools: list[str] = []

    # 1. Duplicate DOM IDs
    for dom_id, line in parser.duplicate_ids:
        errors.append(
            {"category": "links", "gate": "duplicate_dom_id", "line": line, "message": f"Duplicate id='{dom_id}'"}
        )

    # 2. CSS parsing (light + @media prefers-color-scheme: dark) & external CSS resource leakage
    all_css = "\n".join(parser.styles)
    tokens, css_rules, dark_tokens, dark_rules, ext_css_urls = _extract_css_info(all_css)
    for ext_u in ext_css_urls:
        errors.append(
            {
                "category": "security",
                "gate": "external_css_resource",
                "line": 1,
                "message": f"External CSS resource URL breaks offline self-containment: {ext_u[:90]}",
            }
        )

    # 3. <meta http-equiv="Content-Security-Policy"> verification (W3C CSP3 §3.3)
    csp_entries = [
        (idx, amap, ln)
        for idx, (tag, amap, ln) in enumerate(parser.head_children)
        if tag == "meta" and amap.get("http-equiv", "").strip().lower() == "content-security-policy"
    ]
    if not csp_entries:
        msg = "Missing <meta http-equiv='Content-Security-Policy'> in <head> (recommended for self-contained zero-JS reports)"
        if require_csp:
            errors.append({"category": "security", "gate": "missing_csp_meta", "line": 1, "message": msg})
        else:
            warnings.append({"category": "security", "gate": "missing_csp_meta", "line": 1, "message": msg})
    else:
        idx_csp, csp_attrs, csp_line = csp_entries[0]
        csp_val = csp_attrs.get("content", "")
        for bad_dir in ("report-uri", "frame-ancestors", "sandbox"):
            if re.search(rf"\b{bad_dir}\b", csp_val, re.I):
                warnings.append(
                    {
                        "category": "security",
                        "gate": "csp_meta_unsupported_directive",
                        "line": csp_line,
                        "message": f"CSP directive '{bad_dir}' is ignored inside <meta> per W3C CSP3 §3.3",
                    }
                )
        prior_non_meta = [t for t, a, _ in parser.head_children[:idx_csp] if not (t == "meta" and ("charset" in a or "viewport" in a.get("name", "")))]
        if prior_non_meta:
            warnings.append(
                {
                    "category": "security",
                    "gate": "csp_meta_position",
                    "line": csp_line,
                    "message": "Place <meta http-equiv='Content-Security-Policy'> at the top of <head> (after charset/viewport)",
                }
            )

    # 4. WCAG 2.2 (+ optional APCA) Contrast Check across light & @media dark themes
    checked_pairs: list[dict[str, Any]] = []
    min_ratio: float | None = None
    themes_checked: list[str] = []
    text_tok_rx = re.compile(r"^--(?:ink|text|fg|body-text|muted|subtle|caption|accent|link|heading|primary-text)", re.I)

    def _infer_bg(t_map: dict[str, str], r_list: list[tuple[str, dict[str, str]]], default_bg: str) -> str:
        for bg_key in ("--paper", "--bg", "--background", "--page-bg", "--surface"):
            if bg_key in t_map and parse_css_color(t_map[bg_key]):
                return t_map[bg_key]
        for sel, decls in r_list:
            if sel.strip() in {"body", "html"}:
                bg_v = _resolve_var(decls.get("background-color", decls.get("background", "")), t_map)
                if bg_v and parse_css_color(bg_v):
                    return bg_v
        return default_bg

    def _audit_theme(theme_name: str, t_map: dict[str, str], r_list: list[tuple[str, dict[str, str]]], default_bg: str) -> str:
        nonlocal min_ratio
        themes_checked.append(theme_name)
        bg = _infer_bg(t_map, r_list, default_bg)
        for tk, tv in t_map.items():
            if not text_tok_rx.search(tk):
                continue
            if any(skip in tk.lower() for skip in ("bg", "surface", "border", "line", "grid", "fill", "tint", "soft", "muted-bg")):
                continue
            if parse_css_color(tv):
                ok, cr, lc, reason = _check_contrast_policy(tv, bg, large=False, level=level, policy=contrast_policy)
                checked_pairs.append({"theme": theme_name, "pair": f"{tk} vs {bg}", "ratio": round(cr, 2), "apca_lc": lc})
                min_ratio = cr if min_ratio is None else min(min_ratio, cr)
                if not ok:
                    errors.append(
                        {
                            "category": "contrast",
                            "gate": f"css_token_{theme_name}_{contrast_policy}",
                            "line": 1,
                            "message": f"[{theme_name}] CSS token {tk} ({tv}) vs {bg} = {cr:.2f}:1 ({reason})",
                        }
                    )
        for sel, decls in r_list:
            fg_raw = _resolve_var(decls.get("color", ""), t_map)
            bg_raw = _resolve_var(decls.get("background-color", decls.get("background", "")), t_map)
            if not (fg_raw and bg_raw):
                continue
            bg_tok = _extract_bg_color_token(bg_raw)
            fg_c = parse_css_color(fg_raw)
            bg_c = parse_css_color(bg_tok)
            if fg_c and bg_c and bg_c[3] >= 0.8:
                fs = _parse_px_size(_resolve_var(decls.get("font-size", ""), t_map), 16.0)
                fw = _resolve_var(decls.get("font-weight", ""), t_map)
                ok, cr, lc, reason = _check_contrast_policy(
                    fg_raw, bg_tok, large=_is_large_text(fs, fw), level=level, policy=contrast_policy
                )
                checked_pairs.append({"theme": theme_name, "pair": f"{sel}: {fg_raw} on {bg_tok}", "ratio": round(cr, 2), "apca_lc": lc})
                min_ratio = cr if min_ratio is None else min(min_ratio, cr)
                if not ok:
                    errors.append(
                        {
                            "category": "contrast",
                            "gate": f"css_rule_{theme_name}_{contrast_policy}",
                            "line": 1,
                            "message": f"[{theme_name}] CSS rule '{sel}' ({fg_raw} on {bg_tok}) = {cr:.2f}:1 ({reason})",
                        }
                    )
        return bg

    paper_bg = _audit_theme("light", tokens, css_rules, "#FFFFFF")
    if dark_tokens or dark_rules:
        _audit_theme("dark", dark_tokens or tokens, dark_rules, "#0F172A")

    # 5. SVG 2 Bounds, Contrast & Overlap Checks (+ optional live browser DOM getBBox probe)
    for idx, svg_node in enumerate(parser.svgs, 1):
        s_err, s_warn = _audit_svg(
            svg_node, idx, tokens, css_rules, paper_bg, level, check_overlaps, contrast_policy=contrast_policy
        )
        errors.extend(s_err)
        warnings.extend(s_warn)

    browser_bbox_status = "disabled"
    if browser_bbox and parser.svgs:
        here = str(pathlib.Path(__file__).resolve().parent)
        if here not in sys.path:
            sys.path.insert(0, here)
        import browser_bbox_probe as _bbp

        b_res = _bbp.probe_html_svg_bbox(str(p))
        browser_bbox_status = b_res.get("status", "ERROR")
        if browser_bbox_status == "SKIPPED":
            skipped_tools.append(b_res.get("skipped_tool", "chromium/msedge"))
        else:
            errors.extend(b_res.get("errors", []))
            warnings.extend(b_res.get("warnings", []))

    # 6. Link, Anchor, Redirect & Unencoded DOI Integrity
    if check_links:
        body_ext_urls: dict[str, int] = {}
        source_ext_urls: set[str] = set()
        cited_anchors: set[str] = set()
        for href, ln, in_sources in parser.links:
            h = href.strip()
            if not h:
                continue
            if h.startswith("#"):
                target_id = h[1:]
                cited_anchors.add(target_id)
                if target_id and target_id not in parser.all_ids:
                    errors.append(
                        {"category": "links", "gate": "broken_internal_anchor", "line": ln, "message": f"Broken internal anchor href='{h}'"}
                    )
                continue
            if any(rd in h.lower() for rd in REDIRECT_DOMAINS):
                errors.append(
                    {
                        "category": "links",
                        "gate": "search_redirect_url",
                        "line": ln,
                        "message": f"Unresolved search-proxy redirect URL leaked: {h[:90]}",
                    }
                )
            if re.search(r"[\s<>\"']", h):
                errors.append(
                    {
                        "category": "links",
                        "gate": "unencoded_url_chars",
                        "line": ln,
                        "message": f"Unencoded whitespace/angle-bracket/quote in URL (percent-encode e.g. %3C/%3E): {h[:90]}",
                    }
                )
            if h.startswith(("http://", "https://")):
                norm_u = h.rstrip("/")
                if in_sources:
                    source_ext_urls.add(norm_u)
                else:
                    body_ext_urls.setdefault(norm_u, ln)

        # If a Sources section exists with external URLs, verify body URLs appear in Sources
        if source_ext_urls:
            for u, ln in body_ext_urls.items():
                if u not in source_ext_urls:
                    warnings.append(
                        {
                            "category": "links",
                            "gate": "body_url_missing_from_sources",
                            "line": ln,
                            "message": f"Body external URL not listed in Sources/References section: {u[:90]}",
                        }
                    )
        # Check orphan #src-N / #ref-N items
        src_ids = sorted(i for i in parser.all_ids if re.fullmatch(r"(?:src|ref|source)-?\d+", i, re.I))
        for sid in src_ids:
            if sid not in cited_anchors:
                warnings.append(
                    {
                        "category": "links",
                        "gate": "orphan_source_id",
                        "line": parser.seen_id_lines.get(sid, 1),
                        "message": f"Source anchor '#{sid}' is never cited in the body",
                    }
                )

    # 7. Multilingual [data-lang] count parity (if used)
    if len(parser.data_lang_counts) > 1 and len(set(parser.data_lang_counts.values())) > 1:
        warnings.append(
            {
                "category": "links",
                "gate": "multilingual_parity",
                "line": 1,
                "message": f"Unequal [data-lang] block counts: {parser.data_lang_counts}",
            }
        )

    # 8. Invisible Unicode, stray escaped markdown, placeholders & optional PII
    for m in INVISIBLE_UNICODE_RX.finditer(raw):
        ln = raw.count("\n", 0, m.start()) + 1
        errors.append(
            {
                "category": "links",
                "gate": "invisible_unicode",
                "line": ln,
                "message": f"Invisible Unicode artifact U+{ord(m.group(0)):04X} detected",
            }
        )
    if "\ufeff" in raw[1:]:
        errors.append({"category": "links", "gate": "midfile_bom", "line": 1, "message": "Mid-file U+FEFF BOM detected"})

    prose_chunks: list[str] = []
    _extract_visible_prose(parser.root, prose_chunks)
    prose = "\n".join(prose_chunks)
    for m in PLACEHOLDER_RX.finditer(prose):
        errors.append(
            {"category": "links", "gate": "unresolved_placeholder", "line": 1, "message": f"Unresolved placeholder in prose: {m.group(0)!r}"}
        )
    if r"\$" in prose:
        warnings.append(
            {"category": "links", "gate": "escaped_markdown_dollar", "line": 1, "message": "Raw '\\$' markdown escape leaked into HTML prose"}
        )

    if no_pii:
        for label, rx in PII_PATTERNS:
            for m in rx.finditer(raw):
                ln = raw.count("\n", 0, m.start()) + 1
                errors.append(
                    {"category": "links", "gate": f"pii_{label}", "line": ln, "message": f"Potential PII leak ({label}): {m.group(0)[:60]!r}"}
                )

    cats = {e["category"] for e in errors}
    if not errors:
        exit_code = 0
    elif "security" in cats:
        exit_code = 1
    elif "contrast" in cats or "svg" in cats:
        exit_code = 2
    else:
        exit_code = 3

    return {
        "file": str(p),
        "status": "PASS" if exit_code == 0 else "FAIL",
        "exit_code": exit_code,
        "wcag_level": level.upper(),
        "contrast_policy": contrast_policy,
        "themes_checked": themes_checked,
        "svg_count": len(parser.svgs),
        "browser_bbox": browser_bbox_status,
        "checked_contrast_pairs": len(checked_pairs),
        "min_contrast_ratio": round(min_ratio, 2) if min_ratio is not None else None,
        "skipped_tools": sorted(set(skipped_tools)),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def verify_html(path: str, *, level: str = "aaa", raise_on_error: bool = True) -> dict[str, Any]:
    """Backward-compatible entry point; raises AssertionError on failure when raise_on_error=True."""
    report = audit_html_file(path, level=level)
    if report["errors"] and raise_on_error:
        summary = "; ".join(f"[{e['gate']}] {e['message']}" for e in report["errors"][:5])
        raise AssertionError(summary)
    if raise_on_error:
        cr_note = f", min contrast {report['min_contrast_ratio']}:1" if report["min_contrast_ratio"] else ""
        print(
            f"[PASS] {path}: Static security, {report['svg_count']} SVG(s), "
            f"WCAG {report['wcag_level']}{cr_note}, links & hygiene verified."
        )
    return report


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description=(
            "Static HTML, WCAG 2.2 (+ pluggable APCA policy), CSS4 light/dark @media tokens, "
            "SVG 2 CTM/UAX#11 (+ optional --browser-bbox), CSP3, link/anchor/redirect, and hygiene gate verifier. "
            "Exit codes: 0=pass, 1=security/CSP, 2=contrast/SVG, 3=links/hygiene/PII, 4=missing file."
        )
    )
    p.add_argument("files", nargs="+", help="HTML report file(s) to verify.")
    p.add_argument("--level", choices=["aaa", "aa"], default="aaa", help="WCAG 2.2 conformance target (default: aaa).")
    p.add_argument(
        "--contrast-policy",
        choices=["wcag22", "wcag22+apca"],
        default="wcag22",
        help="Contrast policy: normative wcag22 (default) or wcag22+apca (adds APCA |Lc| >= 75/60 floor).",
    )
    p.add_argument("--require-csp", action="store_true", help="Fail if <meta http-equiv='Content-Security-Policy'> is absent.")
    p.add_argument("--browser-bbox", action="store_true", help="Also verify live rendered SVG getBBox()+getCTM() via offline headless Chromium/Edge.")
    p.add_argument("--no-link-check", action="store_true", help="Skip internal anchor / redirect / DOI encoding checks.")
    p.add_argument("--no-overlap-check", action="store_true", help="Skip pairwise SVG text overlap warnings.")
    p.add_argument("--no-pii", action="store_true", help="Fail on personal emails, local user paths, or UUIDs.")
    p.add_argument("--json", action="store_true", help="Emit structured JSON report to stdout.")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    reports: list[dict[str, Any]] = []
    worst_rc = 0
    def _rc_rank(code: int) -> int:
        return {0: 0, 3: 1, 2: 2, 1: 3, 4: 4}.get(code, 4)

    for f in args.files:
        fp = pathlib.Path(f)
        if not fp.exists():
            reports.append({"file": f, "status": "ERROR", "exit_code": 4, "errors": [{"gate": "file_exists", "message": "File not found"}]})
            if _rc_rank(4) > _rc_rank(worst_rc):
                worst_rc = 4
            continue
        rep = audit_html_file(
            str(fp),
            level=args.level,
            contrast_policy=args.contrast_policy,
            require_csp=args.require_csp,
            check_links=not args.no_link_check,
            check_overlaps=not args.no_overlap_check,
            browser_bbox=args.browser_bbox,
            no_pii=args.no_pii,
        )
        reports.append(rep)
        if _rc_rank(rep["exit_code"]) > _rc_rank(worst_rc):
            worst_rc = rep["exit_code"]

    if args.json:
        print(json.dumps({"status": "PASS" if worst_rc == 0 else "FAIL", "exit_code": worst_rc, "reports": reports}, indent=2, ensure_ascii=False))
    else:
        for rep in reports:
            for w in rep.get("warnings", []):
                print(f"[WARN][{w['gate']}] {rep['file']}:L{w.get('line', 1)} {w['message']}", file=sys.stderr)
            for e in rep.get("errors", []):
                print(f"[FAIL][{e['gate']}] {rep['file']}:L{e.get('line', 1)} {e['message']}", file=sys.stderr)
            if rep["exit_code"] == 0:
                cr_note = f", min WCAG ratio {rep['min_contrast_ratio']}:1" if rep.get("min_contrast_ratio") else ""
                print(
                    f"[PASS] {rep['file']}: Static security, {rep['svg_count']} SVG(s), "
                    f"WCAG {rep['wcag_level']}{cr_note}, links & hygiene verified ({rep['warning_count']} warning(s))."
                )
    return worst_rc


if __name__ == "__main__":
    raise SystemExit(main())
