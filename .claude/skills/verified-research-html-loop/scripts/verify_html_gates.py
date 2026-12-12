#!/usr/bin/env python3
"""Comprehensive static HTML, WCAG 2.2 (+ advisory APCA), CSS4 color, SVG 2 CTM/UAX#11,
link/citation grounding, CSP3, and hygiene verifier for verified-research-html-loop.

Zero-dependency Python 3.10+ stdlib implementation.
Browser-equivalent where it matters for the verdict: SVG/MathML foreign content (start and end tags, WHATWG HTML
13.2.6.5), end tags in the "in body" insertion mode (scopes, special elements, the adoption agency algorithm) and the
CSS cascade for SVG text (`!important`, style attribute, rules by specificity, then SVG presentation attributes;
media queries per theme; invalid selectors and values dropped). Not modelled: the other insertion modes (in table,
in select, after body), end tags implied by start tags, `@layer` order and `@container`/`@scope` (see
`_close_element` and `_node_style_candidates`).
Preserves backward-compatible Python API (`rel_luminance`, `contrast_ratio`, `verify_html`).

Exit codes:
  0  All gates passed
  1  Static security, CSP, or self-containment failure
  2  WCAG 2.2 contrast or SVG 2 layout/bounds/overlap failure
  3  Link/anchor/redirect/DOI, invisible-Unicode, placeholder, or PII failure
  4  Invalid CLI usage, file not found, or file not decodable as UTF-8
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
    # sRGB threshold 0.04045 (WCAG 2.2 'relative luminance' note; pre-May-2021 text used 0.03928, no practical effect)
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


def _opaque_bg(bg_c: tuple[int, int, int, float], backdrop: str) -> tuple[int, int, int, float]:
    """A translucent background shows the backdrop (the page) through it: composite it over the backdrop."""
    if bg_c[3] >= 0.999:
        return bg_c
    under = parse_css_color(backdrop) or (255, 255, 255, 1.0)
    if under[3] < 0.999:
        under = (*_composite(under, (255, 255, 255, 1.0)), 1.0)
    return (*_composite(bg_c, under), 1.0)


def flatten_color(color: str, backdrop: str = "#FFFFFF") -> str:
    """Return color as an opaque #RRGGBB after compositing it over backdrop (unchanged if unparseable)."""
    c = parse_css_color(color)
    if c is None or c[3] >= 0.999:
        return color
    r, g, b, _ = _opaque_bg(c, backdrop)
    return f"#{r:02X}{g:02X}{b:02X}"


def contrast_ratio(fg: str, bg: str, backdrop: str = "#FFFFFF") -> float:
    """Compute WCAG 2.2 contrast ratio with alpha compositing.

    A translucent background is first composited over backdrop (default: a white canvas), then the
    foreground is composited over the result."""
    fg_c = parse_css_color(fg)
    bg_c = parse_css_color(bg)
    if fg_c is None or bg_c is None:
        raise ValueError(f"Unsupported color pair: ({fg!r}, {bg!r})")
    bg_c = _opaque_bg(bg_c, backdrop)
    fg_rgb = _composite(fg_c, bg_c)
    l1 = _rgb_luminance(*fg_rgb)
    l2 = _rgb_luminance(bg_c[0], bg_c[1], bg_c[2])
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)


def apca_lc(fg: str, bg: str, backdrop: str = "#FFFFFF") -> float:
    """Advisory APCA-W3 Lc estimate (non-blocking diagnostic; WCAG 3.0 algorithm is TBD)."""
    fg_c = parse_css_color(fg)
    bg_c = parse_css_color(bg)
    if fg_c is None or bg_c is None:
        return 0.0
    bg_c = _opaque_bg(bg_c, backdrop)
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


# `!important` is kept beside the value under this key prefix ("!important:fill" -> "1"). A parsed property name
# never contains ":", so the key cannot clash with a real property, and readers that look up "fill" or "color"
# get the plain value as before.
IMPORTANT_KEY_PREFIX = "!important:"
_IMPORTANT_RX = re.compile(r"\s*!\s*important\s*$", re.I)


def _is_important(decls: dict[str, str], prop: str) -> bool:
    return (IMPORTANT_KEY_PREFIX + prop) in decls


def _parse_style_decls(block: str) -> dict[str, str]:
    """Declarations of one block or style attribute: {property: value}, plus an importance marker per
    `!important` property (see IMPORTANT_KEY_PREFIX). Within the block an important declaration beats a later
    normal one for the same property, as in CSS."""
    decls: dict[str, str] = {}
    cleaned = re.sub(r"/\*.*?\*/", "", block, flags=re.S)
    for item in cleaned.split(";"):
        if ":" not in item:
            continue
        prop, val = item.split(":", 1)
        prop = prop.strip().lower()
        val = val.strip()
        important = bool(_IMPORTANT_RX.search(val))
        val = _IMPORTANT_RX.sub("", val)
        if not (prop and val):
            continue
        if _is_important(decls, prop) and not important:
            continue
        decls[prop] = val
        if important:
            decls[IMPORTANT_KEY_PREFIX + prop] = "1"
    return decls


CSS_WIDE_KEYWORDS = frozenset({"inherit", "initial", "unset", "revert", "revert-layer"})
_CSS_NAMED_COLOR_NAMES = frozenset(
    "aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet brown burlywood "
    "cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan darkblue darkcyan darkgoldenrod "
    "darkgray darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid darkred darksalmon "
    "darkseagreen darkslateblue darkslategray darkslategrey darkturquoise darkviolet deeppink deepskyblue dimgray "
    "dimgrey dodgerblue firebrick floralwhite forestgreen fuchsia gainsboro ghostwhite gold goldenrod gray green "
    "greenyellow grey honeydew hotpink indianred indigo ivory khaki lavender lavenderblush lawngreen lemonchiffon "
    "lightblue lightcoral lightcyan lightgoldenrodyellow lightgray lightgreen lightgrey lightpink lightsalmon "
    "lightseagreen lightskyblue lightslategray lightslategrey lightsteelblue lightyellow lime limegreen linen magenta "
    "maroon mediumaquamarine mediumblue mediumorchid mediumpurple mediumseagreen mediumslateblue mediumspringgreen "
    "mediumturquoise mediumvioletred midnightblue mintcream mistyrose moccasin navajowhite navy oldlace olive "
    "olivedrab orange orangered orchid palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru "
    "pink plum powderblue purple rebeccapurple red rosybrown royalblue saddlebrown salmon sandybrown seagreen "
    "seashell sienna silver skyblue slateblue slategray slategrey snow springgreen steelblue tan teal thistle tomato "
    "turquoise violet wheat white whitesmoke yellow yellowgreen transparent currentcolor "
    # system colors (CSS Color 4), including the deprecated ones browsers still accept
    "accentcolor accentcolortext activetext buttonborder buttonface buttontext canvas canvastext field fieldtext "
    "graytext highlight highlighttext linktext mark marktext selecteditem selecteditemtext visitedtext activeborder "
    "activecaption appworkspace background buttonhighlight buttonshadow captiontext inactiveborder inactivecaption "
    "inactivecaptiontext infobackground infotext menu menutext scrollbar threeddarkshadow threedface "
    "threedhighlight threedlightshadow threedshadow window windowframe windowtext".split()
)
_LENGTH_UNITS = frozenset(
    "px cm mm q in pt pc em rem ex rex ch rch cap rcap ic ric lh rlh vw vh vi vb vmin vmax svw svh svi svb svmin svmax "
    "lvw lvh lvi lvb lvmin lvmax dvw dvh dvi dvb dvmin dvmax cqw cqh cqi cqb cqmin cqmax %".split()
)
_FONT_SIZE_KEYWORDS = frozenset(
    {"xx-small", "x-small", "small", "medium", "large", "x-large", "xx-large", "xxx-large", "larger", "smaller", "math"}
)
_NUMBER_RX = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?")
_VALID_VALUE_CACHE: dict[tuple[str, str], bool] = {}


def _valid_color_value(v: str, *, paint: bool) -> bool:
    if v.startswith("#"):
        return bool(re.fullmatch(r"#(?:[0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})", v))
    if re.fullmatch(r"-?[a-z_][-a-z0-9_]*", v):
        return v in _CSS_NAMED_COLOR_NAMES or (paint and v in {"none", "context-fill", "context-stroke"})
    if _NUMBER_RX.fullmatch(v) or re.fullmatch(_NUMBER_RX.pattern + r"[a-z%]+", v):
        return False
    return True  # functions (rgb(), color-mix(), url() ...) and paint fallbacks are not checked further


def _valid_decl_value(prop: str, val: str) -> bool:
    """False when a browser drops this declaration as invalid at parse time (CSS Syntax / Values 4), for the
    properties the audit reads. var()/env()/attr() values are only checked when computed, so they count as valid;
    unknown properties and forms the gate cannot judge count as valid as well. Standards mode is assumed (a unitless
    `font-size:24` is dropped; the quirks-mode unitless length rule is not modelled)."""
    key = (prop, val)
    hit = _VALID_VALUE_CACHE.get(key)
    if hit is not None:
        return hit
    v = val.strip().lower()
    if not v:
        ok = False
    elif v in CSS_WIDE_KEYWORDS or re.search(r"\b(?:var|env|attr)\(", v):
        ok = True
    elif prop in ("fill", "stroke"):
        ok = _valid_color_value(v, paint=True)
    elif prop == "color":
        ok = _valid_color_value(v, paint=False)
    elif prop == "font-size":
        m = re.fullmatch(r"\+?((?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)([a-z%]*)", v)
        if m:
            ok = m.group(2) in _LENGTH_UNITS or (not m.group(2) and float(m.group(1)) == 0.0)
        else:
            ok = v in _FONT_SIZE_KEYWORDS or bool(re.fullmatch(r"[-a-z]+\(.*\)", v, re.S))
    elif prop == "font-weight":
        if _NUMBER_RX.fullmatch(v):
            ok = 1.0 <= float(v) <= 1000.0
        else:
            ok = v in {"normal", "bold", "bolder", "lighter"} or bool(re.fullmatch(r"[-a-z]+\(.*\)", v, re.S))
    elif prop == "text-anchor":
        ok = v in {"start", "middle", "end"}
    else:
        ok = True
    if len(_VALID_VALUE_CACHE) > 4096:
        _VALID_VALUE_CACHE.clear()
    _VALID_VALUE_CACHE[key] = ok
    return ok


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


CSS_EXTERNAL_URL_RX = re.compile(r"url\(\s*['\"]?\s*((?:https?:)?//[^'\"\)\s]+)", re.I)
# image-set() / -webkit-image-set() also take plain strings: image-set("https://..." 1x).
CSS_IMAGE_SET_STRING_RX = re.compile(r"image-set\(([^()]*(?:\([^()]*\)[^()]*)*)\)", re.I)
CSS_QUOTED_NETWORK_URL_RX = re.compile(r"['\"]\s*((?:https?:)?//[^'\"\s]+)", re.I)
_CSS_ESCAPE_RX = re.compile(r"\\(?:([0-9a-fA-F]{1,6})[ \t\n\r\f]?|(\r\n|[\n\r\f])|(.))", re.S)


def _css_unescape(css: str) -> str:
    """Decode CSS escapes (CSS Syntax 3, 4.3.7): '\\68ttps' -> 'https', '\\:' -> ':'; an escaped newline is removed."""

    def repl(m: re.Match[str]) -> str:
        if m.group(1):
            cp = int(m.group(1), 16)
            return "�" if cp == 0 or 0xD800 <= cp <= 0xDFFF or cp > 0x10FFFF else chr(cp)
        if m.group(2):
            return ""
        return m.group(3)

    return _CSS_ESCAPE_RX.sub(repl, css)


def _css_external_urls(css: str) -> list[str]:
    """Absolute or protocol-relative url(...) and image-set("...") references (all load from the network).

    CSS escapes are decoded first, as the browser does, so url(\\68ttps://...) is found too."""
    css = _css_unescape(css)
    found = [m.group(1) for m in CSS_EXTERNAL_URL_RX.finditer(css)]
    for m in CSS_IMAGE_SET_STRING_RX.finditer(css):
        found.extend(u.group(1) for u in CSS_QUOTED_NETWORK_URL_RX.finditer(m.group(1)) if u.group(1) not in found)
    return found


# Declarations of a rule that only may apply (an @media query the gate cannot decide, e.g. max-width) carry this
# marker key; like IMPORTANT_KEY_PREFIX it can never be a parsed property name.
MAY_MATCH_KEY = "!may-match"


def _tri_all(values: Any) -> bool | None:
    out: bool | None = True
    for v in values:
        if v is False:
            return False
        if v is None:
            out = None
    return out


def _tri_not(v: bool | None) -> bool | None:
    return None if v is None else (not v)


