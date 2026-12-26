#!/usr/bin/env python3
"""Generate an editable EasyEDA Standard (6.5.61) schematic source file.

The native format is a list of tiled strings.  This builder intentionally uses
only primitives that were round-tripped through the Standard editor while
building this project.  Text coordinates below are in a top-down "layout"
space; the native y coordinate is shifted by -PAGE_H.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "raw-generated.json"
LAYOUT_SCALE = 1.4
LOGICAL_W, LOGICAL_H = 1700, 1570
PAGE_W, PAGE_H = round(LOGICAL_W * LAYOUT_SCALE), round(LOGICAL_H * LAYOUT_SCALE)
PROJECT_TITLE = "Air780EGG 双路供电管理与 PT7 电量监视"
RED = "#A00000"
LEDGREEN = "#009A44"
LEDAMBER = "#D97706"


class Ids:
    def __init__(self) -> None:
        self.n = 1000

    def __call__(self, prefix: str = "gge") -> str:
        self.n += 1
        return f"{prefix}{self.n:x}"


@dataclass
class Pin:
    number: str
    name: str
    side: str
    ox: float
    oy: float
    length: float = 20
    show_name: bool = False


@dataclass
class Part:
    ref: str
    value: str
    kind: str
    x: float
    y: float
    footprint: str
    mpn: str = ""
    manufacturer: str = ""
    lcsc: str = ""
    width: float = 0
    height: float = 0
    pins: list[Pin] = field(default_factory=list)
    gid: str = ""
    node: object = None

    @property
    def left(self) -> float:
        return self.x - self.width / 2

    @property
    def top(self) -> float:
        return self.y - self.height / 2


parts: dict[str, Part] = {}
net_map: dict[str, dict[str, str]] = {}
ids = Ids()


def add(part: Part) -> Part:
    assert part.ref not in parts, part.ref
    part.gid = ids()
    parts[part.ref] = part
    return part


def two_pin(ref: str, value: str, kind: str, x: float, y: float, footprint: str,
            mpn: str = "", manufacturer: str = "", lcsc: str = "", width: float = 40,
            height: float = 14) -> Part:
    p = Part(ref, value, kind, x, y, footprint, mpn, manufacturer, lcsc, width, height)
    ep = {"R": 30, "C": 30, "CPOL": 30, "L": 45, "F": 30, "D": 30, "ZENER": 30, "LED": 30, "SW": 30}[kind]
    pl = {"R": 10, "C": 10, "CPOL": 10, "L": 15, "F": 10, "D": 22, "ZENER": 22, "LED": 22, "SW": 18}[kind]
    p.pins = [Pin("1", "1", "left", -ep, 0, pl), Pin("2", "2", "right", ep, 0, pl)]
    return add(p)


def ic(ref: str, value: str, x: float, y: float, w: float, h: float, footprint: str,
       left: list[tuple[str, str]], right: list[tuple[str, str]], mpn: str = "",
       manufacturer: str = "", lcsc: str = "") -> Part:
    p = Part(ref, value, "IC", x, y, footprint, mpn, manufacturer, lcsc, w, h)
    for row, (num, name) in enumerate(left):
        p.pins.append(Pin(num, name, "left", -w / 2 - 30, round(-h / 2 + 20 + row * (h - 40) / (len(left) - 1)), 30, True))
    for row, (num, name) in enumerate(right):
        p.pins.append(Pin(num, name, "right", w / 2 + 30, round(-h / 2 + 20 + row * (h - 40) / (len(right) - 1)), 30, True))
    return add(p)


def conn(ref: str, value: str, x: float, y: float, w: float, h: float, pins: list[Pin],
         footprint: str, mpn: str = "") -> Part:
    p = Part(ref, value, "CONN", x, y, footprint, mpn, "", "", w, h, pins)
    return add(p)


# ---------------------------------------------------------------------------
# Symbol construction
# ---------------------------------------------------------------------------


def shift_points(x: float, y: float, pts: list[tuple[float, float]], native_y) -> str:
    return " ".join(f"{x + a:g} {native_y(y + b):g}" for a, b in pts)


def make_pin(p: Part, pin: Pin, gid: str, ny) -> str:
    x, y = p.x + pin.ox, p.y + pin.oy
    L = pin.length
    if pin.side == "left":
        rot = "180"
        path = f"M {x:g} {ny(y):g} h {L:g}"
        nx, nnum, nname, anch_num, anch_name = x + L + 1, x + 1, x + L + 3, "end", "start"
    elif pin.side == "right":
        rot = "0"
        path = f"M {x:g} {ny(y):g} h {-L:g}"
        nx, nnum, nname, anch_num, anch_name = x - L - 1, x - 1, x - L - 3, "start", "end"
    elif pin.side == "bottom":
        rot = "90"
        path = f"M {x:g} {ny(y):g} v {-L:g}"
        nx, nnum, nname, anch_num, anch_name = x, x + 4, x + 4, "start", "start"
    else:
        raise ValueError(pin.side)
    yy = ny(y)
    py = ny(y + (L + 4 if pin.side == "bottom" else 0))
    name_y = ny(y + (L + 4 if pin.side == "bottom" else 4))
    # field 4 is pin-name visibility. Keep passive pin names hidden.
    vis = 1 if pin.show_name else 0
    cfg = f"P~show~0~{pin.number}~{x:g}~{yy:g}~{rot}~{gid}~0"
    dot = f"{x:g}~{yy:g}"
    return "^^".join([
        cfg, dot, f"{path}~#800",
        f"{vis}~{nname:g}~{name_y:g}~0~{pin.name}~{anch_name}~~~#006400",
        f"1~{nnum:g}~{yy + (15 if pin.side == 'bottom' else -4):g}~0~{pin.number}~{anch_num}~~~#800",
        f"0~{x:g}~{yy:g}",
        "0~",
    ])


def text_shape(text: str, x: float, y: float, size: str = "8pt", color: str = "#000080",
               bold: bool = False, anchor: str = "start", gid: str = "", font: str = "Arial") -> str:
    weight = "bold" if bold else "normal"
    return f"T~L~{x:g}~{y:g}~0~{color}~{font}~{size}~{weight}~normal~~comment~{text}~1~{anchor}~{gid}~0~pinpart"


def symbol_field(mark: str, text: str, x: float, ny: float, gid: str) -> str:
    """Canonical 18-field N (Value) / P (Designator) annotation inside a LIB."""
    return f"T~{mark}~{x:g}~{ny:g}~0~#000080~Arial~~~~~comment~{text}~1~start~{gid}~0~"


def make_lib(p: Part, ny) -> str:
    x, y = p.x, p.y
    w, h, kind = p.width, p.height, p.kind
    c_para = (f"package`{p.footprint}`nameAlias`Value`spicePre`{p.ref[0]}`"
              f"spiceSymbolName`{p.value}`Manufacturer Part`{p.mpn}`Manufacturer`{p.manufacturer}`"
              f"Supplier Part`{p.lcsc}`Value`{p.value}`")
    puuid = hashlib.md5(("power-supply:" + p.ref + p.value).encode()).hexdigest()
    uuid = hashlib.md5(("symbol:" + p.value + p.footprint).encode()).hexdigest()
    header = "~".join(["LIB", f"{x:g}", f"{ny(y):g}", c_para, "", "0", p.gid, puuid, uuid,
                        "0", "", "yes", "yes", "", "", ""])
    sub: list[str] = []
    # Visible value and reference labels are part of a placed EasyEDA symbol.
    if kind in ("CONN",):
        if p.ref == "J3":
            tx = x + 1
        elif p.ref in ("J4", "J5"):
            tx = x - 16
        else:
            tx = x - w / 2 + 6
        sub.append(symbol_field("N", p.value, tx, ny(y - 8), ids()))
        sub.append(symbol_field("P", p.ref, tx, ny(y + 7), ids()))
    elif kind in ("IC", "Q_PWR"):
        sub.append(symbol_field("N", p.value, x - w / 2, ny(y - h / 2 - 8), ids()))
        sub.append(symbol_field("P", p.ref, x - w / 2, ny(y - h / 2 - 19), ids()))
    else:
        # Keep long part values clear of the symbol body and pin numbers.
        vo = {"R": 13, "C": 22, "CPOL": 22, "L": 20, "F": 18, "D": 24, "ZENER": 24, "LED": 34, "SW": 25}[kind]
        ro = {"R": 25, "C": 35, "CPOL": 35, "L": 32, "F": 30, "D": 37, "ZENER": 37, "LED": 47, "SW": 37}[kind]
        tx = x - round(len(p.value) * 3.8)
        sub.append(symbol_field("N", p.value, tx, ny(y - vo), ids()))
        sub.append(symbol_field("P", p.ref, x - 18, ny(y - ro), ids()))

    def pl(points, width=1.5, color=RED, fill="none"):
        sub.append(f"PL~{shift_points(x, y, points, ny)}~{color}~{width:g}~0~{fill}~{ids()}~0")

    def rect(x0, y0, ww, hh, color=RED, width=1.5, fill="none", radius=0):
        sub.append(f"R~{x + x0:g}~{ny(y + y0):g}~{radius:g}~{radius:g}~{ww:g}~{hh:g}~{color}~{width:g}~0~{fill}~{ids()}~0~")

    if kind == "R":
        rect(-20, -7, 40, 14)
    elif kind in ("C", "CPOL"):
        # polarized capacitor is distinguished by a + mark and a thicker second plate
        pl([(-20, 0), (-4, 0)], 1.5)
        pl([(4, 0), (20, 0)], 1.5)
        pl([(-4, -12), (-4, 12)], 2.5)
        pl([(4, -12), (4, 12)], 3.2 if kind == "CPOL" else 2.5)
        if kind == "CPOL":
            sub.append(text_shape("+", x - 15, ny(y - 6), "8pt", RED, True, "start", ids()))
    elif kind == "L":
        rect(-22, -10, 44, 20)
        pl([(-30, 0), (-22, 0)], 1.5)
        pl([(22, 0), (30, 0)], 1.5)
    elif kind == "F":
        rect(-20, -8, 40, 16)
        pl([(-20, 0), (20, 0)], 1.5)
    elif kind in ("D", "ZENER"):
        # diode / zener clamp: pin 1 is left, pin 2 is right.
        sub.append(f"PG~{shift_points(x, y, [(-8, -11), (-8, 11), (6, 0)], ny)}~{RED}~1.5~0~{RED}~{ids()}~0")
        pl([(-20, 0), (-8, 0)], 1.5)
        pl([(6, 0), (20, 0)], 1.5)
        if kind == "ZENER":
            pl([(6, -11), (6, 11), (10, 14)], 2)
            pl([(6, -11), (2, -14)], 2)
        else:
            pl([(6, -11), (6, 11)], 2)
    elif kind == "LED":
        led_col = LEDGREEN if p.value == "GREEN" else LEDAMBER
        sub.append(f"PG~{shift_points(x, y, [(-8, -11), (-8, 11), (6, 0)], ny)}~{led_col}~1.5~0~{led_col}~{ids()}~0")
        pl([(-20, 0), (-8, 0)], 1.5, led_col)
        pl([(6, 0), (20, 0)], 1.5, led_col)
        pl([(6, -11), (6, 11)], 2, led_col)
        # two small light arrows above the cathode
        pl([(6, -13), (14, -20)], 1.3, "#B45309")
        pl([(14, -20), (10, -19), (13, -16), (14, -20)], 1.3, "#B45309", "#B45309")
        pl([(0, -15), (8, -22)], 1.3, "#B45309")
        pl([(8, -22), (4, -21), (7, -18), (8, -22)], 1.3, "#B45309", "#B45309")
    elif kind == "SW":
        rect(-18, -11, 36, 22)
        pl([(-20, 0), (-10, 0)], 1.5)
        pl([(10, 0), (20, 0)], 1.5)
        pl([(-10, 0), (10, -8)], 1.5)
        pl([(0, -13), (0, -7)], 1.5)
    elif kind == "Q_PWR":
        rect(-45, -32, 90, 64, "#006400")
        # channel / gate hint
        pl([(-17, -20), (-17, 20)], 1.5, "#006400")
        pl([(10, -22), (10, 22)], 1.5, "#006400")
        # body-diode hint
        pl([(-4, 8), (4, 8), (0, 1), (-4, 8)], 1.2, "#006400")
        pl([(-4, 1), (4, 1)], 1.2, "#006400")
    elif kind == "IC":
        rect(-w / 2, -h / 2, w, h, "#004B8D", 2)
    elif kind == "CONN":
        rect(-w / 2, -h / 2, w, h, "#005A9C", 1.6)
        # connector pin square markers inside the body
        for pin in p.pins:
            px, py = pin.ox, pin.oy
            if pin.side in ("left", "right") and abs(py) <= h / 2 - 2:
                s = px + (w / 2 - 8 if pin.side == "left" else -w / 2 + 8)
                rect(s - 3, py - 3, 6, 6, "#005A9C", 1, "#005A9C")
    else:
        raise ValueError(kind)
    for pin in p.pins:
        sub.append(make_pin(p, pin, ids(), ny))
    return header + "#@$" + "#@$".join(sub)


# ---------------------------------------------------------------------------
# Part list
# ---------------------------------------------------------------------------

# --- input protection -------------------------------------------------------
conn("J1", "CAR IN", 85, 175, 78, 60, [Pin("1", "+", "right", 39 + 20, -13), Pin("2", "G", "right", 39 + 20, 13)], "CONN-TB-5.08mm-2P", "2-pin 5.08mm terminal block")
conn("J2", "PT7 IN", 85, 365, 78, 60, [Pin("1", "+", "right", 39 + 20, -13), Pin("2", "G", "right", 39 + 20, 13)], "CONN-TB-5.08mm-2P", "2-pin 5.08mm terminal block")
two_pin("F1", "1.5A T", "F", 280, 175, "FUSE-SMD-2410", "", "")
two_pin("F2", "1.5A T", "F", 280, 365, "FUSE-SMD-2410", "", "")
two_pin("D3", "SMBJ16CA", "D", 300, 250, "SMB (DO-214AA)", "SMBJ16CA", "Littelfuse", "", 22, 22)
two_pin("D4", "SMBJ16CA", "D", 300, 440, "SMB (DO-214AA)", "SMBJ16CA", "Littelfuse", "", 22, 22)
two_pin("D1", "BZX84C12", "ZENER", 600, 250, "SOT-23", "BZX84C12", "Nexperia")
two_pin("D2", "BZX84C12", "ZENER", 600, 440, "SOT-23", "BZX84C12", "Nexperia")
two_pin("R_G1", "100k", "R", 390, 310, "R0603", "0603WAF1003T5E", "UNI-ROYAL", "C25803")
two_pin("R_G2", "100k", "R", 180, 480, "R0603", "0603WAF1003T5E", "UNI-ROYAL", "C25803")

for ref, x, y, gnet in [("Q1", 470, 175, "GATE_CAR"), ("Q2", 470, 365, "GATE_PT")]:
    q = Part(ref, "IRF4905P", "Q_PWR", x, y, "TO-220AB", "IRF4905PBF", "Infineon", "", 90, 64)
    q.pins = [Pin("2", "D", "left", -65, 0, 20, True), Pin("3", "S", "right", 65, 0, 20, True),
              Pin("1", "G", "bottom", 0, 52, 20, True)]
    add(q)

# --- power mux -------------------------------------------------------------
u1 = ic("U1", "TPS2121RUXR", 790, 315, 220, 260, "VQFN-HR-12 (RUX)",
        [("7", "IN1"), ("2", "IN2"), ("6", "PR1"), ("3", "CP2"), ("5", "OV1"), ("4", "OV2")],
        [("1", "OUT"), ("8", "OUT"), ("9", "ST"), ("10", "ILIM"), ("11", "SS"), ("12", "GND")],
        "TPS2121RUXR", "Texas Instruments", "C485916")

for ref, val, x, y, fp, mpn, mfr, lcsc in [
    ("R_PR1_T", "510k", 490, 500, "R0603", "RC0603FR-07510KL", "Yageo", ""),
    ("R_PR1_B", "100k", 490, 565, "R0603", "0603WAF1003T5E", "UNI-ROYAL", "C25803"),
    ("R_CP2_T", "590k", 670, 500, "R0603", "RC0603FR-07590KL", "Yageo", ""),
    ("R_CP2_B", "100k", 670, 565, "R0603", "0603WAF1003T5E", "UNI-ROYAL", "C25803"),
    ("R_OV1_T", "845k", 850, 500, "R0603", "RC0603FR-07845KL", "Yageo", ""),
    ("R_OV1_B", "49.9k", 850, 565, "R0603", "RC0603FR-0749K9L", "Yageo", ""),
    ("R_OV2_T", "681k", 1030, 500, "R0603", "RC0603FR-07681KL", "Yageo", ""),
    ("R_OV2_B", "49.9k", 1030, 565, "R0603", "RC0603FR-0749K9L", "Yageo", ""),
]:
    two_pin(ref, val, "R", x, y, fp, mpn, mfr, lcsc)
for ref, val, x, y, fp, mpn in [("C_CP2", "100pF", 670, 630, "C0603", "CL10C101JB8NNNC"), ("C_OV1", "10nF", 850, 630, "C0603", "CL10B103KB8NNNC"), ("C_OV2", "10nF", 1030, 630, "C0603", "CL10B103KB8NNNC")]:
    two_pin(ref, val, "C", x, y, fp, mpn, "Samsung", "")

two_pin("R_ST", "100k", "R", 1160, 260, "R0603", "0603WAF1003T5E", "UNI-ROYAL", "C25803")
two_pin("R_ILIM", "44.2k", "R", 1160, 335, "R0603", "RC0603FR-0744K2L", "Yageo", "")
two_pin("C_SS", "100nF", "C", 1160, 405, "C0603", "CL10B104KB8NNNC", "Samsung", "C1591")
two_pin("C_MUX1", "100uF/25V", "CPOL", 1410, 180, "CAP-SMD-6.3x7.7", "25SVPF100M", "Panasonic", "", 40, 24)
two_pin("C_MUX2", "10uF/25V", "C", 1410, 240, "C1206", "TMK316AB7106KL-T", "Taiyo Yuden", "", 40, 24)
two_pin("C_MUX3", "100nF/50V", "C", 1410, 300, "C0603", "CL10B104KB8NNNC", "Samsung", "C1591")

# --- 5 V USB buck -----------------------------------------------------------
u2 = ic("U2", "TPS62933DRLR", 1310, 480, 180, 220, "SOT-583-8 (DRL)",
        [("1", "RT"), ("2", "EN"), ("3", "VIN"), ("4", "GND")],
        [("5", "SW"), ("6", "BST"), ("7", "SS"), ("8", "FB")],
        "TPS62933DRLR", "Texas Instruments", "")

two_pin("L1", "6.8uH", "L", 1570, 405, "IND-SMD-7070", "74439346068", "Wurth Elektronik", "", 44, 20)
two_pin("C_BST", "100nF", "C", 600, 665, "C0603", "CL10B104KB8NNNC", "Samsung", "C1591")
two_pin("C_BUCK_SS", "100nF", "C", 760, 665, "C0603", "CL10B104KB8NNNC", "Samsung", "C1591")
two_pin("R_EN_T", "511k", "R", 920, 665, "R0603", "RC0603FR-07511KL", "Yageo", "")
two_pin("R_EN_B", "80.6k", "R", 1080, 665, "R0603", "RC0603FR-0780K6L", "Yageo", "")
two_pin("R_FB_T", "52.3k", "R", 1545, 665, "R0603", "RC0603FR-0752K3L", "Yageo", "")
two_pin("R_FB_B", "10k", "R", 1545, 725, "R0603", "0603WAF1002T5E", "UNI-ROYAL", "C25804")
two_pin("C_IN1", "10uF/35V", "C", 600, 725, "C1206", "CL31B106KBHNNNE", "Samsung", "", 40, 24)
two_pin("C_IN2", "100nF/50V", "C", 760, 725, "C0603", "CL10B104KB8NNNC", "Samsung", "C1591")
two_pin("C_OUT1", "22uF/10V", "C", 920, 725, "C1206", "GRM31CR61A226KE19L", "Murata", "", 40, 24)
two_pin("C_OUT2", "22uF/10V", "C", 1080, 725, "C1206", "GRM31CR61A226KE19L", "Murata", "", 40, 24)
two_pin("C_OUT3", "100nF/16V", "C", 1240, 725, "C0603", "CL10B104KO8NNNC", "Samsung", "", 40, 24)
conn("J3", "USB 5V", 1600, 175, 76, 120,
     [Pin("1", "VBUS", "left", -38 - 20, -30), Pin("2", "D-", "left", -38 - 20, -10),
      Pin("3", "D+", "left", -38 - 20, 10), Pin("4", "GND", "left", -38 - 20, 30)],
     "USB-A-RCPT-4PTH", "USB-A 5V power-only receptacle")

# --- low-power monitor ------------------------------------------------------
u3 = ic("U3", "ATtiny84A-PU", 360, 980, 220, 240, "DIP-14 (PDIP)",
        [("1", "VCC"), ("2", "PB0"), ("3", "PB1"), ("4", "PB3/RESET"), ("5", "PB2"), ("6", "PA7"), ("7", "PA6")],
        [("14", "GND"), ("13", "PA0"), ("12", "PA1"), ("11", "PA2"), ("10", "PA3"), ("9", "PA4"), ("8", "PA5")],
        "ATtiny84A-PU", "Microchip", "")

two_pin("R_RST", "10k", "R", 120, 1115, "R0603", "0603WAF1002T5E", "UNI-ROYAL", "C25804")
two_pin("C_MCU1", "100nF", "C", 120, 1170, "C0603", "CL10B104KB8NNNC", "Samsung", "C1591")
two_pin("C_MCU2", "10uF/10V", "C", 120, 1220, "C0603", "CL10A106KP8NNNC", "Samsung", "")

two_pin("R_LED_CAR", "15k", "R", 720, 880, "R0603", "RC0603FR-0715KL", "Yageo", "")
two_pin("R_LED_PT", "15k", "R", 720, 940, "R0603", "RC0603FR-0715KL", "Yageo", "")
led1 = two_pin("D_CAR", "GREEN", "LED", 900, 880, "LED0603", "KT-0603G", "Kingbright", "", 40, 22)
led2 = two_pin("D_PT", "AMBER", "LED", 900, 940, "LED0603", "KT-0603Y", "Kingbright", "", 40, 22)
# make LEDs visibly green / amber through overridden glyph colours in their LIB later

two_pin("R_VCAR1", "1.8M", "R", 720, 1030, "R0603", "RC0603FR-071M8L", "Yageo", "")
two_pin("R_VCAR2", "390k", "R", 720, 1095, "R0603", "RC0603FR-07390KL", "Yageo", "")
two_pin("C_VCAR", "100nF", "C", 720, 1160, "C0603", "CL10B104KB8NNNC", "Samsung", "C1591")
two_pin("R_VPT1", "1.8M", "R", 920, 1030, "R0603", "RC0603FR-071M8L", "Yageo", "")
two_pin("R_VPT2", "390k", "R", 920, 1095, "R0603", "RC0603FR-07390KL", "Yageo", "")
two_pin("C_VPT", "100nF", "C", 920, 1160, "C0603", "CL10B104KB8NNNC", "Samsung", "C1591")
two_pin("SW1", "KEY", "SW", 1080, 880, "SW-SMD-3x4", "Tactile switch SPST-NO", "")
two_pin("C_KEY", "100nF", "C", 1080, 945, "C0603", "CL10B104KB8NNNC", "Samsung", "C1591")

qd = Part("Q5", "AO3401", "Q_PWR", 1330, 880, "SOT-23", "AO3401", "Alpha & Omega", "C727156", 90, 64)
qd.pins = [Pin("3", "D", "left", -65, 0, 20, True), Pin("2", "S", "right", 65, 0, 20, True),
           Pin("1", "G", "bottom", 0, 52, 20, True)]
add(qd)
two_pin("R_DISP_PU", "100k", "R", 1320, 1000, "R0603", "0603WAF1003T5E", "UNI-ROYAL", "C25803")
two_pin("C_DISP1", "10uF/10V", "C", 1290, 1070, "C0603", "CL10A106KP8NNNC", "Samsung", "")
two_pin("C_DISP2", "100nF", "C", 1290, 1130, "C0603", "CL10B104KB8NNNC", "Samsung", "C1591")
two_pin("R_DIO_SER", "1k", "R", 1570, 1020, "R0603", "0603WAF1001T5E", "UNI-ROYAL", "C21190")
two_pin("R_CLK_SER", "1k", "R", 1570, 1090, "R0603", "0603WAF1001T5E", "UNI-ROYAL", "C21190")
conn("J5", "TM1637", 1620, 870, 80, 100,
     [Pin("1", "VCC", "left", -40 - 20, -30), Pin("2", "GND", "left", -40 - 20, -10),
      Pin("3", "CLK", "left", -40 - 20, 10), Pin("4", "DIO", "left", -40 - 20, 30)],
     "CONN-1x4-2.54mm", "TM1637 4-digit LED display module (5 V, onboard pull-ups)")
conn("J4", "ISP 6P", 1540, 1200, 110, 120,
     [Pin("1", "MISO", "left", -55 - 20, -35), Pin("3", "SCK", "left", -55 - 20, 0), Pin("5", "RESET", "left", -55 - 20, 35),
      Pin("2", "VCC", "right", 55 + 20, -35), Pin("4", "MOSI", "right", 55 + 20, 0), Pin("6", "GND", "right", 55 + 20, 35)],
     "AVR-ISP-6P-2.54mm", "2x3 AVR ISP header")


# ---------------------------------------------------------------------------
# Nets.  Every connected symbol pin gets a short wire and a net label.
# ---------------------------------------------------------------------------
nets: dict[str, dict[str, str]] = {
    "J1": {"1": "CAR_IN", "2": "GND"},
    "J2": {"1": "PT_IN", "2": "GND"},
    "F1": {"1": "CAR_IN", "2": "CAR_F"},
    "F2": {"1": "PT_IN", "2": "PT_F"},
    "D3": {"1": "CAR_F", "2": "GND"},
    "D4": {"1": "PT_F", "2": "GND"},
    "Q1": {"2": "CAR_F", "3": "CAR_OK", "1": "GATE_CAR"},
    "Q2": {"2": "PT_F", "3": "PT_OK", "1": "GATE_PT"},
    "D1": {"1": "GATE_CAR", "2": "CAR_OK"},
    "D2": {"1": "GATE_PT", "2": "PT_OK"},
    "R_G1": {"1": "GND", "2": "GATE_CAR"},
    "R_G2": {"1": "GND", "2": "GATE_PT"},
    "U1": {"7": "CAR_OK", "2": "PT_OK", "6": "PR1", "3": "CP2", "5": "OV1", "4": "OV2",
           "1": "VMUX", "8": "VMUX", "9": "ST_CAR", "10": "ILIM", "11": "SS", "12": "GND"},
    "R_PR1_T": {"1": "CAR_OK", "2": "PR1"}, "R_PR1_B": {"1": "PR1", "2": "GND"},
    "R_CP2_T": {"1": "PT_OK", "2": "CP2"}, "R_CP2_B": {"1": "CP2", "2": "GND"}, "C_CP2": {"1": "CP2", "2": "GND"},
    "R_OV1_T": {"1": "CAR_OK", "2": "OV1"}, "R_OV1_B": {"1": "OV1", "2": "GND"}, "C_OV1": {"1": "OV1", "2": "GND"},
    "R_OV2_T": {"1": "PT_OK", "2": "OV2"}, "R_OV2_B": {"1": "OV2", "2": "GND"}, "C_OV2": {"1": "OV2", "2": "GND"},
    "R_ST": {"1": "ST_CAR", "2": "V5"}, "R_ILIM": {"1": "ILIM", "2": "GND"}, "C_SS": {"1": "SS", "2": "GND"},
    "C_MUX1": {"1": "VMUX", "2": "GND"}, "C_MUX2": {"1": "VMUX", "2": "GND"}, "C_MUX3": {"1": "VMUX", "2": "GND"},
    "U2": {"1": None, "2": "B_EN", "3": "VMUX", "4": "GND", "5": "SW", "6": "BST", "7": "B_SS", "8": "FB"},
    "L1": {"1": "SW", "2": "V5"},
    "C_BST": {"1": "BST", "2": "SW"}, "C_BUCK_SS": {"1": "B_SS", "2": "GND"},
    "R_EN_T": {"1": "VMUX", "2": "B_EN"}, "R_EN_B": {"1": "B_EN", "2": "GND"},
    "R_FB_T": {"1": "V5", "2": "FB"}, "R_FB_B": {"1": "FB", "2": "GND"},
    "C_IN1": {"1": "VMUX", "2": "GND"}, "C_IN2": {"1": "VMUX", "2": "GND"},
    "C_OUT1": {"1": "V5", "2": "GND"}, "C_OUT2": {"1": "V5", "2": "GND"}, "C_OUT3": {"1": "V5", "2": "GND"},
    "J3": {"1": "V5", "2": None, "3": None, "4": "GND"},
    "U3": {"1": "V5", "2": None, "3": "LP_K", "4": "RESET", "5": "ST_CAR", "6": "DISP_EN", "7": "ISP_MOSI",
           "14": "GND", "13": "ADC_CAR", "12": "ADC_PT7", "11": "LC_K", "10": "KEY_N", "9": "ISP_SCK", "8": "ISP_MISO"},
    "R_RST": {"1": "V5", "2": "RESET"}, "C_MCU1": {"1": "V5", "2": "GND"}, "C_MCU2": {"1": "V5", "2": "GND"},
    "R_LED_CAR": {"1": "V5", "2": "LC_A"}, "R_LED_PT": {"1": "V5", "2": "LP_A"},
    "D_CAR": {"1": "LC_A", "2": "LC_K"}, "D_PT": {"1": "LP_A", "2": "LP_K"},
    "R_VCAR1": {"1": "CAR_OK", "2": "ADC_CAR"}, "R_VCAR2": {"1": "ADC_CAR", "2": "GND"}, "C_VCAR": {"1": "ADC_CAR", "2": "GND"},
    "R_VPT1": {"1": "PT_OK", "2": "ADC_PT7"}, "R_VPT2": {"1": "ADC_PT7", "2": "GND"}, "C_VPT": {"1": "ADC_PT7", "2": "GND"},
    "SW1": {"1": "KEY_N", "2": "GND"}, "C_KEY": {"1": "KEY_N", "2": "GND"},
    "Q5": {"3": "V5_DISP", "2": "V5", "1": "DISP_EN"}, "R_DISP_PU": {"1": "V5", "2": "DISP_EN"},
    "C_DISP1": {"1": "V5_DISP", "2": "GND"}, "C_DISP2": {"1": "V5_DISP", "2": "GND"},
    "R_DIO_SER": {"1": "ISP_MISO", "2": "DISP_DIO"}, "R_CLK_SER": {"1": "ISP_SCK", "2": "DISP_CLK"},
    "J5": {"1": "V5_DISP", "2": "GND", "3": "DISP_CLK", "4": "DISP_DIO"},
    "J4": {"1": "ISP_MISO", "3": "ISP_SCK", "5": "RESET", "2": "V5", "4": "ISP_MOSI", "6": "GND"},
}
assert set(nets) == set(parts), (set(parts) - set(nets), set(nets) - set(parts))
for ref, part in parts.items():
    assert {p.number for p in part.pins} == set(nets[ref]), (ref, [p.number for p in part.pins], nets[ref])

# Spread the symbols out on the larger sheet without scaling their glyphs.
# Extra 25 units below the header gives the top-row designators breathing room.
for _p in parts.values():
    _monitor_offset = 60 if _p.y >= 780 else 0
    _p.x *= LAYOUT_SCALE
    _p.y = (_p.y + 25 + _monitor_offset) * LAYOUT_SCALE


def native_y(y: float) -> float:
    return y - PAGE_H


def build() -> tuple[dict, list[str]]:
    # Self-contained EasyEDA Standard project source skeleton (6.5.61).  We
    # intentionally replace the stock A4 frame with a roomier custom sheet.
    ds = {
        "head": {"docType": "1", "editorVersion": "6.5.61", "newgId": True,
                 "c_para": {"Prefix Start": "1"}, "c_spiceCmd": None},
        "canvas": "CA~1000~1000~#FFFFFF~yes~#CCCCCC~5~1000~1000~line~5~pixel~5~0~0",
        "shape": [],
        "BBox": {"x": 0, "y": -PAGE_H, "width": PAGE_W, "height": PAGE_H},
        "colors": {},
    }
    base = {
        "editorVersion": "6.5.61", "docType": "5", "title": PROJECT_TITLE,
        "description": "12 V car accessory priority / PowerTank 7 backup, 5 V USB output, low-power source LEDs and button-gated SOC estimate. Schematic only; stock PT7 charging is manual CHA and cannot run concurrently with output.",
        "colors": {},
        "schematics": [{"docType": "1", "title": "POWER + GAUGE",
                        "description": "Air780EGG power manager Rev 1.0", "dataStr": ds}],
    }
    shape = ds["shape"]

    # Board frame and drawing-sheet furniture (plain native primitives).
    def top_line(x1, y1, x2, y2, color="#334155", width=1):
        shape.append(f"L~{x1*LAYOUT_SCALE:g}~{native_y(y1*LAYOUT_SCALE):g}~{x2*LAYOUT_SCALE:g}~{native_y(y2*LAYOUT_SCALE):g}~{color}~{width}~0~none~{ids()}~0")

    def top_rect(x, y, w, h, color="#334155", width=1.5, fill="none"):
        k = LAYOUT_SCALE
        shape.append(f"R~{x*k:g}~{native_y(y*k):g}~~~{w*k:g}~{h*k:g}~{color}~{width}~0~{fill}~{ids()}~0~")

    def top_text(text, x, y, size="9pt", color="#172B4D", bold=False, anchor="start", font="Arial"):
        shape.append(text_shape(text, x * LAYOUT_SCALE, native_y(y * LAYOUT_SCALE), size, color, bold, anchor, ids(), font))

    top_rect(14, 14, 1672, 1542, "#0F172A", 2)
    top_rect(24, 106, 1652, 806, "#64748B", 1)
    top_rect(24, 940, 1652, 608, "#64748B", 1)
    top_text("Air780EGG  AUTOMATIC POWER MANAGER  +  PT7 LOW-POWER GAUGE", 38, 48, "18pt", "#0F172A", True)
    top_text("SCHEMATIC  |  REV 1.0  |  2026-12-23  |  SHEET 1/1  |  DESIGNED IN EASYEDA STANDARD 6.5.61", 1658, 46, "10pt", "#334155", False, "end")
    top_text("IMPORTANT — Stock PowerTank 7 cannot charge and supply a load at the same time (switch CHA vs ON).", 38, 73, "11pt", "#B91C1C", True)
    top_text("This board automates 5 V load backup and gauges PT7 voltage. It does NOT automate PT7 charging; charging stays a deliberate manual CHA step (see README).", 38, 91, "9pt", "#7F1D1D")
    top_text("1  /  AUTOMATIC 12 V PRIORITY POWER PATH  +  5 V / USB BUCK", 40, 130, "13pt", "#0B3B8C", True)
    top_text("CAR +12V ACCESSORY  →  priority IN1", 42, 153, "8pt", "#166534", True)
    top_text("PT7 12V OUTPUT (switch ON)  →  backup IN2", 42, 343, "8pt", "#9A3412", True)

    # Build placed symbols, stubs and names.
    for p in parts.values():
        shape.append(make_lib(p, native_y))
    for ref, p in parts.items():
        for pin in p.pins:
            net = nets[ref][pin.number]
            x, y = p.x + pin.ox, p.y + pin.oy
            ny = native_y(y)
            if net is None:
                # Intentional no-connect cross.
                s = 4
                shape.append(f"O~{x:g}~{ny:g}~{ids()}~M{x-s:g},{ny-s:g} L{x+s:g},{ny+s:g} M{x+s:g},{ny-s:g} L{x-s:g},{ny+s:g}~#DC2626~0")
                continue
            stub = 20
            if pin.side == "right":
                x2, y2 = x + stub, ny
                shape.append(f"W~{x:g} {ny:g} {x2:g} {y2:g}~#008800~1~0~none~{ids()}~0")
                shape.append(f"N~{x2:g}~{y2:g}~0~#0033CC~{net}~{ids()}~start~{x2+2:g}~{y2+3:g}~Arial~8pt~0")
            elif pin.side == "left":
                x2, y2 = x - stub, ny
                shape.append(f"W~{x:g} {ny:g} {x2:g} {y2:g}~#008800~1~0~none~{ids()}~0")
                shape.append(f"N~{x2:g}~{y2:g}~0~#0033CC~{net}~{ids()}~end~{x2-2:g}~{y2+3:g}~Arial~8pt~0")
            elif pin.side == "bottom":
                x2, y2 = x, ny + stub
                shape.append(f"W~{x:g} {ny:g} {x2:g} {y2:g}~#008800~1~0~none~{ids()}~0")
                shape.append(f"N~{x2:g}~{y2:g}~0~#0033CC~{net}~{ids()}~start~{x2+4:g}~{y2+4:g}~Arial~8pt~0")
            else:
                raise ValueError(pin.side)

    # Functional annotations live in quiet bands below the symbols.
    power_notes = [
        ("# U1 TPS2121RUXR — XCOMP priority mux: PR1 > CP2 selects CAR (IN1); otherwise valid PT7 (IN2) supplies VMUX.", "#334155"),
        ("# U1 thresholds, nominal: CAR preferred down to ~11.1 V while PT7=12.6 V (threshold tracks PT7); OV1≈19.0 V; OV2≈15.5 V; ILIM≈2.5 A.", "#0B3B8C"),
        ("# Q1/Q2 IRF4905P are reverse-blocking P-FETs: drain upstream, source downstream. R_G 100k returns gate to GND. D1/D2 BZX84C12 clamp VGS; D3/D4 SMBJ16CA.", "#334155"),
        ("# U2 TPS62933DRLR is a PFM synchronous buck, fSW≈500 kHz (RT floating). L1=6.8 uH. FB=0.80 V and R_FB 52.3k/10k set VOUT=4.98 V. EN UVLO≈8 V start / 7 V stop.", "#0B3B8C"),
        ("# C_BST is the bootstrap capacitor from BST to SW (not GND). C_BUCK_SS sets soft start. C_IN1..3 and C_OUT1..3 are local MLCC banks; keep the PCB hot loop very short.", "#334155"),
        ("# +5 V → USB-A VBUS, a power-only output (2 A continuous class; Air780 transmit bursts rely on the radio board's local reservoir). USB D− / D+ are deliberately NC.", "#334155"),
        ("# NOT A BATTERY CHARGER: stock PT7 charging needs its DC input lead and selector at CHA; CHA disables the 12 V output. Charging is a separate manual step — never simultaneous with backup.", "#B91C1C"),
        ("# Front end targets a clamped 12 V accessory bus; not qualified for ISO 7637 load dump or production automotive release. Schematic only — bench validation is required.", "#B91C1C"),
    ]
    for i, (s, col) in enumerate(power_notes):
        top_text(s, 40, 787 + i * 14.2, "8pt", col)

    top_text("2  /  ULTRA-LOW-POWER MONITOR  —  ATtiny84A + BUTTON-GATED 4-DIGIT TM1637", 40, 929, "13pt", "#0B3B8C", True)
    monitor_notes = [
        ("# U3 ATtiny84A-PU: VCC=+5 V. ADC0 (PA0) measures CAR_OK; ADC1 (PA1) measures PT7_OK. Each input uses a 1.8 M / 390 k divider (ratio 0.1781) with 100 nF at the pin.", "#334155"),
        ("# Examples: CAR_OK 14.4 V → PA0 2.56 V; PT7_OK 12.60 V → PA1 2.24 V. Divider current is only ~5..7 uA per rail. Firmware oversamples the 10-bit ADC for the SOC estimate.", "#334155"),
        ("# R_ST=100 k pulls U1 ST up to +5 V. ST HIGH = CAR/IN1 selected; ST LOW = PT7/IN2 supplies the load. U3 reads ST on PB2 and updates the two indicator LEDs.", "#334155"),
        ("# D_CAR (green) ON = CAR supplies VMUX. D_PT (amber) ON = PT7 supplies VMUX. LEDs are active-low, sunk by PA2/PB1 at ≈0.2 mA each. Both off only when the entire board is unpowered.", "#166534"),
        ("# KEY (PA3, internal pull-up; 100 nF debounce) wakes U3 for ≈8 s and enables the TM1637 via Q5. In sleep: ATtiny power-down, LEDs retain their state, display rail is switched OFF.", "#334155"),
        ("# The percentage is only a voltage-based PT7 estimate from an AGM-like OCV table. It reads high just after charging, is pessimistic under heavy load, and is NOT a coulomb-counting fuel gauge.", "#9A3412"),
        ("# Q5 AO3401 P-FET high-side switch: S=+5 V, D=+5 V_DISP, G=DISP_EN. R_DISP_PU=100 k holds it OFF. R_DIO_SER / R_CLK_SER=1 k isolate the display from ISP pins PA4/PA5.", "#334155"),
        ("# J4 = AVR ISP (MISO=PA5, MOSI=PA6, SCK=PA4, RESET=PB3). The TM1637 module needs ≈10 k pull-ups on CLK/DIO to V5_DISP (most 4-digit modules include them — verify the purchased module).", "#334155"),
        ("# Filled squares mark header pins. Equal label text = same net. GND is common negative. Footprints are suggestions; PCB is not laid out. Some symbols are custom parts authored for this project.", "#475569"),
    ]
    for i, (s, col) in enumerate(monitor_notes):
        top_text(s, 40, 1322 + i * 16, "8pt", col)

    ds["shape"] = shape
    return base, shape


def validate(project: dict, shape: list[str]) -> None:
    all_ids: list[str] = []
    for s in shape:
        if s.startswith("LIB~"):
            all_ids.append(s.split("~")[6])
            for q in s.split("#@$")[1:]:
                m = re.findall(r"~((?:gge|rep)[0-9a-f]+)~0", q)
                all_ids.extend(m)
        elif s[:2] in ("W~", "N~", "T~", "R~", "L~", "O~"):
            # gid is the field just before the final locked field(s).
            for tok in s.split("~"):
                if re.fullmatch(r"gge[0-9a-f]+", tok):
                    all_ids.append(tok)
                    break
    dup = [(k, v) for k, v in Counter(all_ids).items() if v > 1]
    if dup:
        raise AssertionError(f"duplicate gIds: {dup[:5]}")
    print(f"parts={len(parts)} symbols={len(parts)} shapes={len(shape)} ids={len(all_ids)} -> {OUT.name} ({len(json.dumps(project, ensure_ascii=False, separators=(',', ':'))):,} chars)")


def bom() -> list[dict[str, str]]:
    """Procurement view grouped like the BOM exported by EasyEDA Standard."""
    groups: dict[tuple[str, str, str, str, str], list[str]] = {}
    for p in parts.values():
        groups.setdefault((p.value, p.mpn, p.manufacturer, p.footprint, p.lcsc), []).append(p.ref)
    rows = []
    for (value, mpn, manufacturer, footprint, lcsc), refs in groups.items():
        rows.append({"quantity": str(len(refs)), "value": value, "MPN": mpn, "manufacturer": manufacturer,
                     "LCSC": lcsc, "footprint": footprint, "references": ", ".join(refs)})
    return rows


def main() -> None:
    project, shape = build()
    validate(project, shape)
    OUT.parent.mkdir(exist_ok=True)
    text = json.dumps(project, ensure_ascii=False, separators=(",", ":"))
    OUT.write_text(text, encoding="utf-8")
    with (ROOT / "BOM.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["quantity", "value", "MPN", "manufacturer", "LCSC", "footprint", "references"])
        w.writeheader(); w.writerows(bom())
    (OUT.parent / "design-model.json").write_text(json.dumps({"page": [PAGE_W, PAGE_H], "parts": [vars(p) for p in parts.values()], "nets": nets}, ensure_ascii=False, indent=2, default=lambda x: vars(x)), encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
