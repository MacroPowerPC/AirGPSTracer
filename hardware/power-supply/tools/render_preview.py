#!/usr/bin/env python3
"""Render a large PNG proof of the generated EasyEDA Standard schematic.

This is a documentation/preview renderer for the primitives emitted by
build_easyeda_schematic.py; EasyEDA remains the source of truth.
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "build" / "raw-generated.json"
OUT = ROOT / "preview.png"
W, H = 2380, 2198
S = 2
FONT_NORMAL = Path("C:/Windows/Fonts/arial.ttf")
FONT_BOLD = Path("C:/Windows/Fonts/arialbd.ttf")
_font_cache: dict[tuple[int, bool], ImageFont.FreeTypeFont] = {}


def font(px: int, bold: bool):
    key = (px, bold)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(str(FONT_BOLD if bold else FONT_NORMAL), px)
    return _font_cache[key]


def color(s: str):
    if not s or s == "none":
        return None
    if s.startswith("#") and len(s) == 7:
        return tuple(int(s[i:i + 2], 16) for i in (1, 3, 5))
    return s


def xy(x, y):
    return ((float(x)) * S, (float(y) + H) * S)


img = Image.new("RGB", (W * S, H * S), "#ffffff")
dr = ImageDraw.Draw(img)


def text(x, y, value, pt=8.0, fill="#000080", bold=False, anchor="start"):
    if not value:
        return
    px = max(8, round(float(pt) * S * 96 / 72))
    f = font(px, bold)
    a = {"start": "ls", "middle": "ms", "end": "rs"}[anchor]
    try:
        dr.text(xy(x, y), value, font=f, fill=fill, anchor=a)
    except Exception:
        dr.text(xy(x, y), value.encode("ascii", "replace").decode(), font=f, fill=fill, anchor=a)


def line(points, fill, width=1, close=False):
    pts = [xy(x, y) for x, y in points]
    if fill:
        dr.line(pts + ([pts[0]] if close else []), fill=fill, width=max(1, round(width * S)), joint="curve")


def sub(sh: str):
    if sh.startswith("T~"):
        f = sh.split("~")
        mark = f[1]
        if mark in ("N", "P"):
            x, y, col, value, vis, anchor = f[2], f[3], f[5], f[12], f[13], f[14]
            if vis == "1":
                # Designator bold, value regular. The EDA default renders both around 8 pt.
                text(x, y, value, 8.0 if mark == "P" else 7.5, col, mark == "P", anchor)
        elif mark == "L":
            x, y, col, value, vis, anchor = f[2], f[3], f[5], f[12], f[13], f[14]
            pt = float(f[7].replace("pt", "") or 8)
            bold = f[8] == "bold"
            if vis == "1":
                text(x, y, value, pt, col, bold, anchor)
        return
    if sh.startswith("R~"):
        f = sh.split("~"); x, y, w, h, col, sw, fill = map(str, (f[1], f[2], f[5], f[6], f[7], f[8], f[10]))
        x1, y1 = xy(float(x), float(y)); x2, y2 = xy(float(x) + float(w), float(y) + float(h))
        dr.rectangle([x1, y1, x2, y2], outline=color(col), fill=color(fill), width=max(1, round(float(sw) * S)))
        return
    if sh.startswith("PL~"):
        f = sh.split("~"); n = list(map(float, f[1].split()))
        line(list(zip(n[::2], n[1::2])), color(f[2]), float(f[3]))
        return
    if sh.startswith("PG~"):
        f = sh.split("~"); n = list(map(float, f[1].split()))
        pts = [xy(a, b) for a, b in zip(n[::2], n[1::2])]
        fill = color(f[5]); outline = color(f[2])
        if fill:
            dr.polygon(pts, fill=fill)
        if outline:
            dr.line(pts + [pts[0]], fill=outline, width=max(1, round(float(f[3]) * S)))
        return
    if sh.startswith("P~"):
        a = sh.split("^^")
        path = a[2].split("~")[0]
        m = re.match(r"M\s+(-?[\d.]+)\s+(-?[\d.]+)\s+([hv])\s+(-?[\d.]+)", path)
        if m:
            x, y, d, q = float(m.group(1)), float(m.group(2)), m.group(3), float(m.group(4))
            x2, y2 = (x + q, y) if d == "h" else (x, y + q)
            line([(x, y), (x2, y2)], "#7A0000", 1.3)
        for part in a[3:5]:
            f = part.split("~")
            if len(f) >= 9 and f[0] == "1":
                x, y, val, anch = float(f[1]), float(f[2]), f[4], f[5]
                col = f[8] if f[8].startswith("#") else "#7A0000"
                text(x, y, val, 6.5, col, False, anch)
        return
    if sh.startswith("O~"):
        f = sh.split("~"); x, y = xy(float(f[1]), float(f[2])); c = color(f[-2])
        r = 4 * S
        dr.line([(x - r, y - r), (x + r, y + r)], fill=c, width=S)
        dr.line([(x + r, y - r), (x - r, y + r)], fill=c, width=S)
        return
    raise ValueError(sh[:80])


def main():
    j = json.loads(RAW.read_text(encoding="utf-8"))
    for sh in j["schematics"][0]["dataStr"]["shape"]:
        if sh.startswith("LIB~"):
            for part in sh.split("#@$")[1:]:
                sub(part)
        elif sh.startswith("W~"):
            f = sh.split("~"); n = list(map(float, f[1].split()))
            line(list(zip(n[::2], n[1::2])), "#008800", 1.2)
        elif sh.startswith("L~"):
            f = sh.split("~")
            line([(float(f[1]), float(f[2])), (float(f[3]), float(f[4]))], color(f[5]), float(f[6]))
        elif sh.startswith("N~"):
            f = sh.split("~")
            x, y, value, anchor = float(f[8]), float(f[9]), f[5], f[7]
            text(x, y, value, 8.0, f[4], False, anchor)
        else:
            sub(sh)
    img.save(OUT, optimize=True)
    print(f"rendered {OUT} {img.size}")


if __name__ == "__main__":
    main()