def _media_condition(cond: str, theme: str) -> bool | None:
    """A <media-condition> on a screen with `theme` as prefers-color-scheme; None when it depends on anything else
    (viewport size, hover, ...) or cannot be parsed."""
    c = cond.strip()
    m = re.match(r"not\s*(?=\()", c)
    if m:
        return _tri_not(_media_condition(c[m.end() :], theme))
    terms: list[bool | None] = []
    ops: set[str] = set()
    i = 0
    while i < len(c):
        if c[i].isspace():
            i += 1
        elif c[i] == "(":
            j = _matching_paren(c, i)
            if j < 0:
                return None
            inner = c[i + 1 : j].strip()
            if inner.startswith("(") or re.match(r"not\s*\(", inner):
                terms.append(_media_condition(inner, theme))
            else:
                f = re.fullmatch(r"prefers-color-scheme\s*:\s*(light|dark)", inner)
                terms.append((f.group(1) == theme) if f else None)
            i = j + 1
        else:
            m = re.match(r"(and|or)\b", c[i:])
            if not m:
                return None
            ops.add(m.group(1))
            i += m.end()
    if not terms or len(ops) > 1:
        return None
    return _tri_any(terms) if ops == {"or"} else _tri_all(terms)


def _media_matches(query_list: str, theme: str) -> bool | None:
    """Does an @media query list match a screen in the light or dark theme? True / False / None (may match)."""
    queries = _split_top_level(query_list.strip().lower(), ",")
    if len(queries) == 1 and not queries[0].strip():
        return True  # "@media {...}" (an empty list) always matches
    results: list[bool | None] = []
    for q in queries:
        q = q.strip()
        m = re.match(r"(not|only)\s+(?=[a-z])", q)
        negate = bool(m) and m.group(1) == "not"  # type: ignore[union-attr]
        if m:
            q = q[m.end() :]
        if q.startswith("(") or re.match(r"not\s*\(", q):
            res = _media_condition(q, theme)
        else:
            mt = re.fullmatch(r"([a-z][-a-z]*)(?:\s+and\s+(.+))?", q, re.S)
            if not mt:
                res = False if not q else None
            else:
                # print, speech, the deprecated types and unknown types never match a screen
                type_ok = mt.group(1) in ("all", "screen")
                res = _media_condition(mt.group(2), theme) if type_ok and mt.group(2) is not None else type_ok
        results.append(_tri_not(res) if negate else res)
    return _tri_any(results)


def _css_rule_list(css_text: str) -> list[tuple[str, dict[str, str], bool | None, bool | None]]:
    """Style rules in source order: (selector, declarations, applies in light, applies in dark), each three-valued.

    @media is evaluated per theme (`_media_matches`); @supports and @layer pass their rules through (layer order is
    not modelled); other at-rules are skipped. A rule whose selector list a browser rejects is dropped."""
    out: list[tuple[str, dict[str, str], bool | None, bool | None]] = []

    def ingest(blocks: list[tuple[str, str]], light: bool | None, dark: bool | None) -> None:
        for hdr, body in blocks:
            lh = hdr.lower()
            if lh.startswith("@") and "\\" in lh:
                lh = _css_unescape(lh)  # @\6d edia is @media
            if lh.startswith("@media"):
                q = lh[len("@media") :]
                ingest(_split_css_blocks(body), _tri_and(light, _media_matches(q, "light")), _tri_and(dark, _media_matches(q, "dark")))
            elif lh.startswith("@supports") or lh.startswith("@layer"):
                ingest(_split_css_blocks(body), light, dark)
            elif lh.startswith("@"):
                continue
            elif _selector_list_status(hdr) != "invalid":
                out.append((hdr, _parse_style_decls(body), light, dark))

    ingest(_split_css_blocks(css_text), True, True)
    return out


def _theme_rules(rules: list[tuple[str, dict[str, str], bool | None, bool | None]], dark: bool) -> list[tuple[str, dict[str, str]]]:
    """The rules that apply (or may apply, marked MAY_MATCH_KEY) in one theme, in source order."""
    out: list[tuple[str, dict[str, str]]] = []
    for sel, decls, in_light, in_dark in rules:
        cond = in_dark if dark else in_light
        if cond is False:
            continue
        out.append((sel, decls if cond else {**decls, MAY_MATCH_KEY: "1"}))
    return out


def _theme_tokens(rules: list[tuple[str, dict[str, str]]]) -> dict[str, str]:
    raw: dict[str, str] = {}
    for sel, decls in rules:
        if ":root" in sel or sel.strip() in {"html", "body"}:
            for k, v in decls.items():
                if k.startswith("--"):
                    raw[k] = v
    return {k: _resolve_var(v, raw) for k, v in raw.items()}


def _extract_css_themes(css_text: str) -> dict[str, Any]:
    """Light and dark views of a style sheet. Keys: light_tokens, light_rules, dark_tokens, dark_rules (rules only
    under a dark color-scheme query, as `_extract_css_info` returns them), dark_all (every rule that applies in the
    dark theme, in source order), shared_rules (rules that apply in both themes), external_urls."""
    cleaned = re.sub(r"/\*.*?\*/", "", css_text, flags=re.S)
    # Escapes are decoded first, as a browser does: @\69mport "\68ttps://..." loads from the network.
    rx = r"@import\s+(?:url\(\s*)?['\"]?((?:https?:)?//[^'\"\)\s;]+)"
    external_urls = [m.group(1) for m in re.finditer(rx, _css_unescape(cleaned), re.I)]
    external_urls.extend(_css_external_urls(cleaned))
    rules = _css_rule_list(cleaned)
    light_rules = _theme_rules(rules, dark=False)
    dark_all = _theme_rules(rules, dark=True)
    dark_rules = _theme_rules([r for r in rules if r[2] is False], dark=True)
    shared_rules = _theme_rules([r for r in rules if r[2] is not False and r[3] is not False], dark=True)
    return {
        "light_tokens": _theme_tokens(light_rules),
        "light_rules": light_rules,
        "dark_tokens": _theme_tokens(dark_all) if dark_rules else {},
        "dark_rules": dark_rules,
        "dark_all": dark_all,
        "shared_rules": shared_rules,
        "external_urls": external_urls,
    }


def _extract_css_info(
    css_text: str,
) -> tuple[dict[str, str], list[tuple[str, dict[str, str]]], dict[str, str], list[tuple[str, dict[str, str]]], list[str]]:
    """Return (light_tokens, light_rules, dark_tokens, dark_rules, external_urls); see `_extract_css_themes`."""
    th = _extract_css_themes(css_text)
    return th["light_tokens"], th["light_rules"], th["dark_tokens"], th["dark_rules"], th["external_urls"]


def _check_contrast_policy(
    fg: str,
    bg: str,
    *,
    large: bool,
    level: str,
    policy: str,
    backdrop: str = "#FFFFFF",
) -> tuple[bool, float, float, str]:
    """Pluggable contrast evaluator (wcag22 or wcag22+apca). Returns (ok, wcag_ratio, apca, reason)."""
    cr = contrast_ratio(fg, bg, backdrop)
    lc = apca_lc(fg, bg, backdrop)
    req_wcag = (4.5 if large else 7.0) if level == "aaa" else (3.0 if large else 4.5)
    if cr < req_wcag:
        return False, cr, lc, f"< {req_wcag:.1f}:1 WCAG 2.2 {level.upper()} (APCA Lc={lc})"
    if policy == "wcag22+apca":
        req_lc = 60.0 if large else 75.0
        if abs(lc) < req_lc:
            return False, cr, lc, f"WCAG {cr:.2f}:1 OK but |APCA Lc|={abs(lc):.1f} < {req_lc:.0f} (wcag22+apca policy)"
    return True, cr, lc, ""


def _parse_px_size(val: str | None, fallback: float, *, signed: bool = False) -> float:
    """Parse a CSS/SVG length to px; em/rem scale fallback. signed=True accepts negative offsets (dx/dy)."""
    if not val:
        return fallback
    s = val.strip().lower()
    m = re.match(r"^([-+]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+))(px|pt|rem|em)?$", s)
    if not m:
        return fallback
    num = float(m.group(1))
    if num < 0 and not signed:
        return fallback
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
        "frame",
        "frameset",
    }
)

URI_ATTRS = frozenset({"href", "xlink:href", "src", "action", "formaction", "poster", "data"})
SRCSET_ATTRS = frozenset({"srcset", "imagesrcset"})
# SVG presentation attributes whose value may hold a url() (paint servers, masks, clips, markers, filters, cursors).
SVG_URL_PRESENTATION_ATTRS = frozenset(
    {"fill", "stroke", "mask", "clip-path", "marker", "marker-start", "marker-mid", "marker-end", "filter", "cursor"}
)
NAVIGATION_TAGS = frozenset({"a", "area"})  # a link the reader follows, not a resource the page loads


def _is_network_uri(value: str) -> bool:
    norm = re.sub(r"[\x00-\x20]+", "", html_lib.unescape(value)).lower()
    return norm.startswith(("http://", "https://", "//"))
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
    def __init__(self, tag: str, attrs: dict[str, str], line: int, ns: str = "html", parent: "_Node | None" = None) -> None:
        self.tag = tag
        self.attrs = attrs
        self.line = line
        self.ns = ns  # "html", "svg" or "math" (the namespace a browser gives the element)
        self.parent = parent
        self.in_template = False
        self.children: list[_Node] = []
        self.text_parts: list[str] = []
        # Selector match results for this node, keyed by (id of a cached parsed selector, compound index); the tree
        # does not change once parsed, so each ancestor is matched once per selector, not once per descendant.
        self.match_memo: dict[tuple[int, int], bool | None] = {}
        # (own tag/id/class keys, keys of every proper ancestor or None when too many), see _node_keys.
        self.key_sets: tuple[frozenset[str], frozenset[str] | None] | None = None
        # Rule selectors that may match this node, per rule index: id(index) -> (index, selectors).
        self.rule_memo: dict[int, tuple[Any, list[Any]]] = {}


VOID_HTML_TAGS = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
)

# HTML tree construction for foreign content (<svg>, <math>), WHATWG HTML "parsing main inside foreign content":
# - inside them no element switches the tokenizer to raw text (<style>, <title>, <textarea> hold markup);
# - SVG <foreignObject>/<desc>/<title> and MathML <annotation-xml encoding="text/html"> are HTML integration
#   points, MathML <mi>/<mo>/<mn>/<ms>/<mtext> are text integration points: a child start tag there is HTML again;
# - one of the "breakout" start tags below leaves foreign content and becomes an HTML element.
SVG_HTML_INTEGRATION_POINTS = frozenset({"foreignobject", "desc", "title"})
MATHML_TEXT_INTEGRATION_POINTS = frozenset({"mi", "mo", "mn", "ms", "mtext"})
FOREIGN_BREAKOUT_TAGS = frozenset(
    {"b", "big", "blockquote", "body", "br", "center", "code", "dd", "div", "dl", "dt", "em", "embed", "h1", "h2", "h3",
     "h4", "h5", "h6", "head", "hr", "i", "img", "li", "listing", "menu", "meta", "nobr", "ol", "p", "pre", "ruby", "s",
     "small", "span", "strong", "strike", "sub", "sup", "table", "tt", "u", "ul", "var"}
)


_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def _is_html_integration_point(node: _Node) -> bool:
    if node.ns == "svg":
        return node.tag in SVG_HTML_INTEGRATION_POINTS
    if node.ns == "math" and node.tag == "annotation-xml":
        # WHATWG: the attribute value compared ASCII case-insensitively, as written (no trimming).
        return node.attrs.get("encoding", "").translate(_ASCII_LOWER) in {"text/html", "application/xhtml+xml"}
    return False


# Scope markers of "has an element in scope" (WHATWG HTML 13.2.4.3). The foreign ones are also in the special
# category, so an HTML end tag never closes an element above them.
FOREIGN_SCOPE_MARKERS = frozenset(
    {("svg", "foreignobject"), ("svg", "desc"), ("svg", "title")}
    | {("math", t) for t in ("mi", "mo", "mn", "ms", "mtext", "annotation-xml")}
)
HTML_SCOPE_MARKERS = frozenset({"applet", "caption", "html", "table", "td", "th", "marquee", "object", "select", "template"})


def _is_scope_marker(node: _Node, *, button_scope: bool) -> bool:
    """A node where a scope walk stops: the foreign markers always; with button_scope (used for `</p>`) also the
    HTML markers and <button>."""
    if (node.ns, node.tag) in FOREIGN_SCOPE_MARKERS:
        return True
    return button_scope and node.ns == "html" and (node.tag in HTML_SCOPE_MARKERS or node.tag == "button")


def _is_default_scope_marker(node: _Node, extra: frozenset[str] = frozenset()) -> bool:
    """A node where "has an element in scope" stops (WHATWG 13.2.4.3); `extra` adds HTML tags (list item scope)."""
    if (node.ns, node.tag) in FOREIGN_SCOPE_MARKERS:
        return True
    return node.ns == "html" and (node.tag in HTML_SCOPE_MARKERS or node.tag in extra)


