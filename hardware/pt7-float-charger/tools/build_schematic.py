#!/usr/bin/env python3
"""Generate the Rev1.0 PT7 AGM float-charger schematic for EasyEDA Standard.

Native EasyEDA JSON is a list of tilde-delimited shape strings.  This script
creates custom symbols and named-net wiring, then writes an importable project
source to build/raw-generated.json.  The version saved back from EDA is kept
separately as the delivered canonical native file.
"""
from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "raw-generated.json"
LAYOUT_SCALE = 1.4
LOGICAL_W, LOGICAL_H = 2200, 1750
PAGE_W, PAGE_H = round(LOGICAL_W * LAYOUT_SCALE), round(LOGICAL_H * LAYOUT_SCALE)
PROJECT_TITLE = "PT7 铅酸电池 12V 浮充充电器 Rev1.0"
RED = "#A00000"


class Ids:
    def __init__(self) -> None:
        self.n = 1000

    def __call__(self) -> str:
        self.n += 1
        return f"gge{self.n:x}"


ids = Ids()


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


parts: dict[str, Part] = {}
net_map: dict[str, dict[str, str]] = {}


def add(p: Part) -> Part:
    assert p.ref not in parts, p.ref
    p.gid = ids()
    parts[p.ref] = p
    return p


def two(ref: str, value: str, kind: str, x: float, y: float, footprint: str,
        mpn: str = "", manufacturer: str = "", lcsc: str = "") -> Part:
    ep = {"R": 30, "C": 30, "CPOL": 30, "L": 45, "F": 30, "D": 30, "ZENER": 30}[kind]
    pl = {"R": 10, "C": 10, "CPOL": 10, "L": 15, "F": 10, "D": 22, "ZENER": 22}[kind]
    w, h = {"R": (40, 14), "C": (40, 24), "CPOL": (40, 24), "L": (50, 20),
            "F": (40, 16), "D": (24, 22), "ZENER": (24, 22)}[kind]
    p = Part(ref, value, kind, x, y, footprint, mpn, manufacturer, lcsc, w, h)
    p.pins = [Pin("1", "1", "left", -ep, 0, pl), Pin("2", "2", "right", ep, 0, pl)]
    return add(p)


def make_ic(ref: str, value: str, x: float, y: float, w: float, h: float,
            footprint: str, left: list[tuple[str, str]], right: list[tuple[str, str]],
            mpn: str = "", manufacturer: str = "", lcsc: str = "") -> Part:
    p = Part(ref, value, "IC", x, y, footprint, mpn, manufacturer, lcsc, w, h)
    for row, (num, name) in enumerate(left):
        oy = round(-h / 2 + 20 + row * (h - 40) / (len(left) - 1))
        p.pins.append(Pin(num, name, "left", -w / 2 - 30, oy, 30, True))
    for row, (num, name) in enumerate(right):
        oy = round(-h / 2 + 20 + row * (h - 40) / (len(right) - 1))
        p.pins.append(Pin(num, name, "right", w / 2 + 30, oy, 30, True))
    return add(p)


def make_nmos(ref: str, value: str, x: float, y: float, footprint: str,
              mpn: str = "", manufacturer: str = "", lcsc: str = "") -> Part:
    p = Part(ref, value, "Q_N", x, y, footprint, mpn, manufacturer, lcsc, 90, 76)
    # Generic three-terminal N-MOS symbol block: gate on the left, drain upper right, source lower right.
    p.pins = [Pin("1", "G", "left", -65, 0, 20, True),
              Pin("2", "D", "right", 65, -22, 20, True),
              Pin("3", "S", "right", 65, 22, 20, True)]
    return add(p)


def make_conn(ref: str, value: str, x: float, y: float, pinx: float, footprint: str,
              mpn: str = "") -> Part:
    p = Part(ref, value, "CONN", x, y, footprint, mpn, "", "", 78, 60)
    p.pins = [Pin("1", "+", "right" if pinx > 0 else "left", pinx, -13, 20),
              Pin("2", "−", "right" if pinx > 0 else "left", pinx, 13, 20)]
    return add(p)


# --- input protection -------------------------------------------------------
make_conn("J1", "CAR IN", 85, 185, 59, "CONN-TB-5.08mm-2P", "2-pin 5.08 mm terminal block (from cigarette-lighter lead)")
two("F1", "2A T", "F", 245, 185, "FUSE-SMD-2410", "2 A time-lag, ≥32 V DC", "", "")
two("D1", "SMBJ16CA", "D", 245, 270, "SMB (DO-214AA)", "SMBJ16CA", "Littelfuse", "")

rgi = Part("Q1", "AOD4185", "Q_P", 425, 185, "TO-252 (DPAK)", "AOD4185", "Alpha & Omega", "", 90, 64)
rgi.pins = [Pin("2", "D", "left", -65, 0, 20, True), Pin("3", "S", "right", 65, 0, 20, True),
            Pin("1", "G", "bottom", 0, 52, 20, True)]
add(rgi)
two("D2", "BZX84C12", "ZENER", 555, 275, "SOT-23", "BZX84C12", "Nexperia", "")
two("R_GATE_IN", "100k", "R", 385, 310, "R0603", "0603WAF1003T5E", "UNI-ROYAL", "C25803")

two("C_IN_BULK", "47uF/35V", "CPOL", 225, 390, "CAP-SMD-6.3x7.7", "EEHZA1V470P", "Panasonic", "")
two("C_IN1", "10uF/25V", "C", 385, 390, "C1206", "TMK316AB7106KL-T", "Taiyo Yuden", "")
two("C_PVIN", "10uF/25V", "C", 545, 390, "C1206", "TMK316AB7106KL-T", "Taiyo Yuden", "")
two("C_PVIN_HF", "100nF/50V", "C", 705, 390, "C0603", "CL10B104KB8NNNC", "Samsung", "C1591")

# --- four-switch synchronous buck-boost stage -------------------------------
two("R_SENSEA", "0.025R", "R", 810, 190, "R1206", "0.025 Ω 1% 1 W Kelvin metal-strip", "", "")
make_nmos("Q2", "AOD4184A", 995, 190, "TO-252 (DPAK)", "AOD4184A", "Alpha & Omega", "")
make_nmos("Q3", "AOD4184A", 995, 325, "TO-252 (DPAK)", "AOD4184A", "Alpha & Omega", "")
two("R_SENSEB", "0.025R", "R", 1220, 345, "R1206", "0.025 Ω 1% 1 W Kelvin metal-strip", "", "")
two("L1", "33uH", "L", 1390, 250, "IND-SMD-1040", "33 µH shielded, Isat ≥2.5 A, Irms ≥2 A", "", "")
make_nmos("Q4", "AOD4184A", 1600, 185, "TO-252 (DPAK)", "AOD4184A", "Alpha & Omega", "")
make_nmos("Q5", "AOD4184A", 1600, 325, "TO-252 (DPAK)", "AOD4184A", "Alpha & Omega", "")
two("D6", "B360A", "D", 1765, 250, "SMA (DO-214AC)", "B360A-13-F", "Diodes Incorporated", "")

two("C_OUT_BULK", "47uF/35V", "CPOL", 1320, 440, "CAP-SMD-6.3x7.7", "EEHZA1V470P", "Panasonic", "")
two("C_OUT1", "22uF/25V", "C", 1480, 440, "C1206", "GRM31CR61E226KE15L", "Murata", "")
two("C_OUT2", "22uF/25V", "C", 1640, 440, "C1206", "GRM31CR61E226KE15L", "Murata", "")
two("C_OUT_HF", "100nF/50V", "C", 1800, 440, "C0603", "CL10B104KB8NNNC", "Samsung", "C1591")
two("R_CS", "0.062R", "R", 1350, 545, "R2512", "0.062 Ω 1% 1 W Kelvin metal-strip", "", "")
# PowerPath / ideal-diode P-FET.  AOD4185 pinout: 1=G, 2=D (battery side), 3=S (converter/CSN side).
psw = Part("Q6", "AOD4185", "Q_P", 1560, 545, "TO-252 (DPAK)", "AOD4185", "Alpha & Omega", "", 90, 64)
psw.pins = [Pin("3", "S", "left", -65, 0, 20, True), Pin("2", "D", "right", 65, 0, 20, True),
            Pin("1", "G", "bottom", 0, 52, 20, True)]
add(psw)
two("F2", "1.5A T", "F", 1750, 545, "FUSE-SMD-2410", "1.5 A time-lag, ≥32 V DC", "", "")
make_conn("J3", "PT7 BATT", 1960, 545, -59, "CONN-TB-5.08mm-2P", "2-pin 5.08 mm terminal block to PT7 battery posts")

# --- LTC4020, 38-pin QFN plus exposed pad (pin 39) --------------------------
left_pins = [
    ("7", "SENSVIN"), ("6", "SENSTOP"), ("5", "SENSBOT"), ("4", "SENSGND"),
    ("36", "PVIN"), ("35", "PGND"), ("3", "SGND"), ("29", "SGND"), ("39", "EP"),
    ("37", "BG1"), ("38", "SW1"), ("2", "BST1"), ("1", "TG1"),
]
right_pins = [
    ("28", "VC"), ("27", "ITH"), ("24", "CSOUT"), ("23", "CSP"), ("22", "CSN"),
    ("21", "BGATE"), ("20", "BAT"), ("19", "VFBMIN"), ("18", "FBG"), ("17", "VFB"),
    ("26", "VFBMAX"), ("25", "ILIMIT"), ("15", "RNG/SS"), ("14", "TIMER"), ("16", "NTC"),
    ("11", "MODE"), ("10", "VIN_REG"), ("9", "SHDN"), ("8", "RT"), ("12", "STAT1"),
    ("13", "STAT2"), ("30", "BST2"), ("31", "TG2"), ("32", "SW2"), ("33", "BG2"), ("34", "INTVCC"),
]
make_ic("U1", "LTC4020IUHF", 760, 980, 300, 650, "QFN-38-5x7-EP (UHF)",
        left_pins, right_pins, "LTC4020IUHF#PBF", "Analog Devices", "C580827")