# HTML elements in the "special" category (WHATWG 13.2.4.3); the foreign ones are FOREIGN_SCOPE_MARKERS.
HTML_SPECIAL = frozenset(
    {"address", "applet", "area", "article", "aside", "base", "basefont", "bgsound", "blockquote", "body", "br", "button",
     "caption", "center", "col", "colgroup", "dd", "details", "dir", "div", "dl", "dt", "embed", "fieldset",
     "figcaption", "figure", "footer", "form", "frame", "frameset", "h1", "h2", "h3", "h4", "h5", "h6", "head",
     "header", "hgroup", "hr", "html", "iframe", "img", "input", "keygen", "li", "link", "listing", "main", "marquee",
     "menu", "meta", "nav", "noembed", "noframes", "noscript", "object", "ol", "p", "param", "plaintext", "pre",
     "script", "search", "section", "select", "source", "style", "summary", "table", "tbody", "td", "template",
     "textarea", "tfoot", "th", "thead", "title", "tr", "track", "ul", "wbr", "xmp"}
)
# In-body end tags that close the nearest same-name element "in scope" (WHATWG 13.2.6.4.7), not "any other end tag".
SCOPED_END_TAGS = frozenset(
    {"address", "article", "aside", "blockquote", "button", "center", "details", "dialog", "dir", "div", "dl",
     "fieldset", "figcaption", "figure", "footer", "header", "hgroup", "listing", "main", "menu", "nav", "ol", "pre",
     "search", "section", "select", "summary", "ul", "applet", "marquee", "object", "dd", "dt"}
)
HEADING_TAGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})
# Table end tags are handled by the table insertion modes with "table scope" (only html, table, template stop it).
TABLE_END_TAGS = frozenset({"table", "caption", "colgroup", "tbody", "thead", "tfoot", "tr", "td", "th"})
TABLE_SCOPE_MARKERS = frozenset({"html", "table", "template"})
FORMATTING_TAGS = frozenset({"a", "b", "big", "code", "em", "font", "i", "nobr", "s", "small", "strike", "strong", "tt", "u"})


def _is_special(node: _Node) -> bool:
    return (node.ns == "html" and node.tag in HTML_SPECIAL) or (node.ns, node.tag) in FOREIGN_SCOPE_MARKERS


def _ends_foreign_breakout(node: _Node) -> bool:
    """`</p>` and `</br>` in foreign content pop up to a node like this (MathML text or HTML integration point,
    or an HTML element) and are then handled by the HTML rules."""
    if node.ns == "html" or _is_html_integration_point(node):
        return True
    return node.ns == "math" and node.tag in MATHML_TEXT_INTEGRATION_POINTS


def _child_follows_html_rules(parent: _Node, tag: str) -> bool:
    """True when a start tag under `parent` is processed with the HTML rules rather than as foreign content."""
    if parent.ns == "html" or _is_html_integration_point(parent):
        return True
    return parent.ns == "math" and parent.tag in MATHML_TEXT_INTEGRATION_POINTS and tag not in {"mglyph", "malignmark"}


class _ReportHTMLParser(html.parser.HTMLParser):
    # The HTML elements a browser reads as raw text. Browsers (scripting enabled) also read <noscript> content
    # that way, so markup inside it is inert and a "</noscript>" inside an attribute value ends it early. The
    # list is fixed here rather than taken from html.parser: older patch releases (the python.org CPython
    # 3.12.10 and 3.10.11 on the GitHub Windows and macOS runners) list only script and style, and would read
    # markup inside <xmp>, <iframe>, <noembed> and <noframes> as elements.
    CDATA_CONTENT_ELEMENTS = ("script", "style", "xmp", "iframe", "noembed", "noframes", "noscript")

    def __init__(self, *, alt_budget: list[int] | None = None) -> None:
        # Second readings (see _audit_rcdata_reading) share one budget per document, so their cost stays linear.
        self._alt_budget = alt_budget if alt_budget is not None else [8]
        self._alt_errors: list[dict[str, Any]] = []
        self._pos_j = 0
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
        self._noscript_line = 0
        # Newer html.parser releases read <title>/<textarea> as RCDATA (RCDATA_CONTENT_ELEMENTS); older patch
        # releases (e.g. the CPython 3.12.10 on the GitHub Windows runner) parse markup inside them as elements.
        # Do it here then, so the gate gives the same result on every Python.
        self._emulate_rcdata = not getattr(html.parser.HTMLParser, "RCDATA_CONTENT_ELEMENTS", ())
        self._in_emulated_rcdata = False
        self._in_startendtag = False

    def set_cdata_mode(self, elem: str, *args: Any, **kwargs: Any) -> None:
        # html.parser switches to raw text (<style>, <script>, ...) or RCDATA (<title>, <textarea>) by tag name
        # alone. A browser does that only for HTML elements: an <svg>/<math> element of the same name holds
        # markup, so an element hidden there (e.g. <svg><title><img onerror=...>) is live. Skip the switch then.
        top = self.stack[-1]
        if top.tag == elem.lower() and top.ns != "html":
            return
        super().set_cdata_mode(elem, *args, **kwargs)

    def _pop_open(self) -> None:
        node = self.stack.pop()
        if self._sources_depth > 0 and self._is_sources_container(node.tag, node.attrs):
            self._sources_depth -= 1

    def _element_ns(self, t: str, amap: dict[str, str]) -> str:
        """Namespace of a new element; pops foreign elements first when the tag breaks out of foreign content."""
        parent = self.stack[-1]
        if parent.ns == "math" and parent.tag == "annotation-xml" and t == "svg":
            return "svg"
        if not _child_follows_html_rules(parent, t):
            breakout = t in FOREIGN_BREAKOUT_TAGS or (t == "font" and any(a in amap for a in ("color", "face", "size")))
            if not breakout:
                return parent.ns
            while len(self.stack) > 1 and not _child_follows_html_rules(self.stack[-1], t):
                self._pop_open()
        return "svg" if t == "svg" else ("math" if t == "math" else "html")

    def _is_sources_container(self, tag: str, attrs: dict[str, str]) -> bool:
        ident = (attrs.get("id", "") + " " + attrs.get("class", "")).lower()
        return tag in {"section", "div", "ol", "ul", "footer"} and bool(
            re.search(r"\b(?:sources?|refs?|references?|bibliography)\b", ident)
        )

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        line, _ = self.getpos()
        # A browser keeps the FIRST of duplicate attributes and drops the rest (WHATWG tokenizer).
        amap: dict[str, str] = {}
        for k, v in attrs:
            amap.setdefault(k.lower(), v if v is not None else "")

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
                elif _is_network_uri(v) and t not in NAVIGATION_TAGS:
                    # Any element other than a link loads its URI attribute (img, video poster, audio/source src,
                    # SVG <image>/<use>/<feImage> href, frame src, ...): a network fetch from an offline report.
                    self.security_errors.append(
                        {
                            "category": "security",
                            "gate": "external_resource",
                            "line": line,
                            "message": f"External resource leakage on <{t} {k}='{v[:80]}'> breaks offline self-containment",
                        }
                    )
            if k in SRCSET_ATTRS:
                for cand in html_lib.unescape(v).split(","):
                    url_part = cand.strip().split(" ")[0] if cand.strip() else ""
                    if url_part and _is_network_uri(url_part):
                        self.security_errors.append(
                            {
                                "category": "security",
                                "gate": "external_resource",
                                "line": line,
                                "message": f"External resource leakage in <{t} {k}> candidate '{url_part[:80]}' breaks offline self-containment",
                            }
                        )
            if k == "style":
                for ext_u in _css_external_urls(html_lib.unescape(v)):
                    self.security_errors.append(
                        {
                            "category": "security",
                            "gate": "external_css_resource",
                            "line": line,
                            "message": f"External CSS resource URL in style attribute on <{t}> breaks offline self-containment: {ext_u[:90]}",
                        }
                    )
            if k == "style" and re.search(r"(?:expression\s*\(|-moz-binding|behavior\s*:)", v, re.I):
                self.security_errors.append(
                    {"category": "security", "gate": "unsafe_inline_css", "line": line, "message": f"Disallowed legacy CSS expression on <{t}>"}
                )

        in_sources = self._sources_depth > 0 or self._is_sources_container(t, amap)
        if t == "a" and "href" in amap:
            self.links.append((amap["href"], line, in_sources))

        ns = self._element_ns(t, amap)
        if ns == "svg":
            # SVG presentation attributes are CSS values: fill="url(https://...)" loads like a style rule does.
            for k in sorted(SVG_URL_PRESENTATION_ATTRS.intersection(amap)):
                for ext_u in _css_external_urls(html_lib.unescape(amap[k])):
                    self.security_errors.append(
                        {
                            "category": "security",
                            "gate": "external_css_resource",
                            "line": line,
                            "message": f"External resource URL in presentation attribute {k} on <{t}> breaks offline self-containment: {ext_u[:90]}",
                        }
                    )
        parent = self.stack[-1]
        node = _Node(t, amap, line, ns, parent)
        node.in_template = parent.in_template or (parent.tag == "template" and parent.ns == "html")
        parent.children.append(node)
        if t == "svg" and ns == "svg":
            if not any(n.ns == "svg" for n in self.stack):
                self.svgs.append(node)
        elif t == "noscript":
            self._noscript_line = line

        if t not in VOID_HTML_TAGS:
            self.stack.append(node)
            if self._is_sources_container(t, amap):
                self._sources_depth += 1
            if (
                self._emulate_rcdata
                and not self._in_startendtag
                and t in ("title", "textarea")
                and ns == "html"
                and self.cdata_elem is None
            ):
                self.set_cdata_mode(t)
                self._in_emulated_rcdata = True

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._in_startendtag = True
        try:
            self.handle_starttag(tag, attrs)
        finally:
            self._in_startendtag = False
        t = tag.lower()
        if t in VOID_HTML_TAGS or len(self.stack) <= 1 or self.stack[-1].tag != t:
            return
        if self.stack[-1].ns == "html":
            # A browser ignores "/>" on a non-void HTML element: <style/> still starts raw text and <div/> stays
            # open. Only SVG/MathML elements honour the self-closing flag.
            if t not in ("title", "textarea"):
                self._enter_text_mode(t)
                return
            # <title/> and <textarea/> start RCDATA in a browser. This parser keeps closing them at once (so the
            # rest of a page is still audited as markup) and audits the browser's reading of the bytes after
            # their real end tag as well.
            self._audit_rcdata_reading(t)
        self.handle_endtag(tag)

    def updatepos(self, i: int, j: int) -> int:
        self._pos_j = j  # html.parser calls this with the index of each "<" before it parses the tag there
        return super().updatepos(i, j)

    def _audit_rcdata_reading(self, t: str) -> None:
        start = self._pos_j
        text = self.get_starttag_text()
        if text is None or not self.rawdata.startswith(text, start):
            return
        m = re.compile(r"</%s(?=[\t\n\r\f />])" % t, re.I).search(self.rawdata, start + len(text))
        if not m:
            return  # the rest of the input is RCDATA text: nothing in it is live
        line0 = self.getpos()[0] + self.rawdata.count("\n", start, m.start())
        if self._alt_budget[0] <= 0:
            self.security_errors.append(
                {"category": "security", "gate": "unaudited_rcdata_reading", "line": line0,
                 "message": f"Too many self-closing <{t}/> tags: the browser's RCDATA reading was not audited"}
            )
            return
        self._alt_budget[0] -= 1
        inner = _ReportHTMLParser(alt_budget=self._alt_budget)
        inner.feed(self.rawdata[m.start() :])
        inner.close()
        for err in inner.security_errors:
            self._alt_errors.append({**err, "line": line0 + err["line"] - 1})

    def close(self) -> None:
        super().close()
        seen = {(e["gate"], e["line"], e["message"]) for e in self.security_errors}
        for err in self._alt_errors:
            key = (err["gate"], err["line"], err["message"])
            if key not in seen:
                seen.add(key)
                self.security_errors.append(err)
        self._alt_errors = []

    def _enter_text_mode(self, t: str) -> None:
        """Raw text after <style/>, <xmp/>, <noscript/>, ... as html.parser does after <style> (RAWTEXT state)."""
        if self.cdata_elem is None and t in self.CDATA_CONTENT_ELEMENTS:
            self.set_cdata_mode(t)

    def parse_html_declaration(self, i: int) -> int:
        # "<![CDATA[" opens a CDATA section only when the current node is an SVG/MathML element; in HTML content
        # it is a bogus comment that ends at the first ">" (WHATWG markup declaration open state).
        rawdata = self.rawdata
        if rawdata.startswith("<![CDATA[", i) and self.stack[-1].ns == "html":
            pos = rawdata.find(">", i + 2)
            if pos < 0:
                return -1
            self.handle_comment(rawdata[i + 2 : pos])
            return pos + 1
        return super().parse_html_declaration(i)

    def handle_data(self, data: str) -> None:
        if self._in_emulated_rcdata:
            data = html_lib.unescape(data)  # RCDATA decodes character references; raw-text mode does not
        if self._in_style:
            self._style_buf.append(data)
        self.stack[-1].text_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        self._in_emulated_rcdata = False
        t = tag.lower()
        if t == "head":
            self._in_head = False
        if t == "style" and self._in_style:
            self.styles.append("".join(self._style_buf))
            self._in_style = False
        if t == "noscript" and self.stack[-1].tag == "noscript":
            # With scripting disabled the same bytes are parsed as markup: audit that reading too.
            inner = _ReportHTMLParser(alt_budget=self._alt_budget)
            inner.feed("".join(self.stack[-1].text_parts))
            inner.close()
            for err in inner.security_errors:
                self.security_errors.append({**err, "line": self._noscript_line + err["line"] - 1})
        self._close_element(t)

    def _pop_to(self, idx: int) -> None:
        while len(self.stack) > idx:
            self._pop_open()

    def _insert_empty_html(self, t: str) -> None:
        """Insert an HTML element with no content at the current node (`</p>` -> <p></p>, `</br>` -> <br>)."""
        parent = self.stack[-1]
        node = _Node(t, {}, self.getpos()[0], "html", parent)
        node.in_template = parent.in_template or (parent.tag == "template" and parent.ns == "html")
        parent.children.append(node)

    def _remove_open(self, node: _Node) -> None:
        """Remove `node` from the stack of open elements without popping the ones above it."""
        self.stack.remove(node)
        if self._sources_depth > 0 and self._is_sources_container(node.tag, node.attrs):
            self._sources_depth -= 1

    def _close_element(self, t: str) -> None:
        """Tree construction for the end tag `t` (WHATWG HTML 13.2.6.5 foreign content, 13.2.6.4 insertion modes).

        At a foreign (SVG/MathML) current node, integration points included:
          - `</br>`, `</p>`: pop until the current node is a MathML text integration point, an HTML integration
            point or an HTML element, then apply the HTML rules;
          - any other end tag: pop to the nearest foreign element of that name; when the walk up reaches an HTML
            element first, apply the HTML rules from the current node (at an HTML <template> the token is ignored
            unless it is `</template>`).
        HTML rules (`_html_end_tag`): `</br>` inserts a <br>; `</p>` closes the p in button scope or inserts an
        empty p; `</body>`/`</html>` pop nothing; `</li>`, `</dd>`, `</div>` and the other block end tags, and
        `</h1>`..`</h6>` (any heading), close the element only when it is in scope; table end tags use table scope;
        formatting end tags (`</b>`, `</a>`, ...) run the stack part of the adoption agency algorithm; any other end
        tag pops to the nearest open HTML element of that name unless an element of the special category (div,
        td, SVG desc, ...) comes first, which ignores the token.
        Not modelled (HTML only): insertion modes beyond the scopes above, end tags implied by start tags, the list
        of active formatting elements (every open formatting element counts as listed) and foster parenting."""
        stack = self.stack
        if stack[-1].ns != "html":
            if t in ("br", "p"):
                while len(stack) > 1 and not _ends_foreign_breakout(stack[-1]):
                    self._pop_open()
            else:
                for idx in range(len(stack) - 1, 0, -1):
                    node = stack[idx]
                    if node.ns == "html":
                        if node.tag == "template":
                            if t == "template":
                                self._pop_to(idx)
                            return
                        break
                    if node.tag == t:
                        self._pop_to(idx)
                        return
        self._html_end_tag(t)

    def _html_end_tag(self, t: str) -> None:
        stack = self.stack
        if t == "br":
            self._insert_empty_html("br")
            return
        if t in ("body", "html"):
            return  # only switches the insertion mode ("after body"); nothing is popped
        if t == "template":
            for idx in range(len(stack) - 1, 0, -1):
                if stack[idx].ns == "html" and stack[idx].tag == "template":
                    self._pop_to(idx)
                    return
            return
        if t in FORMATTING_TAGS:
            self._adoption_agency(t)
            return
        if t == "form":
            for idx in range(len(stack) - 1, 0, -1):
                node = stack[idx]
                if node.ns == "html" and node.tag == "form":
                    # The form element leaves the stack; elements opened inside it stay open.
                    self._remove_open(node)
                    return
                if _is_default_scope_marker(node):
                    return
            return
        if t == "p" or t in SCOPED_END_TAGS or t in HEADING_TAGS or t == "li" or t in TABLE_END_TAGS:
            names = HEADING_TAGS if t in HEADING_TAGS else frozenset({t})
            for idx in range(len(stack) - 1, 0, -1):
                node = stack[idx]
                if node.ns == "html" and node.tag in names:
                    self._pop_to(idx)
                    return
                if t in TABLE_END_TAGS:
                    if node.ns == "html" and node.tag in TABLE_SCOPE_MARKERS:
                        break
                elif t == "p":
                    if _is_scope_marker(node, button_scope=True):
                        break
                elif _is_default_scope_marker(node, _LIST_ITEM_SCOPE_EXTRA if t == "li" else frozenset()):
                    break
            if t == "p":
                self._insert_empty_html("p")
            return
        # Any other end tag.
        for idx in range(len(stack) - 1, 0, -1):
            node = stack[idx]
            if node.ns == "html" and node.tag == t:
                self._pop_to(idx)
                return
            if _is_special(node):
                return

    def _adoption_agency(self, t: str) -> None:
        """The stack (and tree) effect of the WHATWG adoption agency algorithm for the end tag `t` of a formatting
        element. Every open HTML formatting element is taken to be in the list of active formatting elements."""
        stack = self.stack
        for _ in range(8):
            fi = None
            for idx in range(len(stack) - 1, 0, -1):
                node = stack[idx]
                if node.ns == "html" and node.tag == t:
                    fi = idx
                    break
                if _is_default_scope_marker(node):
                    return
            if fi is None:
                return
            fb = next((j for j in range(fi + 1, len(stack)) if _is_special(stack[j])), None)
            if fb is None:
                self._pop_to(fi)
                return
            fmt, block, common = stack[fi], stack[fb], stack[fi - 1]
            last = block
            counter = 0
            for node in list(reversed(stack[fi + 1 : fb])):
                counter += 1
                if counter > 3 or not (node.ns == "html" and node.tag in FORMATTING_TAGS):
                    self._remove_open(node)
                    continue
                clone = self._clone_formatting(node, common)
                stack[stack.index(node)] = clone
                _reparent(last, clone)
                last = clone
            _reparent(last, common)
            new = self._clone_formatting(fmt, block)
            for child in block.children:
                child.parent = new
            new.children, block.children = block.children, []
            new.text_parts, block.text_parts = block.text_parts, []
            _reparent(new, block)
            stack.remove(fmt)
            stack.insert(stack.index(block) + 1, new)

    def _clone_formatting(self, node: _Node, parent: _Node) -> _Node:
        clone = _Node(node.tag, dict(node.attrs), node.line, "html", None)
        clone.in_template = parent.in_template or (parent.tag == "template" and parent.ns == "html")
        clone.parent = parent
        return clone