# --- compensation, current-loop filters and gate-drive passives -------------
# Column A: loop compensation and Kelvin current-sense filters.
two("R_VC", "43k", "R", 1220, 640, "R0603", "RC0603FR-0743KL", "Yageo", "")
two("C_VC", "680pF", "C", 1220, 706, "C0603", "CL10C681JB8NNNC", "Samsung", "")
two("R_ITH", "43k", "R", 1220, 772, "R0603", "RC0603FR-0743KL", "Yageo", "")
two("C_ITH", "1.5nF", "C", 1220, 838, "C0603", "CL10B152KB8NNNC", "Samsung", "")
two("C_CSOUT", "100pF", "C", 1220, 904, "C0603", "CL10C101JB8NNNC", "Samsung", "")
two("R_CSP", "100R", "R", 1220, 970, "R0603", "RC0603FR-07100RL", "Yageo", "")
two("R_CSN", "100R", "R", 1220, 1036, "R0603", "RC0603FR-07100RL", "Yageo", "")
two("C_CCS", "0.33uF", "C", 1220, 1102, "C0603", "CL10B334KO8NNNC", "Samsung", "")
two("C_BGATE", "100pF", "C", 1220, 1168, "C0603", "CL10C101JB8NNNC", "Samsung", "")

# Column B: bootstrap rectifiers, rail clamps and converter decoupling.
two("C_BST1", "1uF", "C", 1460, 640, "C0603", "CL10B105KA8NNNC", "Samsung", "")
two("C_BST2", "1uF", "C", 1460, 706, "C0603", "CL10B105KA8NNNC", "Samsung", "")
two("D3", "SBR0560S1", "D", 1460, 772, "SOD-123", "SBR0560S1-7", "Diodes Incorporated", "")
two("D4", "SBR0560S1", "D", 1460, 838, "SOD-123", "SBR0560S1-7", "Diodes Incorporated", "")
two("D5", "BZX84C6V2L", "ZENER", 1460, 904, "SOT-23", "BZX84C6V2L", "onsemi", "")
two("C_INTVCC", "4.7uF/16V", "C", 1460, 970, "C0603", "CL10A475KO8NNNC", "Samsung", "")
two("C_INTVCC_HF", "100nF/16V", "C", 1460, 1036, "C0603", "CL10B104KO8NNNC", "Samsung", "")
two("C_SNSA", "2.2nF", "C", 1460, 1102, "C0603", "CL10C222JB8NNNC", "Samsung", "")
two("C_SNSB", "2.2nF", "C", 1460, 1168, "C0603", "CL10C222JB8NNNC", "Samsung", "")

# Column C: input UVLO, current programming, long safety timer and thermistor.
two("R_RT", "100k", "R", 1700, 640, "R0603", "RC0603FR-07100KL", "Yageo", "")
two("R_SHDN_T", "681k", "R", 1700, 706, "R0603", "RC0603FR-07681KL", "Yageo", "")
two("R_SHDN_B", "100k", "R", 1700, 772, "R0603", "RC0603FR-07100KL", "Yageo", "")
two("C_SHDN", "100nF", "C", 1700, 838, "C0603", "CL10B104KB8NNNC", "Samsung", "C1591")
two("R_RNG", "20k", "R", 1700, 904, "R0603", "RC0603FR-0720KL", "Yageo", "")
two("C_RNG", "0.47uF", "C", 1700, 970, "C0603", "CL10B474KO8NNNC", "Samsung", "")
two("R_ILIMIT", "20k", "R", 1700, 1036, "R0603", "RC0603FR-0720KL", "Yageo", "")
two("C_TIMER", "22uF/25V", "C", 1700, 1102, "C1210", "CL32B226KAJNNNE", "Samsung", "")
two("NTC1", "10k B3380", "R", 1700, 1168, "NTC0603 case-mounted", "NTC 10 kΩ, β3380 K, ±1%, thermally bonded to PT7 case", "", "")

# Column D: battery float feedback (VBAT) and converter safety clamp (VOUT), both returned to FBG.
two("R_FB_T", "88.7k", "R", 1940, 640, "R0603", "RT0603BRD0788K7L", "Yageo", "")
two("R_FB_B", "20k", "R", 1940, 706, "R0603", "RT0603BRD0720KL", "Yageo", "")
two("C_VFB", "2.2nF", "C", 1940, 772, "C0603", "CL10C222JB8NNNC", "Samsung", "")
two("R_FBMAX_T", "79.6k", "R", 1940, 838, "R0603", "RT0603BRD0779K6L", "Yageo", "")
two("R_FBMAX_B", "20k", "R", 1940, 904, "R0603", "RT0603BRD0720KL", "Yageo", "")
two("C_VFBMAX", "2.2nF", "C", 1940, 970, "C0603", "CL10C222JB8NNNC", "Samsung", "")


# ---------------------------------------------------------------------------
# Intended netlist.  Every non-NC pin gets one short wire and one net label.
# ---------------------------------------------------------------------------
nets: dict[str, dict[str, str | None]] = {
    "J1": {"1": "CAR_IN", "2": "GND"},
    "F1": {"1": "CAR_IN", "2": "VIN_RAW"},
    "D1": {"1": "VIN_RAW", "2": "GND"},
    "Q1": {"2": "VIN_RAW", "3": "VIN", "1": "GATE_IN"},
    "D2": {"1": "GATE_IN", "2": "VIN"},
    "R_GATE_IN": {"1": "GND", "2": "GATE_IN"},
    "C_IN_BULK": {"1": "VIN", "2": "GND"}, "C_IN1": {"1": "VIN", "2": "GND"},
    "C_PVIN": {"1": "VIN", "2": "GND"}, "C_PVIN_HF": {"1": "VIN", "2": "GND"},
    "R_SENSEA": {"1": "VIN", "2": "VIN_SNA"},
    "Q2": {"1": "TG1", "2": "VIN_SNA", "3": "SW1"},
    "Q3": {"1": "BG1", "2": "SW1", "3": "SNB_TOP"},
    "R_SENSEB": {"1": "SNB_TOP", "2": "GND"},
    "L1": {"1": "SW1", "2": "SW2"},
    "Q4": {"1": "BG2", "2": "SW2", "3": "GND"},
    "Q5": {"1": "TG2", "2": "VOUT", "3": "SW2"},
    "D6": {"1": "SW2", "2": "VOUT"},
    "C_OUT_BULK": {"1": "VOUT", "2": "GND"}, "C_OUT1": {"1": "VOUT", "2": "GND"},
    "C_OUT2": {"1": "VOUT", "2": "GND"}, "C_OUT_HF": {"1": "VOUT", "2": "GND"},
    "R_CS": {"1": "VOUT", "2": "CSN_NODE"}, "Q6": {"3": "CSN_NODE", "2": "VBAT", "1": "BGATE"},
    "F2": {"1": "VBAT", "2": "BAT_TERM"},
    "J3": {"1": "BAT_TERM", "2": "GND"},
    "U1": {
        "1": "TG1", "2": "BST1", "3": "GND", "4": "GND", "5": "SNB_TOP", "6": "VIN_SNA",
        "7": "VIN", "8": "RT", "9": "SHDN", "10": "VIN", "11": "GND", "12": None, "13": None,
        "14": "TIMER", "15": "RNG", "16": "NTC", "17": "FB", "18": "FBG", "19": "VBAT",
        "20": "VBAT", "21": "BGATE", "22": "CSN", "23": "CSP", "24": "CSOUT", "25": "ILIM",
        "26": "FBMAX", "27": "ITH", "28": "VC", "29": "GND", "30": "BST2", "31": "TG2",
        "32": "SW2", "33": "BG2", "34": "INTVCC", "35": "GND", "36": "VIN",
        "37": "BG1", "38": "SW1", "39": "GND",
    },
    "R_VC": {"1": "VC", "2": "VC_R"}, "C_VC": {"1": "VC_R", "2": "GND"},
    "R_ITH": {"1": "ITH", "2": "ITH_C"}, "C_ITH": {"1": "ITH_C", "2": "CSOUT"},
    "C_CSOUT": {"1": "CSOUT", "2": "GND"},
    "R_CSP": {"1": "VOUT", "2": "CSP"}, "R_CSN": {"1": "CSN", "2": "CSN_NODE"},
    "C_CCS": {"1": "CSP", "2": "CSN"}, "C_BGATE": {"1": "BGATE", "2": "CSN"},
    "C_BST1": {"1": "BST1", "2": "SW1"}, "C_BST2": {"1": "BST2", "2": "SW2"},
    "D3": {"1": "INTVCC", "2": "BST1"}, "D4": {"1": "INTVCC", "2": "BST2"},
    "D5": {"1": "SW2", "2": "BST2"},
    "C_INTVCC": {"1": "INTVCC", "2": "GND"}, "C_INTVCC_HF": {"1": "INTVCC", "2": "GND"},
    "C_SNSA": {"1": "VIN", "2": "VIN_SNA"}, "C_SNSB": {"1": "SNB_TOP", "2": "GND"},
    "R_RT": {"1": "RT", "2": "GND"}, "R_SHDN_T": {"1": "VIN", "2": "SHDN"},
    "R_SHDN_B": {"1": "SHDN", "2": "GND"}, "C_SHDN": {"1": "SHDN", "2": "GND"},
    "R_RNG": {"1": "RNG", "2": "GND"}, "C_RNG": {"1": "RNG", "2": "GND"},
    "R_ILIMIT": {"1": "ILIM", "2": "GND"}, "C_TIMER": {"1": "TIMER", "2": "GND"},
    "NTC1": {"1": "NTC", "2": "GND"},
    "R_FB_T": {"1": "VBAT", "2": "FB"}, "R_FB_B": {"1": "FB", "2": "FBG"},
    "C_VFB": {"1": "FB", "2": "FBG"},
    "R_FBMAX_T": {"1": "VOUT", "2": "FBMAX"}, "R_FBMAX_B": {"1": "FBMAX", "2": "FBG"},
    "C_VFBMAX": {"1": "FBMAX", "2": "FBG"},
}

assert set(nets) == set(parts), (set(parts) - set(nets), set(nets) - set(parts))
for ref, part in parts.items():
    assert {p.number for p in part.pins} == set(nets[ref]), (ref, [p.number for p in part.pins], nets[ref])