def _reparent(node: _Node, parent: _Node) -> None:
    """Move `node` (with its subtree) to the end of `parent`'s children."""
    old = node.parent
    if old is not None and node in old.children:
        old.children.remove(node)
    node.parent = parent
    parent.children.append(node)


_LIST_ITEM_SCOPE_EXTRA = frozenset({"ol", "ul"})


# ---------------------------------------------------------------------------
# CSS selector matching (Selectors Level 4 subset) for the static cascade
# ---------------------------------------------------------------------------
# A match is three-valued: True, False, or None ("may match"), for selectors the gate cannot evaluate statically
# (:has(), :lang(), :empty, an unparseable selector, ...). User-action states (:hover, :focus, ...) and
# pseudo-elements never match the element in its static, rendered state.

Specificity = tuple[int, int, int]
_USER_ACTION_PSEUDOS = frozenset(
    {"hover", "focus", "focus-visible", "focus-within", "active", "visited", "target", "target-within", "checked",
     "indeterminate", "playing", "paused", "user-invalid", "user-valid", "autofill", "fullscreen", "modal",
     "picture-in-picture", "popover-open", "open"}
)
_LEGACY_PSEUDO_ELEMENTS = frozenset({"before", "after", "first-line", "first-letter"})
_ATTR_SEL_RX = re.compile(
    r"\[\s*((?:[-\w*]*\|(?!=))?[-\w:]+)\s*(?:([~|^$*]?=)\s*(?:\"((?:[^\"\\]|\\.)*)\"|'((?:[^'\\]|\\.)*)'|([^\]\s]+))\s*([iIsS])?\s*)?\]"
)
_IDENT_RX = re.compile(r"-?(?:[_a-zA-Z]|[^\x00-\x7f]|\\.)(?:[-\w]|[^\x00-\x7f]|\\.)*")