def native_y(y: float) -> float:
    return y - PAGE_H


def text_shape(text: str, x: float, y: float, size: str = "8pt", color: str = "#000080",
               bold: bool = False, anchor: str = "start", gid: str = "", font: str = "Arial") -> str:
    weight = "bold" if bold else "normal"
    return f"T~L~{x:g}~{y:g}~0~{color}~{font}~{size}~{weight}~normal~~comment~{text}~1~{anchor}~{gid}~0~pinpart"


def symbol_field(mark: str, text: str, x: float, native_y_value: float, gid: str) -> str:
    return f"T~{mark}~{x:g}~{native_y_value:g}~0~#000080~Arial~~~~~comment~{text}~1~start~{gid}~0~"


def shift_points(x: float, y: float, pts: list[tuple[float, float]], ny) -> str:
    return " ".join(f"{x + a:g} {ny(y + b):g}" for a, b in pts)


def make_pin(p: Part, pin: Pin, gid: str, ny) -> str:
    x, y = p.x + pin.ox, p.y + pin.oy
    L = pin.length
    yy = ny(y)
    if pin.side == "left":
        rot, path = "180", f"M {x:g} {yy:g} h {L:g}"
        nnum, nname, anch_num, anch_name = x + 1, x + L + 3, "end", "start"
    elif pin.side == "right":
        rot, path = "0", f"M {x:g} {yy:g} h {-L:g}"
        nnum, nname, anch_num, anch_name = x - 1, x - L - 3, "start", "end"
    elif pin.side == "bottom":
        rot, path = "90", f"M {x:g} {yy:g} v {-L:g}"
        nnum, nname, anch_num, anch_name = x + 4, x + 4, "start", "start"
    else:
        raise ValueError(pin.side)
    name_y = ny(y + (L + 4 if pin.side == "bottom" else 4))
    vis = 1 if pin.show_name else 0
    return "^^".join([
        f"P~show~0~{pin.number}~{x:g}~{yy:g}~{rot}~{gid}~0", f"{x:g}~{yy:g}",
        f"{path}~#800",
        f"{vis}~{nname:g}~{name_y:g}~0~{pin.name}~{anch_name}~~~#006400",
        f"1~{nnum:g}~{yy + (15 if pin.side == 'bottom' else -4):g}~0~{pin.number}~{anch_num}~~~#800",
        f"0~{x:g}~{yy:g}", "0~",
    ])