def _split_top_level(text: str, sep: str) -> list[str]:
    """Split on `sep` outside (), [] and quotes."""
    parts: list[str] = []
    depth = 0
    quote = ""
    buf: list[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "\\" and i + 1 < len(text):
                buf.append(text[i : i + 2])
                i += 2
                continue
            if ch == quote:
                quote = ""
        elif ch in "\"'":
            quote = ch
        elif ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        elif ch == sep and depth == 0:
            parts.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    parts.append("".join(buf))
    return parts


def _parse_compound(text: str) -> dict[str, Any] | None:
    """Parse one compound selector (e.g. 'text.label[x]:first-child'); None when it cannot be parsed."""
    comp: dict[str, Any] = {
        "tag": None, "ids": [], "classes": [], "attrs": [], "pseudos": [], "pseudo_element": False, "pe_names": []
    }
    i = 0
    n = len(text)
    m = re.match(r"\*|[a-zA-Z][-\w]*", text)
    if m:
        comp["tag"] = m.group(0).lower()
        i = m.end()
    while i < n:
        ch = text[i]
        if ch in "#.":
            m = _IDENT_RX.match(text, i + 1)
            if not m:
                return None
            comp["ids" if ch == "#" else "classes"].append(_css_unescape(m.group(0)))
            i = m.end()
        elif ch == "[":
            m = _ATTR_SEL_RX.match(text, i)
            if not m:
                return None
            val = next((g for g in (m.group(3), m.group(4), m.group(5)) if g is not None), None)
            comp["attrs"].append((m.group(1).lower().split("|")[-1], m.group(2), None if val is None else _css_unescape(val), (m.group(6) or "").lower() == "i"))
            i = m.end()
        elif ch == ":":
            if text.startswith("::", i):
                comp["pseudo_element"] = True
                m = _IDENT_RX.match(text, i + 2)
                if not m:
                    return None
                comp["pe_names"].append(m.group(0).lower())
                i = m.end()
                if i < n and text[i] == "(":
                    close = _matching_paren(text, i)
                    if close < 0:
                        return None
                    i = close + 1
                continue
            m = _IDENT_RX.match(text, i + 1)
            if not m:
                return None
            name = m.group(0).lower()
            i = m.end()
            arg = None
            if i < n and text[i] == "(":
                close = _matching_paren(text, i)
                if close < 0:
                    return None
                arg = text[i + 1 : close].strip()
                i = close + 1
            if name in _LEGACY_PSEUDO_ELEMENTS:
                comp["pseudo_element"] = True
                comp["pe_names"].append(name)
            else:
                comp["pseudos"].append((name, arg))
        else:
            return None
    return comp


def _matching_paren(text: str, start: int) -> int:
    depth = 0
    quote = ""
    for j in range(start, len(text)):
        ch = text[j]
        if quote:
            if ch == quote and text[j - 1] != "\\":
                quote = ""
            continue
        if ch in "\"'":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return j
    return -1


_PARSED_SELECTORS: dict[str, list[tuple[str, dict[str, Any]]] | None] = {}


def _parse_complex_selector(sel: str) -> list[tuple[str, dict[str, Any]]] | None:
    """'g.axis > text' -> [('', g.axis), ('>', text)]; None when the selector cannot be parsed."""
    key = sel
    if key in _PARSED_SELECTORS:
        return _PARSED_SELECTORS[key]
    s = sel.strip()
    parts: list[tuple[str, dict[str, Any]]] | None = []
    comb = ""
    buf: list[str] = []
    depth = 0
    quote = ""

    def flush() -> bool:
        nonlocal comb
        text = "".join(buf).strip()
        buf.clear()
        if not text:
            return True
        comp = _parse_compound(text)
        if comp is None:
            return False
        parts.append((comb, comp))  # type: ignore[union-attr]
        comb = " "
        return True

    ok = bool(s)
    i = 0
    while ok and i < len(s):
        ch = s[i]
        if quote:
            buf.append(ch)
            if ch == quote and s[i - 1] != "\\":
                quote = ""
        elif ch in "\"'":
            quote = ch
            buf.append(ch)
        elif ch in "([":
            depth += 1
            buf.append(ch)
        elif ch in ")]":
            depth -= 1
            buf.append(ch)
        elif depth == 0 and (ch.isspace() or ch in ">+~"):
            had = bool("".join(buf).strip())
            ok = flush()
            if ch in ">+~":
                if not parts:
                    ok = False
                comb = ch
            elif had:
                comb = " "
        elif ch == "\\" and i + 1 < len(s):
            buf.append(s[i : i + 2])
            i += 1
        else:
            buf.append(ch)
        i += 1
    if ok:
        ok = flush() and bool(parts) and depth == 0
    result = parts if ok else None
    _PARSED_SELECTORS[key] = result
    return result


def _tri_and(a: bool | None, b: bool | None) -> bool | None:
    if a is False or b is False:
        return False
    if a is None or b is None:
        return None
    return True


def _tri_any(values: Any) -> bool | None:
    out: bool | None = False
    for v in values:
        if v is True:
            return True
        if v is None:
            out = None
    return out


def _element_siblings(node: _Node) -> list[_Node]:
    return node.parent.children if node.parent is not None else [node]


def _nth_matches(arg: str | None, pos: int) -> bool | None:
    """pos is 1-based. Supports odd, even, An+B, B; 'of S' and other forms are 'may match'."""
    if arg is None:
        return None
    a_s = arg.replace(" ", "").lower()
    if a_s == "odd":
        a, b = 2, 1
    elif a_s == "even":
        a, b = 2, 0
    else:
        m = re.fullmatch(r"([+-]?\d*)n([+-]\d+)?|([+-]?\d+)", a_s)
        if not m:
            return None
        if m.group(3) is not None:
            a, b = 0, int(m.group(3))
        else:
            a_txt = m.group(1)
            a = 1 if a_txt in ("", "+") else (-1 if a_txt == "-" else int(a_txt))
            b = int(m.group(2) or 0)
    if a == 0:
        return pos == b
    k, rem = divmod(pos - b, a)
    return rem == 0 and k >= 0


def _match_pseudo(node: _Node, name: str, arg: str | None) -> bool | None:
    if name in _USER_ACTION_PSEUDOS:
        return False
    if name == "root":
        return node.tag == "html" and node.parent is not None and node.parent.tag == "document"
    if name in {"link", "any-link"}:
        return node.tag in {"a", "area"} and "href" in node.attrs
    if name in {"is", "where", "matches", "-webkit-any", "not"}:
        if arg is None:
            return None
        res = _tri_any(_selector_match(node, part)[0] for part in _selector_list(arg))
        if name == "not":
            return None if res is None else (not res)
        return res
    sibs = _element_siblings(node)
    idx = next((k for k, sib in enumerate(sibs) if sib is node), 0)
    same = [sib for sib in sibs if sib.tag == node.tag]
    tidx = next((k for k, sib in enumerate(same) if sib is node), 0)
    structural = {
        "first-child": lambda: idx == 0,
        "last-child": lambda: idx == len(sibs) - 1,
        "only-child": lambda: len(sibs) == 1,
        "first-of-type": lambda: tidx == 0,
        "last-of-type": lambda: tidx == len(same) - 1,
        "only-of-type": lambda: len(same) == 1,
        "nth-child": lambda: _nth_matches(arg, idx + 1),
        "nth-last-child": lambda: _nth_matches(arg, len(sibs) - idx),
        "nth-of-type": lambda: _nth_matches(arg, tidx + 1),
        "nth-last-of-type": lambda: _nth_matches(arg, len(same) - tidx),
    }
    if name in structural:
        return structural[name]()
    return None  # :has(), :lang(), :empty, :dir(), unknown pseudo-classes


def _attr_matches(node: _Node, name: str, op: str | None, val: str | None, ci: bool) -> bool:
    if name not in node.attrs:
        return False
    if op is None or val is None:
        return True
    have = node.attrs[name]
    if ci:
        have, val = have.lower(), val.lower()
    if op == "=":
        return have == val
    if op == "~=":
        return val in have.split()
    if op == "|=":
        return have == val or have.startswith(val + "-")
    if not val:
        return False
    if op == "^=":
        return have.startswith(val)
    if op == "$=":
        return have.endswith(val)
    return val in have  # *=


def _match_compound(node: _Node, comp: dict[str, Any]) -> bool | None:
    if node.tag == "document" or comp["pseudo_element"]:
        return False
    if comp["tag"] not in (None, "*") and comp["tag"] != node.tag:
        return False
    # Each test runs only when the compound has that kind of selector (this is the per-element hot path).
    if comp["ids"] and any(node.attrs.get("id") != i for i in comp["ids"]):
        return False
    if comp["classes"]:
        classes = node.attrs.get("class", "").split()
        if any(c not in classes for c in comp["classes"]):
            return False
    if comp["attrs"] and not all(_attr_matches(node, *a) for a in comp["attrs"]):
        return False
    res: bool | None = True
    for name, arg in comp["pseudos"]:
        res = _tri_and(res, _match_pseudo(node, name, arg))
        if res is False:
            return False
    return res


def _match_from(node: _Node, parts: list[tuple[str, dict[str, Any]]], i: int) -> bool | None:
    """Does `node` match compounds 0..i of `parts` (from _parse_complex_selector, whose lists are cached for the
    life of the process, so their id is a stable key)? Memoized per node."""
    key = (id(parts), i)
    memo = node.match_memo
    if key not in memo:
        memo[key] = _match_from_uncached(node, parts, i)
    return memo[key]


def _match_ancestor(anc: _Node | None, parts: list[tuple[str, dict[str, Any]]], i: int) -> bool | None:
    """Three-valued "any of `anc` and the nodes above it matches compounds 0..i" (a descendant combinator).

    Memoized per node, so siblings share their ancestors' result; iterative, so a deep tree (unclosed elements nest
    in this parser) does not hit the recursion limit."""
    key = (id(parts), -1 - i)  # i >= 0, so this never collides with a _match_from key
    chain: list[_Node] = []
    node = anc
    while node is not None and key not in node.match_memo:
        chain.append(node)
        node = node.parent
    above: bool | None = False if node is None else node.match_memo[key]
    for node in reversed(chain):
        here = _match_from(node, parts, i)
        above = True if here is True else _tri_any((here, above))
        node.match_memo[key] = above
    return above


def _match_from_uncached(node: _Node, parts: list[tuple[str, dict[str, Any]]], i: int) -> bool | None:
    res = _match_compound(node, parts[i][1])
    if res is False or i == 0:
        return res
    comb = parts[i][0]
    rest: bool | None = False
    if comb == ">":
        rest = _match_from(node.parent, parts, i - 1) if node.parent is not None else False
    elif comb == " ":
        rest = _match_ancestor(node.parent, parts, i - 1)
    else:
        sibs = _element_siblings(node)
        idx = next((k for k, sib in enumerate(sibs) if sib is node), 0)
        before = sibs[:idx][-1:] if comb == "+" else sibs[:idx]
        rest = _tri_any(_match_from(sib, parts, i - 1) for sib in before)
    return _tri_and(res, rest)


def _compound_specificity(comp: dict[str, Any]) -> Specificity:
    a = len(comp["ids"])
    b = len(comp["classes"]) + len(comp["attrs"])
    c = (1 if comp["tag"] not in (None, "*") else 0) + (1 if comp["pseudo_element"] else 0)
    for name, arg in comp["pseudos"]:
        if name == "where":
            continue
        if name in {"is", "matches", "-webkit-any", "not", "has"} and arg:
            inner = [_selector_specificity(p) for p in _split_top_level(arg, ",")]
            best = max(inner) if inner else (0, 0, 0)
            a, b, c = a + best[0], b + best[1], c + best[2]
        else:
            b += 1
    return (a, b, c)


_SPECIFICITY_CACHE: dict[str, Specificity] = {}
_SELECTOR_LIST_CACHE: dict[str, list[str]] = {}


def _selector_list(sel: str) -> list[str]:
    """Complex selectors of a selector list ('a, b:is(c, d)' -> ['a', ' b:is(c, d)']), cached."""
    if sel not in _SELECTOR_LIST_CACHE:
        _SELECTOR_LIST_CACHE[sel] = _split_top_level(sel, ",")
    return _SELECTOR_LIST_CACHE[sel]


def _selector_specificity(sel: str) -> Specificity:
    if sel not in _SPECIFICITY_CACHE:
        _SPECIFICITY_CACHE[sel] = _compute_specificity(sel)
    return _SPECIFICITY_CACHE[sel]


def _compute_specificity(sel: str) -> Specificity:
    parts = _parse_complex_selector(sel)
    if not parts:
        return (0, 0, 0)
    tot = [0, 0, 0]
    for _, comp in parts:
        for k, v in enumerate(_compound_specificity(comp)):
            tot[k] += v
    return (tot[0], tot[1], tot[2])


# An unparseable selector may match with any specificity: rank it above every real one, so its value is always
# kept as a possible alternative instead of being outranked.
UNKNOWN_SPECIFICITY: Specificity = (1 << 30, 0, 0)


def _selector_match(node: _Node, sel: str) -> tuple[bool | None, Specificity]:
    """Does one complex selector match `node`? (True / False / None = may match, specificity)."""
    parts = _parse_complex_selector(sel)
    if parts is None:
        return None, UNKNOWN_SPECIFICITY
    return _match_from(node, parts, len(parts) - 1), _selector_specificity(sel)


# Selector names a browser accepts (union of current engines). A selector list holding a selector with any other
# pseudo-class is invalid as a whole and the browser drops the rule (Selectors 4: lists are not forgiving outside
# :is()/:where()). Vendor-prefixed names and unknown pseudo-elements make the rule only "may match".
_KNOWN_PSEUDO_CLASSES = frozenset(
    "active active-view-transition active-view-transition-type any-link autofill blank buffering checked current "
    "default defined dir disabled empty enabled first first-child first-of-type focus focus-visible focus-within "
    "fullscreen future has has-slotted host host-context hover in-range indeterminate invalid is lang last-child "
    "last-of-type left link local-link matches modal muted not nth-child nth-col nth-last-child nth-last-col "
    "nth-last-of-type nth-of-type only-child only-of-type open optional out-of-range past paused "
    "picture-in-picture placeholder-shown playing popover-open read-only read-write required right root scope "
    "seeking stalled state target target-current target-within user-invalid user-valid valid visited "
    "volume-locked where xr-overlay -webkit-any -webkit-any-link -webkit-autofill -webkit-full-screen".split()
)
_KNOWN_PSEUDO_ELEMENTS = frozenset(
    "after backdrop before checkmark column cue cue-region details-content file-selector-button first-letter "
    "first-line grammar-error highlight marker part picker picker-icon placeholder scroll-button scroll-marker "
    "scroll-marker-group search-text selection slotted spelling-error target-text view-transition "
    "view-transition-group view-transition-image-pair view-transition-new view-transition-old".split()
)
_VENDOR_PREFIX_RX = re.compile(r"^-(?:webkit|moz|ms|o|apple|epub|internal)-")
_SELECTOR_STATUS_CACHE: dict[str, str] = {}


def _selector_status(sel: str) -> str:
    """'ok', 'uncertain' (the gate cannot tell whether a browser accepts it) or 'invalid' (no browser does)."""
    hit = _SELECTOR_STATUS_CACHE.get(sel)
    if hit is not None:
        return hit
    parts = _parse_complex_selector(sel)
    status = "ok"
    if parts is None:
        status = "uncertain"
    else:
        for _, comp in parts:
            for name in comp["pe_names"]:
                if name not in _KNOWN_PSEUDO_ELEMENTS and status == "ok":
                    status = "uncertain"
            for name, arg in comp["pseudos"]:
                if name in _KNOWN_PSEUDO_CLASSES:
                    if name in ("not", "has") and arg is not None:
                        inner = _selector_list_status(arg)
                        if inner == "invalid":
                            status = "invalid"
                        elif inner == "uncertain" and status == "ok":
                            status = "uncertain"
                elif _VENDOR_PREFIX_RX.match(name):
                    if status == "ok":
                        status = "uncertain"
                else:
                    status = "invalid"
            if status == "invalid":
                break
    _SELECTOR_STATUS_CACHE[sel] = status
    return status


def _selector_list_status(sel_list: str) -> str:
    """Status of a whole selector list: invalid if one selector is, else uncertain if one is."""
    hit = _SELECTOR_STATUS_CACHE.get("\x00" + sel_list)
    if hit is None:
        statuses = {_selector_status(part) for part in _selector_list(sel_list)}
        hit = "invalid" if "invalid" in statuses else ("uncertain" if "uncertain" in statuses else "ok")
        _SELECTOR_STATUS_CACHE["\x00" + sel_list] = hit
    return hit


# Rule pre-filter. `_match_compound` returns False as soon as the element lacks the compound's tag, an id or a
# class, before any three-valued test. So a selector cannot match (the result is False, never None) when the subject
# lacks a key of the rightmost compound, or when no proper ancestor has a key of a compound left of a `>` or ` `
# combinator (that compound always lands on a proper ancestor of the subject; one left of `+`/`~` lands on a sibling
# and adds nothing). Keys: "t:<tag>", "#<whole id attribute>", ".<class>". An `:is()`/`:where()` in a compound is
# False when every selector in it is False, so the element needs the rightmost keys of at least one of them (an
# "any of" group); a selector there that cannot be parsed or has no such key drops the group.
_ANCESTOR_KEY_CAP = 256  # above this many ancestor keys a node keeps None (no ancestor filter) to bound memory
_ANY_OF_PSEUDOS = frozenset({"is", "where", "matches", "-webkit-any"})

# Keys one element must have: (all of these, and for each group at least one of its key sets).
_KeyNeed = tuple[frozenset[str], tuple[tuple[frozenset[str], ...], ...]]


def _compound_keys(comp: dict[str, Any]) -> set[str]:
    keys = {"#" + i for i in comp["ids"]} | {"." + c for c in comp["classes"]}
    if comp["tag"] not in (None, "*"):
        keys.add("t:" + comp["tag"])
    return keys


def _compound_groups(comp: dict[str, Any]) -> list[tuple[frozenset[str], ...]]:
    groups: list[tuple[frozenset[str], ...]] = []
    for name, arg in comp["pseudos"]:
        if name not in _ANY_OF_PSEUDOS or arg is None:
            continue
        group: list[frozenset[str]] = []
        for alt in _selector_list(arg):
            parts = _parse_complex_selector(alt)
            keys = _compound_keys(parts[-1][1]) if parts else set()
            if not keys:
                break
            group.append(frozenset(keys))
        else:
            if group:
                groups.append(tuple(group))
    return groups


def _has_keys(keys: frozenset[str], need: _KeyNeed) -> bool:
    return need[0] <= keys and all(any(g <= keys for g in group) for group in need[1])


def _node_keys(node: _Node) -> tuple[frozenset[str], frozenset[str] | None]:
    """(keys of `node` itself, keys of all its proper ancestors or None above the cap); cached, iterative."""
    chain: list[_Node] = []
    top: _Node | None = node
    while top is not None and top.key_sets is None:
        chain.append(top)
        top = top.parent
    parent_sets = None if top is None else top.key_sets
    for cur in reversed(chain):
        own = {"t:" + cur.tag} | {"." + c for c in cur.attrs.get("class", "").split()}
        if "id" in cur.attrs:
            own.add("#" + cur.attrs["id"])
        anc: frozenset[str] | None = frozenset()
        if parent_sets is not None:
            p_own, p_anc = parent_sets
            anc = None if p_anc is None else (p_anc if p_own <= p_anc else p_anc | p_own)
            if anc is not None and len(anc) > _ANCESTOR_KEY_CAP:
                anc = None
        cur.key_sets = parent_sets = (frozenset(own), anc)
    return node.key_sets  # type: ignore[return-value]


def _selector_keys(sel: str) -> tuple[_KeyNeed, _KeyNeed]:
    """(what the subject must have, what the proper ancestors must have between them) for one complex selector."""
    parts = _parse_complex_selector(sel)
    if parts is None:
        return (frozenset(), ()), (frozenset(), ())
    anc: set[str] = set()
    anc_groups: list[tuple[frozenset[str], ...]] = []
    for j in range(len(parts) - 1):
        if parts[j + 1][0] in (">", " "):
            anc |= _compound_keys(parts[j][1])
            anc_groups += _compound_groups(parts[j][1])
    subj = parts[-1][1]
    return (frozenset(_compound_keys(subj)), tuple(_compound_groups(subj))), (frozenset(anc), tuple(anc_groups))


# One selector of one rule: (position in the rule loop, rule order, selector, declarations, subject needs,
# ancestor needs).
_RuleEntry = tuple[int, int, str, dict[str, str], _KeyNeed, _KeyNeed]
_KEY_RANK = {"#": 3, ".": 2, "t": 1}


def _pick_buckets(subj: _KeyNeed, anc: _KeyNeed) -> list[tuple[str, str]]:
    """Buckets for one selector: its rarest-looking required key (an id, then a class, then a tag), or one key per
    selector of an "any of" group when that group is rarer; [] when nothing is required. Any choice is correct, as
    every selector that passes the filter has a key of its buckets; the choice only changes the speed."""

    def best(keys: frozenset[str]) -> tuple[int, str]:
        key = min(keys, key=lambda k: (-_KEY_RANK[k[0]], k), default="")
        return (_KEY_RANK[key[0]] if key else 0), key

    options: list[tuple[int, int, list[tuple[str, str]]]] = []
    for side, need in (("s", subj), ("a", anc)):
        rank, key = best(need[0])
        if rank:
            options.append((rank, 1, [(side, key)]))
        for group in need[1]:
            picks = [best(g) for g in group]
            options.append((min(r for r, _ in picks), 0, [(side, k) for _, k in picks]))
    return max(options, key=lambda o: (o[0], o[1]))[2] if options else []


class _RuleIndex:
    """Every selector of a rule list, bucketed by required keys (see _pick_buckets)."""

    def __init__(self, css_rules: list[tuple[str, dict[str, str]]]) -> None:
        self.rules = css_rules
        self.snapshot = tuple(css_rules)
        self.entries: list[_RuleEntry] = []
        self.free: list[_RuleEntry] = []  # selectors with no required key
        self.subject: dict[str, list[_RuleEntry]] = {}  # key the subject must have -> selectors
        self.ancestor: dict[str, list[_RuleEntry]] = {}  # key a proper ancestor must have -> selectors
        for order, (sel, decls) in enumerate(css_rules):
            for part in _selector_list(sel):
                subj, anc = _selector_keys(part)
                entry: _RuleEntry = (len(self.entries), order, part, decls, subj, anc)
                self.entries.append(entry)
                buckets = _pick_buckets(subj, anc)
                if not buckets:
                    self.free.append(entry)
                for side, key in buckets:
                    (self.subject if side == "s" else self.ancestor).setdefault(key, []).append(entry)


_RULE_INDEXES: dict[int, _RuleIndex] = {}


def _rule_index(css_rules: list[tuple[str, dict[str, str]]]) -> _RuleIndex:
    """The index of a rule list, cached while the list holds the same rules (rule lists are not edited in place
    once built; the cache keeps at most 8 lists)."""
    idx = _RULE_INDEXES.get(id(css_rules))
    if idx is None or idx.rules is not css_rules or idx.snapshot != tuple(css_rules):
        if len(_RULE_INDEXES) >= 8:
            _RULE_INDEXES.clear()
        idx = _RULE_INDEXES[id(css_rules)] = _RuleIndex(css_rules)
    return idx


def _node_rule_entries(node: _Node, idx: _RuleIndex) -> list[_RuleEntry]:
    """Selectors of `idx` that may match `node`, in rule order (then selector order); cached per node. Every
    selector left out would give False in `_selector_match`."""
    cached = node.rule_memo.get(id(idx))
    if cached is not None and cached[0] is idx:  # the node holds idx, so its id is not reused while cached
        return cached[1]
    own, anc = _node_keys(node)
    if anc is None:
        found = idx.entries
    else:
        hits: dict[int, _RuleEntry] = {e[0]: e for e in idx.free}
        for keys, buckets in ((own, idx.subject), (anc, idx.ancestor)):
            for k in keys:
                bucket = buckets.get(k)
                if bucket:
                    hits.update((e[0], e) for e in bucket)
        found = [hits[s] for s in sorted(hits)]
    result = [e for e in found if _has_keys(own, e[4]) and (anc is None or _has_keys(anc, e[5]))]
    node.rule_memo[id(idx)] = (idx, result)
    return result


def _candidate_rules(node: _Node, prop: str, css_rules: list[tuple[str, dict[str, str]]]) -> list[_RuleEntry]:
    """Selectors of rules declaring `prop` that may match `node`, in rule order (then selector order)."""
    return [e for e in _node_rule_entries(node, _rule_index(css_rules)) if prop in e[3]]


def _node_style_candidates(
    node: _Node, prop: str, tokens: dict[str, str], css_rules: list[tuple[str, dict[str, str]]]
) -> tuple[str | None, list[str]]:
    """The value of `prop` set on `node` itself (not inherited) and other values that may apply instead.

    Precedence, as in the CSS cascade (CSS Cascade 5; SVG 2 maps presentation attributes into the author origin
    with specificity 0, before every author style sheet):
      1. `!important` declarations: the style attribute, then matching rules by specificity, then order;
      2. normal style attribute;
      3. normal matching rules by specificity, then order (a specificity-0 rule such as `:where(text)` or `*`
         still beats the attribute);
      4. the presentation attribute (`fill="..."`), only on an SVG element;
      5. nothing: the caller inherits from the parent.
    A declaration a browser drops as invalid (`_valid_decl_value`) takes no part. A rule marked MAY_MATCH_KEY (an
    @media query the gate cannot decide) or whose selector list holds a selector the gate cannot validate counts
    as "may match". Rules whose selector may match (see above) and would win if it did are returned as alternatives, so a caller
    can tell a confident value from an uncertain one. When the attribute wins, every may-match rule is such an
    alternative. @layer order and the user-agent and user origins are not modelled."""
    # Rank key: (tier, specificity, order); tiers 4..0 follow the list above.
    best_key: tuple[int, Specificity, int] | None = None
    best_val: str | None = None
    if node.ns == "svg" and prop in node.attrs:
        best_key, best_val = (0, (0, 0, 0), 0), node.attrs[prop]
    if "style" in node.attrs:
        decls = _parse_style_decls(node.attrs["style"])
        if prop in decls and _valid_decl_value(prop, decls[prop]):
            best_key, best_val = ((4 if _is_important(decls, prop) else 2), (0, 0, 0), 0), decls[prop]
    maybe: list[tuple[tuple[int, Specificity, int], str]] = []
    # Same loop as over every rule and selector in order, minus the selectors that cannot match (_candidate_rules).
    for _, order, part, decls, _, _ in _candidate_rules(node, prop, css_rules):
        if not _valid_decl_value(prop, decls[prop]):
            continue  # a browser drops the declaration
        res, spec = _selector_match(node, part)
        if res is False:
            continue
        # A rule under a media query the gate cannot decide, or in a list with a selector a browser may reject,
        # only may apply.
        if res is True and (MAY_MATCH_KEY in decls or _selector_list_status(css_rules[order][0]) == "uncertain"):
            res = None
        key = (3 if _is_important(decls, prop) else 1, spec, order)
        if res is True:
            if best_key is None or key >= best_key:
                best_key, best_val = key, decls[prop]
        else:
            maybe.append((key, decls[prop]))
    alts: list[str] = []
    for key, val in maybe:
        r = _resolve_var(val, tokens)
        if (best_key is None or key > best_key) and r not in alts:
            alts.append(r)
    return (None if best_val is None else _resolve_var(best_val, tokens)), alts


def _node_style_prop(node: _Node, prop: str, tokens: dict[str, str], css_rules: list[tuple[str, dict[str, str]]]) -> str | None:
    """The value of `prop` set on `node` by inline style, presentation attribute or a matching CSS rule."""
    return _node_style_candidates(node, prop, tokens, css_rules)[0]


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
    *,
    page_color: str = "#000000",
    contrast_only: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Audit one inline SVG: viewBox, text bounds, text overlap and text contrast.

    contrast_only=True (used for the dark-theme pass) reports contrast errors only."""
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    vb = svg_node.attrs.get("viewbox", "").strip()
    if not vb:
        if not contrast_only:
            errors.append({"category": "svg", "gate": "svg_viewbox_missing", "line": svg_node.line, "message": f"SVG{idx}: missing viewBox attribute"})
        return errors, warnings
    vb_parts = [p for p in re.split(r"[\s,]+", vb) if p]
    if len(vb_parts) != 4:
        if not contrast_only:
            errors.append({"category": "svg", "gate": "svg_viewbox_invalid", "line": svg_node.line, "message": f"SVG{idx}: malformed viewBox '{vb}'"})
        return errors, warnings
    try:
        min_x, min_y, w, h = map(float, vb_parts)
    except ValueError:
        if not contrast_only:
            errors.append({"category": "svg", "gate": "svg_viewbox_invalid", "line": svg_node.line, "message": f"SVG{idx}: non-numeric viewBox '{vb}'"})
        return errors, warnings
    if w <= 0 or h <= 0:
        if not contrast_only:
            errors.append({"category": "svg", "gate": "svg_viewbox_invalid", "line": svg_node.line, "message": f"SVG{idx}: non-positive viewBox dimensions {w}x{h}"})
        return errors, warnings

    # Detect explicit full-canvas background rect inside SVG
    svg_bg = paper_bg
    canvas_alts: list[str] = []  # other canvas colors a may-match rule could give the rect
    for ch in svg_node.children:
        if ch.tag == "rect":
            rw = ch.attrs.get("width", "")
            rh = ch.attrs.get("height", "")
            fill, fill_alts = _node_style_candidates(ch, "fill", tokens, css_rules)
            if fill and parse_css_color(fill) and (rw in {"100%", str(int(w)), str(w)} or rh in {"100%", str(int(h)), str(h)}):
                svg_bg = fill
                canvas_alts = [a for a in fill_alts if parse_css_color(a)]
                break
    # A translucent chart background shows the page through it.
    page_flat = flatten_color(paper_bg)
    canvas_alts = [c for c in (flatten_color(a, page_flat) for a in canvas_alts) if c != flatten_color(svg_bg, page_flat)]
    svg_bg = flatten_color(svg_bg, page_flat)

    # Collect rects for local background lookup (e.g. badge/box behind text)
    bg_rects: list[tuple[float, float, float, float, str | None, tuple[str | None, ...]]] = []
    text_boxes: list[tuple[float, float, float, float, str, int]] = []

    def resolve_fill(fill: str | None, color: str) -> str | None:
        # SVG text with no fill is painted black (the initial value); currentColor is the CSS color.
        if fill is None:
            return "#000000"
        if fill.strip().lower() == "currentcolor":
            return color
        return fill

    def wide(val: str | None, inherited: Any, initial: Any) -> Any:
        """Resolve CSS-wide keywords for an inherited property: inherit/unset/revert give the parent's value
        (no user-agent rule sets these properties on SVG), initial the initial value; None also inherits."""
        if val is None:
            return inherited
        k = val.strip().lower()
        if k in ("inherit", "unset", "revert"):
            return inherited
        return initial if k == "initial" else val

    def fill_state(
        node: _Node, color: str, inh_fill: str | None, inh_alts: tuple[str, ...]
    ) -> tuple[str | None, tuple[str, ...]]:
        """(fill, alternatives): the fill a node paints with, and fills a may-match CSS rule could give instead."""
        own, own_alts = _node_style_candidates(node, "fill", tokens, css_rules)
        inh_paint = resolve_fill(inh_fill, color)
        alts = tuple(resolve_fill(wide(a, inh_paint, "#000000"), color) or a for a in own_alts)
        own = wide(own, None, "#000000")
        if own:
            return (color if own.strip().lower() == "currentcolor" else own), alts
        merged = alts + tuple(a for a in inh_alts if a not in alts)
        return inh_fill, merged

    def walk(
        node: _Node,
        ctm: Mat3,
        inh_fs: float,
        inh_fw: str,
        inh_ff: str,
        inh_anchor: str,
        inh_base: str,
        inh_fill: str | None,
        inh_color: str,
        inh_alts: tuple[str, ...] = (),
    ) -> None:
        if node.tag == "defs":
            return
        local_t = _parse_svg_transform(node.attrs.get("transform", ""))
        cur_ctm = _mat_mul(ctm, local_t)
        fs_prop = _node_style_prop(node, "font-size", tokens, css_rules)
        cur_fs = _parse_px_size(fs_prop, inh_fs) if wide(fs_prop, None, "initial") != "initial" else 16.0
        cur_fw = wide(_node_style_prop(node, "font-weight", tokens, css_rules), inh_fw, "normal") or inh_fw
        cur_ff = wide(_node_style_prop(node, "font-family", tokens, css_rules), inh_ff, "") or inh_ff
        cur_anchor = (wide(_node_style_prop(node, "text-anchor", tokens, css_rules), inh_anchor, "start") or inh_anchor).lower()
        cur_base = (wide(_node_style_prop(node, "dominant-baseline", tokens, css_rules), inh_base, "auto") or inh_base).lower()
        cur_color = wide(_node_style_prop(node, "color", tokens, css_rules), inh_color, "#000000") or inh_color
        cur_fill, cur_alts = fill_state(node, cur_color, inh_fill, inh_alts)

        if node.tag == "rect":

            def covers(fill_c: str | None) -> bool:
                c = parse_css_color(fill_c) if fill_c else None
                return c is not None and c[3] >= 0.8

            # The rect counts as a text background with its fill; a may-match rule could paint it in another
            # fill (or leave it see-through: None).
            rect_alts = tuple(dict.fromkeys(a if covers(a) else None for a in cur_alts))
            if covers(cur_fill) or any(rect_alts):
                try:
                    rx = float(node.attrs.get("x", 0))
                    ry = float(node.attrs.get("y", 0))
                    rw = float(node.attrs.get("width", 0))
                    rh = float(node.attrs.get("height", 0))
                    if rw > 0 and rh > 0:
                        p1 = _apply_mat(cur_ctm, rx, ry)
                        p2 = _apply_mat(cur_ctm, rx + rw, ry + rh)
                        bg_rects.append(
                            (min(p1[0], p2[0]), min(p1[1], p2[1]), max(p1[0], p2[0]), max(p1[1], p2[1]),
                             cur_fill if covers(cur_fill) else None, rect_alts)
                        )
                except ValueError:
                    pass

        if node.tag == "text":
            base_x = _parse_svg_coord(node.attrs.get("x"), default=0.0, origin=min_x, span=w, font_size=cur_fs)
            base_y = _parse_svg_coord(node.attrs.get("y"), default=0.0, origin=min_y, span=h, font_size=cur_fs)

            # SVG text chunks: one starts at the <text> position and at every <tspan> with its own x or y.
            # A <tspan> without them continues the line after the previous piece (dx/dy shift it), and
            # text-anchor applies to the whole chunk.
            # piece = [text, gap_before (dx), y, fs, fw, baseline, fill, fill alternatives]
            chunks: list[dict[str, Any]] = []

            def start_chunk(x: float, anchor: str) -> dict[str, Any]:
                chunk: dict[str, Any] = {"x": x, "anchor": anchor, "pieces": [], "gap": 0.0}
                chunks.append(chunk)
                return chunk

            def chunk_advance(chunk: dict[str, Any]) -> float:
                return sum(pc[1] + estimate_text_width(pc[0], pc[3], pc[4], cur_ff) for pc in chunk["pieces"]) + chunk["gap"]

            cur_chunk = start_chunk(base_x, cur_anchor)
            pen_y = base_y
            direct_txt = re.sub(r"\s+", " ", "".join(node.text_parts))
            if direct_txt.strip():
                cur_chunk["pieces"].append([direct_txt, 0.0, pen_y, cur_fs, cur_fw, cur_base, resolve_fill(cur_fill, cur_color), cur_alts])

            for child in node.children:
                if child.tag != "tspan":
                    continue
                t_fs_prop = _node_style_prop(child, "font-size", tokens, css_rules)
                t_fs = _parse_px_size(t_fs_prop, cur_fs) if wide(t_fs_prop, None, "initial") != "initial" else 16.0
                t_fw = wide(_node_style_prop(child, "font-weight", tokens, css_rules), cur_fw, "normal") or cur_fw
                t_anchor = (wide(_node_style_prop(child, "text-anchor", tokens, css_rules), cur_anchor, "start") or cur_anchor).lower()
                t_base = (wide(_node_style_prop(child, "dominant-baseline", tokens, css_rules), cur_base, "auto") or cur_base).lower()
                t_color = wide(_node_style_prop(child, "color", tokens, css_rules), cur_color, "#000000") or cur_color
                t_fill_raw, t_alts = fill_state(child, t_color, cur_fill, cur_alts)
                t_fill = resolve_fill(t_fill_raw, t_color)
                has_x = bool(child.attrs.get("x", "").strip())
                has_y = bool(child.attrs.get("y", "").strip())
                if has_x or has_y:
                    new_x = cur_chunk["x"] + chunk_advance(cur_chunk)
                    if has_x:
                        new_x = _parse_svg_coord(child.attrs["x"], default=new_x, origin=min_x, span=w, font_size=t_fs)
                    if has_y:
                        pen_y = _parse_svg_coord(child.attrs["y"], default=pen_y, origin=min_y, span=h, font_size=t_fs)
                    cur_chunk = start_chunk(new_x, t_anchor)
                if child.attrs.get("dx", "").strip():
                    cur_chunk["gap"] += _parse_px_size(child.attrs["dx"], t_fs, signed=True)
                if child.attrs.get("dy", "").strip():
                    pen_y += _parse_px_size(child.attrs["dy"], t_fs, signed=True)
                ctext = re.sub(r"\s+", " ", "".join(child.text_parts))
                if ctext:
                    cur_chunk["pieces"].append([ctext, cur_chunk["gap"], pen_y, t_fs, t_fw, t_base, t_fill, t_alts])
                    cur_chunk["gap"] = 0.0

            for chunk in chunks:
                pieces = chunk["pieces"]
                if not pieces:
                    continue
                # Leading/trailing spaces of a chunk are not rendered.
                pieces[0][0] = pieces[0][0].lstrip()
                pieces[-1][0] = pieces[-1][0].rstrip()
                if not "".join(pc[0] for pc in pieces).strip():
                    continue
                pen = 0.0
                offsets: list[tuple[float, float]] = []
                for pc in pieces:
                    pen += pc[1]
                    pw = estimate_text_width(pc[0], pc[3], pc[4], cur_ff)
                    offsets.append((pen, pen + pw))
                    pen += pw
                extent = max(o[1] for o in offsets) - min(o[0] for o in offsets)
                if chunk["anchor"] == "middle":
                    shift = extent / 2.0
                elif chunk["anchor"] == "end":
                    shift = extent
                else:
                    shift = 0.0
                txt = "".join(pc[0] for pc in pieces).strip()
                piece_boxes: list[tuple[float, float, float, float]] = []
                for (o0, o1), pc in zip(offsets, pieces):
                    _, _, ty, t_fs, _, t_base, _, _ = pc
                    x0, x1 = chunk["x"] + o0 - shift, chunk["x"] + o1 - shift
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
                    piece_boxes.append(
                        (min(p[0] for p in corners), min(p[1] for p in corners), max(p[0] for p in corners), max(p[1] for p in corners))
                    )
                bx0 = min(b[0] for b in piece_boxes)
                by0 = min(b[1] for b in piece_boxes)
                bx1 = max(b[2] for b in piece_boxes)
                by1 = max(b[3] for b in piece_boxes)
                big_fs = max(pc[3] for pc in pieces)

                # Bounds check with 2px subpixel grace
                tol = 2.0
                if not contrast_only and (bx0 < min_x - tol or bx1 > min_x + w + tol):
                    errors.append(
                        {
                            "category": "svg",
                            "gate": "svg_horizontal_clip",
                            "line": node.line,
                            "message": (
                                f"SVG{idx} horizontal clip: '{txt}' "
                                f"(box x=[{bx0:.1f}, {bx1:.1f}] outside viewBox [{min_x:.1f}, {min_x + w:.1f}], fs={big_fs:.1f}px)"
                            ),
                        }
                    )
                if not contrast_only and (by0 < min_y - tol or by1 > min_y + h + tol):
                    errors.append(
                        {
                            "category": "svg",
                            "gate": "svg_vertical_clip",
                            "line": node.line,
                            "message": (
                                f"SVG{idx} vertical clip: '{txt}' "
                                f"(box y=[{by0:.1f}, {by1:.1f}] outside viewBox [{min_y:.1f}, {min_y + h:.1f}], fs={big_fs:.1f}px)"
                            ),
                        }
                    )
                text_boxes.append((bx0, by0, bx1, by1, txt, node.line))

                # SVG text WCAG contrast check against enclosing rect or svg_bg, per piece
                reported: set[tuple[str, str]] = set()
                for (px0, py0, px1, py1), pc in zip(piece_boxes, pieces):
                    ptxt, _, _, t_fs, t_fw, _, t_fill, t_alts = pc
                    if not ptxt.strip():
                        continue
                    if not t_alts and (t_fill is None or t_fill.strip().lower() in {"none", "transparent"}):
                        continue
                    if not t_alts and not parse_css_color(t_fill):
                        if not contrast_only:
                            warnings.append(
                                {
                                    "category": "svg",
                                    "gate": "svg_fill_unresolved",
                                    "line": node.line,
                                    "message": f"SVG{idx} text '{ptxt[:40]}' fill {t_fill!r} could not be resolved; contrast not checked",
                                }
                            )
                        continue
                    cx, cy = (px0 + px1) / 2.0, (py0 + py1) / 2.0
                    local_bg = svg_bg
                    bg_alts = set(canvas_alts)  # backgrounds a may-match rule on a rect could give instead
                    # Last painted enclosing rect wins
                    for rx0, ry0, rx1, ry1, rfill, ralts in bg_rects:
                        if rx0 <= cx <= rx1 and ry0 <= cy <= ry1:
                            below = {local_bg} | bg_alts
                            if rfill is not None:
                                local_bg = flatten_color(rfill, svg_bg)
                            bg_alts = (below if rfill is None else set()) | {
                                c for a in ralts for c in ((flatten_color(a, svg_bg),) if a else below)
                            }
                    bg_alts.discard(local_bg)
                    if (t_fill, local_bg) in reported:
                        continue
                    large = _is_large_text(t_fs, t_fw)

                    def judge(fill: str | None, bg: str) -> tuple[bool | None, float, str]:
                        """(passes?, ratio, reason); passes is None when the fill is not a color the gate can read."""
                        if fill is None or fill.strip().lower() in {"none", "transparent"}:
                            return True, 0.0, ""
                        if not parse_css_color(fill):
                            return None, 0.0, ""
                        try:
                            ok_, cr_, _, reason_ = _check_contrast_policy(fill, bg, large=large, level=level, policy=contrast_policy)
                        except ValueError:
                            return None, 0.0, ""
                        return ok_, cr_, reason_

                    ok, cr, reason = judge(t_fill, local_bg)
                    if t_alts or bg_alts:
                        # A CSS rule the gate cannot evaluate (e.g. :has()) may set another fill on the text or on
                        # the rect behind it: report a failure only when every possible pair fails; when they
                        # disagree, the contrast is not confirmed.
                        bgs = [local_bg] + sorted(bg_alts)
                        verdicts = [judge(f, b)[0] for f in (t_fill, *t_alts) for b in bgs]
                        if all(v is True for v in verdicts):
                            continue
                        if not all(v is False for v in verdicts):
                            fill_txt = f"{t_fill} or, if a CSS rule the gate cannot evaluate applies, {', '.join(t_alts)}" if t_alts else str(t_fill)
                            bg_txt = f"{local_bg} or {', '.join(sorted(bg_alts))}" if bg_alts else local_bg
                            warnings.append(
                                {
                                    "category": "svg",
                                    "gate": "svg_fill_unresolved",
                                    "line": node.line,
                                    "message": (
                                        f"SVG{idx} text '{ptxt.strip()[:40]}' fill is {fill_txt}; contrast on {bg_txt} not confirmed"
                                    ),
                                }
                            )
                            continue
                    if ok is False:
                        reported.add((t_fill, local_bg))
                        svg_gate = f"svg_wcag_{level}" if contrast_policy == "wcag22" else f"svg_{contrast_policy}_{level}"
                        errors.append(
                            {
                                "category": "contrast",
                                "gate": svg_gate,
                                "line": node.line,
                                "message": (
                                    f"SVG{idx} text '{ptxt.strip()[:40]}' fill {t_fill} on {local_bg} = {cr:.2f}:1 ({reason})"
                                ),
                            }
                        )
            return

        for child in node.children:
            walk(child, cur_ctm, cur_fs, cur_fw, cur_ff, cur_anchor, cur_base, cur_fill, cur_color, cur_alts)

    walk(svg_node, IDENTITY_MAT, 14.0, "", "", "start", "auto", None, page_color)

    # Pairwise text-label overlap check (requires >4px overlap in both axes)
    if check_overlaps and not contrast_only and len(text_boxes) > 1:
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
    if node.tag in {"style", "script", "svg", "code", "pre", "noscript"}:
        return
    out.extend(node.text_parts)
    for ch in node.children:
        _extract_visible_prose(ch, out)


CSP_SAFE_SCRIPT_SOURCE_RX = re.compile(r"^(?:'none'|'self'|'nonce-[^']+'|'sha(?:256|384|512)-[^']+'|'report-sample')$", re.I)


def _csp_policy_problems(policy: str) -> list[tuple[str, str]]:
    """Parse a CSP and return (gate, message) for a policy that does not restrict scripts.

    CSP3 checks <script> elements against script-src-elem and inline event handlers against script-src-attr,
    each falling back to script-src and then default-src. Both effective policies are checked. Only 'none',
    'self', nonces, hashes and 'report-sample' are accepted; '*', schemes, hosts and 'unsafe-*' are not."""
    directives: dict[str, list[str]] = {}
    for part in policy.split(";"):
        toks = part.split()
        if toks:
            directives.setdefault(toks[0].lower(), toks[1:])  # the first occurrence of a directive wins
    if not directives:
        return [("csp_empty_policy", "Content-Security-Policy <meta> has an empty policy (restricts nothing)")]
    problems: list[tuple[str, str]] = []
    unrestricted: list[str] = []
    for first, what in (("script-src-elem", "script elements"), ("script-src-attr", "inline event handlers")):
        name = next((d for d in (first, "script-src", "default-src") if d in directives), "")
        if not name:
            unrestricted.append(what)
            continue
        loose = [t for t in directives[name] if not CSP_SAFE_SCRIPT_SOURCE_RX.match(t)]
        problem = ("csp_permissive_script_src", f"CSP {name} allows {' '.join(loose)[:80]}; use 'none' for a zero-JS report")
        if loose and problem not in problems:
            problems.append(problem)
    if len(unrestricted) == 2:
        problems.append(("csp_no_script_restriction", "CSP sets neither script-src nor default-src, so scripts are not restricted"))
    elif unrestricted:
        problems.append(
            ("csp_no_script_restriction", f"CSP does not restrict {unrestricted[0]} (no script-src, default-src or matching -elem/-attr directive)")
        )
    return problems


def _unreadable_report(p: pathlib.Path, exc: Exception) -> dict[str, Any]:
    return {
        "file": str(p),
        "status": "ERROR",
        "exit_code": 4,
        "svg_count": 0,
        "wcag_level": "",
        "min_contrast_ratio": None,
        "error_count": 1,
        "warning_count": 0,
        "errors": [{"category": "input", "gate": "input_not_utf8", "line": 1, "message": f"File is not valid UTF-8 text: {exc}"}],
        "warnings": [],
    }


def _fold_same_selector(rules: list[tuple[str, dict[str, str]]]) -> list[tuple[str, dict[str, str]]]:
    """One declaration block per selector, merged in source order as the cascade does for equal specificity: a later
    declaration replaces an earlier one, except that a normal declaration never replaces an `!important` one.
    Selectors keep the position of their first rule. Markers such as the may-match key are kept from any rule."""
    merged: list[tuple[str, dict[str, str]]] = []
    index: dict[str, int] = {}
    for sel, decls in rules:
        key = sel.strip()
        if key not in index:
            index[key] = len(merged)
            merged.append((sel, {}))
        target = merged[index[key]][1]
        for prop, val in decls.items():
            if prop.startswith("!"):
                if not prop.startswith(IMPORTANT_KEY_PREFIX):
                    target[prop] = val
                continue
            if _is_important(decls, prop):
                target[prop] = val
                target[IMPORTANT_KEY_PREFIX + prop] = "1"
            elif not _is_important(target, prop):
                target[prop] = val
    return merged


def _merge_theme_rules(
    base_rules: list[tuple[str, dict[str, str]]], override_rules: list[tuple[str, dict[str, str]]]
) -> list[tuple[str, dict[str, str]]]:
    """Merge @media dark rules over the unconditional ones (same selector wins), whatever their source order.

    Kept for callers of the old API; the audit itself uses `_extract_css_themes`, which keeps source order.
    A normal dark declaration does not replace an `!important` one of the same selector (CSS Cascade 5)."""
    merged: list[tuple[str, dict[str, str]]] = []
    by_sel: dict[str, list[int]] = {}
    for sel, decls in base_rules:
        by_sel.setdefault(sel.strip(), []).append(len(merged))
        merged.append((sel, dict(decls)))
    for sel, decls in override_rules:
        hits = by_sel.get(sel.strip())
        if hits:
            for i in hits:
                target = merged[i][1]
                for prop, val in decls.items():
                    if prop.startswith(IMPORTANT_KEY_PREFIX):
                        continue
                    if _is_important(decls, prop):
                        target[IMPORTANT_KEY_PREFIX + prop] = "1"
                    elif _is_important(target, prop):
                        continue
                    target[prop] = val
        else:
            merged.append((sel, dict(decls)))
    return merged


def audit_html_file(
    path: str,
    *,
    level: str = "aaa",
    contrast_policy: str = "wcag22",
    require_csp: bool = False,
    check_links: bool = True,
    check_overlaps: bool = True,
    browser_bbox: bool = False,
    browser_timeout: float = 12.0,
    no_pii: bool = False,
) -> dict[str, Any]:
    """Run all HTML/CSS4/WCAG2.2(+APCA)/SVG2/link/hygiene checks and return a structured report."""
    p = pathlib.Path(path)
    try:
        raw = p.read_text(encoding="utf-8-sig")  # a leading UTF-8 BOM is allowed
    except UnicodeDecodeError as exc:
        return _unreadable_report(p, exc)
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
    css_themes = _extract_css_themes(all_css)
    tokens, css_rules, dark_tokens, dark_rules = (
        css_themes["light_tokens"], css_themes["light_rules"], css_themes["dark_tokens"], css_themes["dark_rules"]
    )
    ext_css_urls = css_themes["external_urls"]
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
        for gate, msg in _csp_policy_problems(csp_val):
            entry = {"category": "security", "gate": gate, "line": csp_line, "message": msg}
            (errors if require_csp else warnings).append(entry)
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

    light_rule_pairs: set[tuple[str, str, str, str]] = set()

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
                # The page color matters only under a translucent background.
                pair_key = (sel.strip(), fg_raw, bg_tok, bg if bg_c[3] < 0.999 else "")
                if theme_name == "light":
                    light_rule_pairs.add(pair_key)
                elif pair_key in light_rule_pairs:
                    continue  # same colors as in the light pass: already checked and reported there
                fs_raw = decls.get("font-size", "")
                fs = _parse_px_size(_resolve_var(fs_raw, t_map) if _valid_decl_value("font-size", fs_raw) else "", 16.0)
                fw = _resolve_var(decls.get("font-weight", ""), t_map)
                ok, cr, lc, reason = _check_contrast_policy(
                    fg_raw, bg_tok, large=_is_large_text(fs, fw), level=level, policy=contrast_policy, backdrop=bg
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

    def _infer_text_color(t_map: dict[str, str], r_list: list[tuple[str, dict[str, str]]]) -> str:
        for sel, decls in r_list:
            if sel.strip() in {"body", "html", ":root"} and decls.get("color"):
                col = _resolve_var(decls["color"], t_map)
                if parse_css_color(col):
                    return col
        return "#000000"

    paper_bg = _audit_theme("light", tokens, css_rules, "#FFFFFF")
    has_dark = bool(dark_tokens or dark_rules)
    dark_tokens_eff = dark_tokens or tokens
    # Every rule that applies in the dark theme, in source order (light-scheme and print rules excluded): SVG text
    # ranks them in its cascade; the page-level checks read one block per selector, the later declaration winning
    # as in a browser (a dark rule placed before an unconditional rule of the same selector loses to it).
    dark_rules_eff = css_themes["dark_all"] if has_dark else []
    dark_rules_by_sel = _fold_same_selector(dark_rules_eff)
    dark_bg = _audit_theme("dark", dark_tokens_eff, dark_rules_by_sel, "#0F172A") if has_dark else paper_bg

    # 5. SVG 2 Bounds, Contrast & Overlap Checks (+ optional live browser DOM getBBox probe)
    light_svg_contrast: set[str] = set()
    for idx, svg_node in enumerate(parser.svgs, 1):
        s_err, s_warn = _audit_svg(
            svg_node, idx, tokens, css_rules, paper_bg, level, check_overlaps, contrast_policy=contrast_policy,
            page_color=_infer_text_color(tokens, css_rules),
        )
        light_svg_contrast.update(e["message"] for e in s_err if e["category"] == "contrast")
        errors.extend(s_err)
        warnings.extend(s_warn)
    if has_dark:
        # The dark theme repaints var()-based SVG fills; charts often keep hard-coded backgrounds.
        for idx, svg_node in enumerate(parser.svgs, 1):
            d_err, d_warn = _audit_svg(
                svg_node, idx, dark_tokens_eff, dark_rules_eff, dark_bg, level, False, contrast_policy=contrast_policy,
                page_color=_infer_text_color(dark_tokens_eff, dark_rules_by_sel), contrast_only=True,
            )
            for e in d_err:
                if e["message"] not in light_svg_contrast:
                    errors.append({**e, "theme": "dark", "message": f"[dark] {e['message']}"})
            light_warn_msgs = {w["message"] for w in warnings}
            for w in d_warn:
                if w["message"] not in light_warn_msgs:
                    warnings.append({**w, "theme": "dark", "message": f"[dark] {w['message']}"})

    browser_bbox_status = "disabled"
    if browser_bbox and parser.svgs:
        here = str(pathlib.Path(__file__).resolve().parent)
        if here not in sys.path:
            sys.path.insert(0, here)
        import browser_bbox_probe as _bbp

        # <template> content is an inert fragment: the browser does not render it or list it in the document.
        rendered_svgs = sum(1 for s in parser.svgs if not s.in_template)
        try:
            b_res = _bbp.probe_html_svg_bbox(str(p), timeout=browser_timeout, expected_svgs=rendered_svgs)
        except Exception as exc:  # never crash the whole gate on a probe failure
            b_res = {"status": "ERROR", "errors": [{"gate": "browser_probe_crash", "message": f"{type(exc).__name__}: {exc}"}]}
        browser_bbox_status = b_res.get("status", "ERROR")
        if browser_bbox_status == "SKIPPED":
            skipped_tools.append(b_res.get("skipped_tool", "chromium/msedge"))
        else:
            # An ERROR (no browser session, report never loaded) means nothing was confirmed: a failure.
            errors.extend({"category": "svg", "line": 1, **e} for e in b_res.get("errors", []))
            warnings.extend({"category": "svg", "line": 1, **w} for w in b_res.get("warnings", []))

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
    if "\ufeff" in raw:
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

    cats = {e.get("category", "svg") for e in errors}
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


class _UsageExit4Parser(argparse.ArgumentParser):
    """argparse exits 2 on bad usage, which is this gate's contrast/SVG failure code; usage errors exit 4."""

    def error(self, message: str) -> None:  # type: ignore[override]
        self.print_usage(sys.stderr)
        self.exit(4, f"{self.prog}: error: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    p = _UsageExit4Parser(
        description=(
            "Static HTML, WCAG 2.2 (+ pluggable APCA policy), CSS4 light/dark @media tokens, "
            "SVG 2 CTM/UAX#11 (+ optional --browser-bbox), CSP3, link/anchor/redirect, and hygiene gate verifier. "
            "Exit codes: 0=pass, 1=security/CSP, 2=contrast/SVG, 3=links/hygiene/PII, 4=bad usage, missing or non-UTF-8 file."
        )
    )
    p.add_argument("files", nargs="+", help="HTML report file(s) to verify.")
    p.add_argument("--level", choices=["aaa", "aa"], default="aaa", help="WCAG 2.2 conformance target (default: aaa).")
    p.add_argument(
        "--contrast-policy",
        choices=["wcag22", "wcag22+apca"],
        default="wcag22",
        help="Contrast policy: wcag22 ratios (default) or wcag22+apca (adds a simplified APCA floor: |Lc| >= 75 normal / 60 large text).",
    )
    p.add_argument("--require-csp", action="store_true", help="Fail if <meta http-equiv='Content-Security-Policy'> is absent.")
    p.add_argument("--browser-bbox", action="store_true", help="Also verify live rendered SVG getBBox()+getCTM() via offline headless Chromium/Edge.")
    p.add_argument("--browser-timeout", type=float, default=12.0, help="Seconds to wait for the --browser-bbox browser and report document (default: 12).")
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
            browser_timeout=args.browser_timeout,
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