def make_lib(p: Part, ny) -> str:
    x, y, w, h, kind = p.x, p.y, p.width, p.height, p.kind
    c_para = (f"package`{p.footprint}`nameAlias`Value`spicePre`{p.ref[0]}`spiceSymbolName`{p.value}`"
              f"Manufacturer Part`{p.mpn}`Manufacturer`{p.manufacturer}`Supplier Part`{p.lcsc}`"
              f"Value`{p.value}`")
    puuid = hashlib.md5(("pt7-float:" + p.ref + p.value).encode()).hexdigest()
    uuid = hashlib.md5(("symbol:" + p.value + p.footprint).encode()).hexdigest()
    header = "~".join(["LIB", f"{x:g}", f"{ny(y):g}", c_para, "", "0", p.gid, puuid, uuid,
                        "0", "", "yes", "yes", "", "", ""])
    sub: list[str] = []
    if kind == "CONN":
        tx = x - w / 2 + 6
        if p.ref == "J3":
            tx = x + 1
        sub.append(symbol_field("N", p.value, tx, ny(y - 8), ids()))
        sub.append(symbol_field("P", p.ref, tx, ny(y + 7), ids()))
    elif kind in ("IC", "Q_N", "Q_P"):
        if kind == "IC":
            tx, top = x - w / 2, y - h / 2
        else:
            tx, top = x - w / 2, y - h / 2
        sub.append(symbol_field("N", p.value, tx, ny(top - 8), ids()))
        sub.append(symbol_field("P", p.ref, tx, ny(top - 19), ids()))
    else:
        vo = {"R": 13, "C": 22, "CPOL": 22, "L": 20, "F": 18, "D": 24, "ZENER": 24}[kind]
        ro = {"R": 25, "C": 35, "CPOL": 35, "L": 32, "F": 30, "D": 37, "ZENER": 37}[kind]
        tx = x - round(len(p.value) * 3.8)
        sub.append(symbol_field("N", p.value, tx, ny(y - vo), ids()))
        sub.append(symbol_field("P", p.ref, x - 18, ny(y - ro), ids()))

    def pl(points, width=1.5, color=RED, fill="none"):
        sub.append(f"PL~{shift_points(x, y, points, ny)}~{color}~{width:g}~0~{fill}~{ids()}~0")

    def rect(x0, y0, ww, hh, color=RED, width=1.5, fill="none"):
        sub.append(f"R~{x + x0:g}~{ny(y + y0):g}~~~{ww:g}~{hh:g}~{color}~{width:g}~0~{fill}~{ids()}~0~")

    if kind == "R":
        rect(-20, -7, 40, 14)
    elif kind in ("C", "CPOL"):
        pl([(-20, 0), (-4, 0)])
        pl([(4, 0), (20, 0)])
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
        pl([(-20, 0), (20, 0)])
    elif kind in ("D", "ZENER"):
        sub.append(f"PG~{shift_points(x, y, [(-8, -11), (-8, 11), (6, 0)], ny)}~{RED}~1.5~0~{RED}~{ids()}~0")
        pl([(-20, 0), (-8, 0)])
        pl([(6, 0), (20, 0)])
        if kind == "ZENER":
            pl([(6, -11), (6, 11), (10, 14)], 2)
            pl([(6, -11), (2, -14)], 2)
        else:
            pl([(6, -11), (6, 11)], 2)
    elif kind == "Q_N":
        rect(-w / 2, -h / 2, w, h, "#006400", 2)
        # simplified N-channel indication: gate bar, separated channel, substrate arrow
        pl([(-22, -24), (-22, 24)], 1.5, "#006400")
        pl([(-12, -24), (-12, -9), (-12, -4), (-12, 4), (-12, 9), (-12, 24)], 1.8, "#006400")
        pl([(-12, -16), (18, -16), (18, -22)], 1.5, "#006400")
        pl([(-12, 16), (18, 16), (18, 22)], 1.5, "#006400")
        pl([(-12, 0), (0, 0)], 1.5, "#006400")
        sub.append(f"PG~{shift_points(x, y, [(0, 0), (7, -5), (7, 5)], ny)}~#006400~1~0~#006400~{ids()}~0")
        pl([(24, 10), (38, 20)], 1.3, "#006400")
        pl([(38, 20), (34, 19), (36, 16), (38, 20)], 1.3, "#006400", "#006400")
    elif kind == "Q_P":
        rect(-w / 2, -h / 2, w, h, "#006400", 2)
        pl([(-22, -20), (-22, 20)], 1.5, "#006400")
        pl([(10, -22), (10, 22)], 1.5, "#006400")
        pl([(-4, 8), (4, 8), (0, 1), (-4, 8)], 1.2, "#006400")
        pl([(-4, 1), (4, 1)], 1.2, "#006400")
    elif kind == "IC":
        rect(-w / 2, -h / 2, w, h, "#004B8D", 2)
    elif kind == "CONN":
        rect(-w / 2, -h / 2, w, h, "#005A9C", 1.6)
        for pin in p.pins:
            py = pin.oy
            s = pin.ox + (w / 2 - 8 if pin.side == "left" else -w / 2 + 8)
            rect(s - 3, py - 3, 6, 6, "#005A9C", 1, "#005A9C")
    else:
        raise ValueError(kind)
    for pin in p.pins:
        sub.append(make_pin(p, pin, ids(), ny))
    return header + "#@$" + "#@$".join(sub)


for _p in parts.values():
    _p.x *= LAYOUT_SCALE
    _p.y = (_p.y + 25) * LAYOUT_SCALE


def build() -> tuple[dict, list[str]]:
    ds = {
        "head": {"docType": "1", "editorVersion": "6.5.61", "newgId": True,
                 "c_para": {"Prefix Start": "1"}, "c_spiceCmd": None},
        "canvas": "CA~1000~1000~#FFFFFF~yes~#CCCCCC~5~1000~1000~line~5~pixel~5~0~0",
        "shape": [], "BBox": {"x": 0, "y": -PAGE_H, "width": PAGE_W, "height": PAGE_H}, "colors": {},
    }
    base = {
        "editorVersion": "6.5.61", "docType": "5", "title": PROJECT_TITLE,
        "description": "12 V 7 Ah AGM long-term float charger from car accessory to PowerTank 7 battery posts; LTC4020 4-switch synchronous buck-boost, 13.59 V at 25 °C, ~0.8 A, reverse blocking, schematic only.",
        "colors": {},
        "schematics": [{"docType": "1", "title": "FLOAT CHARGER", "description": "PT7 float charger Rev 1.0", "dataStr": ds}],
    }
    shape = ds["shape"]

    def top_rect(x, y, w, h, color="#334155", width=1.5, fill="none"):
        k = LAYOUT_SCALE
        shape.append(f"R~{x*k:g}~{native_y(y*k):g}~~~{w*k:g}~{h*k:g}~{color}~{width}~0~{fill}~{ids()}~0~")

    def top_text(text, x, y, size="9pt", color="#172B4D", bold=False, anchor="start"):
        shape.append(text_shape(text, x * LAYOUT_SCALE, native_y(y * LAYOUT_SCALE), size, color, bold, anchor, ids()))

    top_rect(14, 14, 2172, 1722, "#0F172A", 2)
    top_rect(24, 104, 2152, 1325, "#64748B", 1)
    top_text("PT7 12 V AGM FLOAT CHARGER  /  4-SWITCH SYNCHRONOUS BUCK-BOOST", 38, 48, "18pt", "#0F172A", True)
    top_text("SCHEMATIC  |  REV 1.0  |  2026-12-23  |  SHEET 1/1  |  EASYEDA STANDARD 6.5.61", 2175, 46, "10pt", "#334155", False, "end")
    top_text("DESIGN TARGET: car accessory 9.5–15.5 V → PT7 battery posts; 13.59 V float at 25 °C; current limit ≈0.81 A; automatic buck / boost / buck-boost.", 38, 73, "10pt", "#0B3B8C", True)
    top_text("PT7 switch = ON; load is its own USB port. No external 5 V converter. Only the FLOAT CHARGER is on this sheet. See README for mandatory fusing and test gates.", 38, 91, "9pt", "#334155")
    top_text("1  /  INPUT PROTECTION  +  LTC4020 SYNCHRONOUS BUCK-BOOST POWER STAGE", 40, 127, "13pt", "#0B3B8C", True)
    top_text("CAR +12 V ACCESSORY", 40, 158, "8pt", "#166534", True)
    top_text("BATTERY-POST TERMINAL", 1840, 492, "8pt", "#9A3412", True)

    for p in parts.values():
        shape.append(make_lib(p, native_y))
    for ref, p in parts.items():
        for pin in p.pins:
            net = nets[ref][pin.number]
            x, y = p.x + pin.ox, p.y + pin.oy
            ny = native_y(y)
            if net is None:
                s = 4
                shape.append(f"O~{x:g}~{ny:g}~{ids()}~M{x-s:g},{ny-s:g} L{x+s:g},{ny+s:g} M{x+s:g},{ny-s:g} L{x-s:g},{ny+s:g}~#DC2626~0")
                continue
            stub = 20
            if pin.side == "right":
                x2 = x + stub
                shape.append(f"W~{x:g} {ny:g} {x2:g} {ny:g}~#008800~1~0~none~{ids()}~0")
                shape.append(f"N~{x2:g}~{ny:g}~0~#0033CC~{net}~{ids()}~start~{x2+2:g}~{ny+3:g}~Arial~8pt~0")
            elif pin.side == "left":
                x2 = x - stub
                shape.append(f"W~{x:g} {ny:g} {x2:g} {ny:g}~#008800~1~0~none~{ids()}~0")
                shape.append(f"N~{x2:g}~{ny:g}~0~#0033CC~{net}~{ids()}~end~{x2-2:g}~{ny+3:g}~Arial~8pt~0")
            elif pin.side == "bottom":
                y2 = ny + stub
                shape.append(f"W~{x:g} {ny:g} {x:g} {y2:g}~#008800~1~0~none~{ids()}~0")
                shape.append(f"N~{x:g}~{y2:g}~0~#0033CC~{net}~{ids()}~start~{x+4:g}~{y2+4:g}~Arial~8pt~0")
            else:
                raise ValueError(pin.side)

    # Functional headings above the neatly separated auxiliary columns.
    top_text("COMPENSATION / SENSE FILTERS", 1165, 604, "8pt", "#0B3B8C", True)
    top_text("BOOTSTRAP / DRIVER RAILS", 1405, 604, "8pt", "#0B3B8C", True)
    top_text("UVLO / CURRENT / TIMER / THERMAL", 1640, 604, "8pt", "#0B3B8C", True)
    top_text("BATTERY VFB", 1885, 604, "8pt", "#0B3B8C", True)

    # Bottom engineering notes: intentionally placed in a quiet band.
    notes = [
        ("POWER / PROTECTION", "#0B3B8C", True, "9pt"),
        ("• F1 = 2 A time-lag input fuse. D1 SMBJ16CA clamps a bidirectional transient on VIN_RAW. Q1 is a P-MOS reverse-polarity blocker; D2 clamps its VGS to 12 V; R_GATE_IN turns it on.", "#334155", False, "8pt"),
        ("• 4-switch topology: Q2/Q3 are the VIN-side buck half-bridge, Q4/Q5 the VOUT-side boost half-bridge; L1 links SW1–SW2. D6 is the optional boost-synchronous Schottky. All four N-MOS use 5 V bootstrapped drive with 1 µF C_BST1/C_BST2. Q6 is the LTC4020 PowerPath/ideal-diode P-FET: source=CSN_NODE, drain=VBAT, gate=BGATE.", "#334155", False, "8pt"),
        ("• Input current is limited by matched Kelvin shunts R_SENSEA/R_SENSEB = 25 mΩ: IL(avg,max)=50 mV/25 mΩ=2.0 A. The battery charge current is set separately by R_CS=62 mΩ: ICS(max)=50 mV/62 mΩ≈0.806 A. Kelvin returns are at the resistor pads.", "#334155", False, "8pt"),
    ]
    for i, (s, col, bold, sz) in enumerate(notes):
        top_text(s, 40, 1450 + i * 15.4, sz, col, bold)
    notes2 = [
        ("• RT=100 kΩ → fSW≈250 kHz. RNG/SS=20 kΩ sets the full programmed charge-current fraction (1.00 V), C_RNG≈9 ms soft-start. R_ILIMIT=20 kΩ sets full 2.0 A inductor-current range. R_RT does not float.", "#0B3B8C", False),
        ("• SHDN divider 681 kΩ/100 kΩ from VIN gives rising UVLO≈9.57 V and falling≈8.79 V (plus input C_SHDN filtering). VIN_REG is tied to VIN (input regulation function not used). MODE=GND selects CC/CV, not the three-stage lead-acid profile.", "#334155", False),
        ("• Float setpoint: VFB=2.50 V × (1+R_FB_T/R_FB_B) = 2.50 × (1+88.7 k/20 k) = 13.59 V at 25 °C. A separate safety-limit divider on VFBMAX (79.6 k/20 k from VOUT, the converter side of Q6, to FBG) sets ≈13.70 V. The VFB divider senses VBAT after Q6; both return to FBG, which releases on VIN loss.", "#334155", False),
        ("• CC/CV mode plus a 22 µF TIMER capacitor gives a very long safety window TEOC≈C_TIMER/0.0687≈320 h per uninterrupted input cycle. This is a single-stage float: CC0.8 A below setpoint, then CV at13.59 V. Each accessory power-up restarts the window; it is not a three-stage fast-charge cycle.", "#334155", False),
        ("• NTC1 is a separate 10 kΩ β3380 thermistor bonded to the PT7 case; LTC4020 pauses charging outside roughly 0–40 °C. During NTC fault, termination or bad-battery, BGATE goes high, Q6 disconnects the battery, and the converter is limited to ≈13.70 V. Rev1.0 has range lockout only, NOT analog −18 mV/°C float-voltage compensation. Measure case temperature and validate the chosen setpoint before long-term use.", "#9A3412", False),
        ("• CSP/CSN use 100 Ω + 0.33 µF filter; R_CSP/R_CSN Kelvin-sense across R_CS to Q6 source. VC loop uses 43 kΩ + 680 pF. ITH uses 43 kΩ to 1.5 nF returned to CSOUT, with 100 pF on CSOUT. These are initial values adapted from the LTC4020 datasheet reference design and MUST be checked by Bode/load-step tests in buck, transition and boost regions.", "#334155", False),
    ]
    for i, (s, col, bold) in enumerate(notes2):
        top_text(s, 40, 1520 + i * 17.0, "8pt", col, bold)
    top_text("• Q6 PowerPath is mandatory for NTC pause and termination. With VIN absent LTC4020 turns Q6 on as an ideal diode (battery→VOUT) and turns its four converter switches off; synchronous switch body diodes block VOUT→VIN. VOUT has no external load. Verify battery→car reverse leakage on hardware. F2=1.5 A time-lag MUST sit immediately at PT7 positive post; J3 and the lead need insulated lugs/boots.", 40, 1625, "8pt", "#B91C1C", True)
    top_text("• Only FLOAT CHARGER is included. No external 5 V converter, no load switching, no SOC display. PRECONDITION below VFB=1.75 V (≈9.51 V at battery) is 1/15 of programmed current. Schematic only: PCB layout, loop stability, thermal, EMI and vehicle transient qualification remain required.", 40, 1641, "8pt", "#475569")
    top_text("REFERENCE: Analog Devices LTC4020 datasheet Rev.E (2023), no-PowerPath typical application p.39 and applications pp.21–33. Custom schematic symbols were authored for this project.", 40, 1700, "7pt", "#64748B")
    ds["shape"] = shape
    return base, shape


def validate(shape: list[str]) -> None:
    seen_refs = []
    used_gids = []
    for s in shape:
        if s.startswith("LIB~"):
            refs = [q.split("~")[12] for q in s.split("#@$") if q.startswith("T~P~")]
            vals = [q.split("~")[12] for q in s.split("#@$") if q.startswith("T~N~")]
            assert len(refs) == 1 and len(vals) == 1, (refs, vals)
            seen_refs.append(refs[0])
        for tok in s.split("~"):
            if tok.startswith("gge") and len(tok) > 3:
                used_gids.append(tok)
    assert len(seen_refs) == len(parts) == len(set(seen_refs)), (len(seen_refs), len(set(seen_refs)))
    assert len(used_gids) == len(set(used_gids)), "duplicate gId"
    print(f"parts={len(parts)} pins={sum(len(p.pins) for p in parts.values())} shapes={len(shape)} unique-gIds={len(set(used_gids))} -> {OUT.name} ({len(json.dumps(base, ensure_ascii=False, separators=(',', ':'))):,} chars)")


if __name__ == "__main__":
    base, shape = build()
    validate(shape)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(base, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    # Procurement view grouped like the EDA-exported BOM.
    groups: dict[tuple[str, str, str, str, str], list[str]] = {}
    for p in parts.values():
        groups.setdefault((p.value, p.mpn, p.manufacturer, p.footprint, p.lcsc), []).append(p.ref)
    with (ROOT / "BOM.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["quantity", "value", "manufacturer_part", "manufacturer", "LCSC", "footprint", "references"])
        for (val, mpn, mfr, fp, lc), refs in sorted(groups.items(), key=lambda kv: kv[1][0]):
            w.writerow([len(refs), val, mpn, mfr, lc, fp, ", ".join(refs)])
    (OUT.parent / "design-model.json").write_text(json.dumps({"page": [PAGE_W, PAGE_H], "parts": [vars(p) for p in parts.values()], "nets": nets}, ensure_ascii=False, indent=2, default=lambda x: vars(x)), encoding="utf-8")
    print("wrote", OUT, "and", ROOT / "BOM.csv")
