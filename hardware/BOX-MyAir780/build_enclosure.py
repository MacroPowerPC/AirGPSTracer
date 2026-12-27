"""Parametric 3D enclosure generator for Air780EGG + GPS ceramic antenna + 4G FPC antenna (V3).

Upgrades over V2 (keeping outer envelope 48.60 x 98.80 x 13.80 mm unchanged):
1. GPS ceramic antenna pedestal lowered by 2.00 mm (Z = 2.70 mm, 6.10 mm clearance to RF thin window)
   with a 5.00 mm wide x 1.20 mm deep solder-pad & coax exit channel through the south rim wall.
2. Four-corner through-hole M2 fastening with external top hex nut traps (4.30 mm AF x 1.80 mm deep)
   and bottom circular counterbores (Phi 4.40 x 1.80 mm deep); internal bosses slimmed to R2.35 mm
   with PCB shifted +1.80 mm in +Y for 0.65 mm positive clearance to PCB corners (zero interference).
3. Generous straight-through USB Type-C racetrack opening (14.40 x 8.20 mm, R3.00 corners) through
   a thinned 2.20 mm front wall with 0.60 mm x 45 deg exterior chamfer and 3.80 mm open rear approach.
4. Full-perimeter stepped tongue-and-groove lip at Z = 2.40 mm (1.60 mm high, 0.20 mm radial clearance,
   0.25 mm axial clearance, clean reliefs at 4 corner bosses and USB opening) — 100% support-free
   when printing bottom case upright and top cover upside-down.
"""

import math
import os
import cadquery as cq

# ==============================================================================
# 1. Verified Component Dimensions (mm)
#    Origin (0, 0, 0) = V2 reference; PCB center is shifted to Y = PCB_CY (+1.80)
#    +X = Right, +Y = Top (IPEX / Antenna side), +Z = Up (component side)
# ==============================================================================
PCB_W = 38.80
PCB_L = 51.20
PCB_T = 1.60
PCB_CY = 1.80       # V3: PCB shifted +1.80 mm in +Y -> Y in [-23.80, +27.40]
PCB_COMP_H = 6.00   # Max component height above PCB top face

# Calibrated component positions relative to PCB center (shifted by PCB_CY)
USB_X = 0.00
USB_Y = PCB_CY - PCB_L / 2.0        # -23.80 (PCB front edge)

RST_X, RST_Y = -9.51, PCB_CY - 23.71     # (-9.51, -21.91)
BOOT_X, BOOT_Y = 9.55, PCB_CY - 23.72    # (+9.55, -21.92)
LED_X, LED_Y = 3.20, PCB_CY - 18.20      # (+3.20, -16.40)

GPS_IPEX_X, GPS_IPEX_Y = -10.60, PCB_CY + 23.87
LTE_IPEX_X, LTE_IPEX_Y = 9.90, PCB_CY + 23.85

# Antennas
GPS_W, GPS_L, GPS_H = 18.00, 18.00, 4.00
LTE_W, LTE_L, LTE_T = 40.00, 15.00, 0.30

# M2 Hardware (GB/T 6170 / DIN 934 hex nut + M2x12 machine screw)
M2_NUT_AF = 4.30    # 4.0 + 0.30 mm 3D print clearance
M2_NUT_DEPTH = 1.80
M2_SCREW_D = 2.30   # Straight-through clearance hole
M2_CSINK_D = 4.40   # Bottom circular counterbore diameter
M2_CSINK_DEPTH = 1.80

# ==============================================================================
# 2. Enclosure Design Parameters (V3, Support-Free 3D Printing)
# ==============================================================================
WALL_TOP_BOT = 1.80
WALL_SIDE = 2.40    # Side & rear wall thickness
WALL_USB = 2.20     # Front (USB side) wall thickness
TOL = 0.25
FILLET_OUTER = 2.50
FILLET_TOP_BOT = 0.80
FILLET_CAVITY = 1.20

# Z-stack (mm) — Total outer height = 13.80 mm (unchanged from V2)
Z_BOT_OUTER = -3.80
Z_BOT_INNER = -2.00     # 1.80 mm bottom wall, 2.00 mm clearance under PCB
Z_PCB_BOT = 0.00
Z_PCB_TOP = PCB_T       # +1.60
Z_SPLIT = 2.40          # V3 split plane between bottom case and top cover
Z_TOP_INNER = 8.20      # 6.60 mm clearance above PCB top
Z_TOP_OUTER = Z_TOP_INNER + WALL_TOP_BOT  # +10.00

# X/Y Rigid Outer Envelope (100% unchanged from V2)
OUTER_W = 48.60         # X in [-24.30, +24.30]
Y_OUTER_MIN = -29.80
Y_OUTER_MAX = 69.00
OUTER_L = Y_OUTER_MAX - Y_OUTER_MIN       # 98.80
Y_CENTER = (Y_OUTER_MIN + Y_OUTER_MAX) / 2.0  # +19.60

# Internal Cavity (V3 rearranged)
INNER_W = OUTER_W - 2.0 * WALL_SIDE       # 43.80 (X in [-21.90, +21.90])
Y_INNER_MIN = Y_OUTER_MIN + WALL_USB      # -27.60
Y_INNER_MAX = Y_OUTER_MAX - WALL_SIDE     # +66.60
CAVITY_L = Y_INNER_MAX - Y_INNER_MIN      # 94.20
CAVITY_YC = (Y_INNER_MIN + Y_INNER_MAX) / 2.0  # +19.50

# Longitudinal Antenna Bay Allocation (V3)
Y_LTE_MIN = PCB_CY + PCB_L / 2.0 + 1.80   # +29.20
Y_LTE_MAX = Y_LTE_MIN + 15.60             # +44.80
LTE_CX = 0.00
LTE_CY = (Y_LTE_MIN + Y_LTE_MAX) / 2.0    # +37.00

Y_GPS_MIN = Y_LTE_MAX + 1.40              # +46.20
Y_GPS_MAX = Y_GPS_MIN + 18.60             # +64.80
GPS_CX = -7.20                            # Shifted +0.30 mm right for extra corner clearance
GPS_CY = (Y_GPS_MIN + Y_GPS_MAX) / 2.0    # +55.50
GPS_Z_BOT = 2.70                          # Lowered 2.00 mm from V2 (4.70 -> 2.70)
GPS_RIM_H = 3.80                          # Rim top at Z = 6.50
GPS_SLOT_W = 5.00
GPS_SLOT_DEPTH = 1.20                     # Channel floor at Z = 1.50
POST_CX, POST_CY = 12.50, GPS_CY          # R4.5 coax routing post

# M2 Through-Hole Corner Bosses (V3)
SCREW_X = 20.90
SCREW_Y_BOT = -26.40
SCREW_Y_TOP = 65.60
SCREW_POS = [
    (-SCREW_X, SCREW_Y_BOT),
    ( SCREW_X, SCREW_Y_BOT),
    (-SCREW_X, SCREW_Y_TOP),
    ( SCREW_X, SCREW_Y_TOP),
]
R_BOSS = 2.35               # Slimmed boss radius (0.65 mm clearance to PCB corners)
R_HEX_CAP = 3.20            # Local top-cover reinforcement around external M2 hex pocket
Z_BOSS_CONE_BOT = 6.55      # 45-deg cone transition from R2.35 (Z=6.55) to R3.20 (Z=7.40)
Z_BOSS_CONE_TOP = 7.40

# USB-C Generous Straight-Through Racetrack Opening (V3)
USB_OPEN_W = 14.40
USB_OPEN_H = 8.20
USB_OPEN_R = 3.00
USB_OPEN_Z = 3.20           # Z in [-0.90, +7.30]
USB_CHAMFER = 0.60          # 0.60 mm x 45 deg exterior flare

# Stepped Tongue-and-Groove Lip (V3)
LIP_H = 1.60                # Bottom lip top at Z = 4.00
LIP_W_SIDE = 1.00           # Side/rear lip width (wall 2.40 -> outer offset 1.40)
LIP_W_FRONT = 0.90          # Front lip width (wall 2.20 -> outer offset 1.30)
LIP_CLEAR_RAD = 0.20        # Single-sided radial clearance
LIP_CLEAR_AX = 0.25         # Axial top clearance (groove top at Z = 4.25)
LIP_CHAMFER = 0.25          # 45-deg lead-in bevel on lip top outer edge
R_GROOVE_BOSS_RELIEF = 2.80 # Top groove stops at R2.80 around screw centers
R_LIP_BOSS_RELIEF = 3.05    # Bottom lip stops at R3.05 (0.25 mm tangential clearance)
USB_LIP_RELIEF_HALF_W = 8.00
USB_GROOVE_RELIEF_HALF_W = 7.75


# ==============================================================================
# Helper Geometry Builders
# ==============================================================================
def _rounded_rect_wire_xz(y_pos, w, h, r, z_center):
    """Create a closed rounded-rectangle Wire on plane Y = y_pos (X horizontal +X, Z vertical +Z)."""
    hw = w / 2.0
    hh = h / 2.0
    zc = z_center
    # normal = (0, -1, 0) ensures yDir = normal x xDir = (0, 0, +1) -> local Y maps to +Z
    plane = cq.Plane(origin=(0.0, y_pos, 0.0), xDir=(1.0, 0.0, 0.0), normal=(0.0, -1.0, 0.0))
    # Build via 8-segment 2D path (lines + tangent arcs) for deterministic loft topology
    wp = (
        cq.Workplane(plane)
        .moveTo(-hw + r, zc - hh)
        .lineTo(hw - r, zc - hh)
        .threePointArc((hw - r + r * math.cos(math.radians(-45)), zc - hh + r - r * math.sin(math.radians(45))), (hw, zc - hh + r))
        .lineTo(hw, zc + hh - r)
        .threePointArc((hw - r + r * math.cos(math.radians(45)), zc + hh - r + r * math.sin(math.radians(45))), (hw - r, zc + hh))
        .lineTo(-hw + r, zc + hh)
        .threePointArc((-hw + r - r * math.cos(math.radians(45)), zc + hh - r + r * math.sin(math.radians(45))), (-hw, zc + hh - r))
        .lineTo(-hw, zc - hh + r)
        .threePointArc((-hw + r - r * math.cos(math.radians(45)), zc - hh + r - r * math.sin(math.radians(45))), (-hw + r, zc - hh))
        .close()
    )
    return wp.val()


def make_usb_cutter():
    """Create V3 USB-C racetrack cutter (14.40 x 8.20 R3.00) with 0.60 mm x 45 deg exterior flare."""
    # Exterior flare loft: Y = -29.85 (0.05 mm proud of outer face -29.80) -> Y = -29.20
    extra = 0.05
    flare_d = USB_CHAMFER + extra  # 0.65 mm
    w_out = _rounded_rect_wire_xz(
        Y_OUTER_MIN - extra,
        USB_OPEN_W + 2.0 * flare_d,
        USB_OPEN_H + 2.0 * flare_d,
        USB_OPEN_R + flare_d,
        USB_OPEN_Z,
    )
    w_in = _rounded_rect_wire_xz(
        Y_OUTER_MIN + USB_CHAMFER,
        USB_OPEN_W,
        USB_OPEN_H,
        USB_OPEN_R,
        USB_OPEN_Z,
    )
    flare_solid = cq.Solid.makeLoft([w_out, w_in], ruled=True)

    # Straight-through bore from Y = -29.20 past inner wall (-27.60) to Y = -26.50
    y_start = Y_OUTER_MIN + USB_CHAMFER
    y_end = Y_INNER_MIN + 1.10  # -26.50
    w_bore_start = _rounded_rect_wire_xz(y_start, USB_OPEN_W, USB_OPEN_H, USB_OPEN_R, USB_OPEN_Z)
    w_bore_end = _rounded_rect_wire_xz(y_end, USB_OPEN_W, USB_OPEN_H, USB_OPEN_R, USB_OPEN_Z)
    bore_solid = cq.Solid.makeLoft([w_bore_start, w_bore_end], ruled=True)

    return cq.Workplane("XY").newObject([flare_solid]).union(cq.Workplane("XY").newObject([bore_solid]))


def _rounded_rect_wire_xy(z_pos, x_half, y_min, y_max, r):
    """Create a closed rounded-rectangle Wire on plane Z = z_pos."""
    yc = (y_min + y_max) / 2.0
    w = 2.0 * x_half
    l = y_max - y_min
    hw = w / 2.0
    hl = l / 2.0
    k = r * math.sqrt(2.0) / 2.0
    wp = (
        cq.Workplane("XY")
        .workplane(offset=z_pos)
        .moveTo(-hw + r, yc - hl)
        .lineTo(hw - r, yc - hl)
        .threePointArc((hw - r + k, yc - hl + r - k), (hw, yc - hl + r))
        .lineTo(hw, yc + hl - r)
        .threePointArc((hw - r + k, yc + hl - r + k), (hw - r, yc + hl))
        .lineTo(-hw + r, yc + hl)
        .threePointArc((-hw + r - k, yc + hl - r + k), (-hw, yc + hl - r))
        .lineTo(-hw, yc - hl + r)
        .threePointArc((-hw + r - k, yc - hl + r - k), (-hw + r, yc - hl))
        .close()
    )
    return wp.val()


def make_reference_electronics():
    """Create reference solids for Air780EGG (shifted by PCB_CY), GPS antenna, and 4G FPC antenna."""
    pcb = cq.Workplane("XY").center(0.0, PCB_CY).rect(PCB_W, PCB_L).extrude(PCB_T)
    usb = (
        cq.Workplane("XY")
        .workplane(offset=PCB_T)
        .center(USB_X, USB_Y + 3.5)
        .rect(9.0, 7.2)
        .extrude(3.2)
    )
    shield = (
        cq.Workplane("XY")
        .workplane(offset=PCB_T)
        .center(0.0, PCB_CY + 10.0)
        .rect(18.0, 18.0)
        .extrude(2.6)
    )
    sim = (
        cq.Workplane("XY")
        .workplane(offset=PCB_T)
        .center(0.0, PCB_CY - 5.0)
        .rect(14.5, 14.5)
        .extrude(1.8)
    )
    board_assy = pcb.union(usb).union(shield).union(sim)

    gps = (
        cq.Workplane("XY")
        .workplane(offset=GPS_Z_BOT)
        .center(GPS_CX, GPS_CY)
        .rect(GPS_W, GPS_L)
        .extrude(GPS_H)
    )

    lte = (
        cq.Workplane("XY")
        .workplane(offset=Z_TOP_INNER + 0.1)
        .center(LTE_CX, LTE_CY)
        .rect(LTE_W, LTE_L)
        .extrude(LTE_T)
    )
    return board_assy, gps, lte


def make_bottom_case():
    """Build V3 bottom shell: rigid outer envelope, stepped lip, slim M2 bosses, lowered GPS bay, USB-C."""
    bot_outer = (
        cq.Workplane("XY")
        .workplane(offset=Z_BOT_OUTER)
        .center(0.0, Y_CENTER)
        .rect(OUTER_W, OUTER_L)
        .extrude(Z_SPLIT - Z_BOT_OUTER)
        .edges("|Z")
        .fillet(FILLET_OUTER)
        .edges("<Z")
        .fillet(FILLET_TOP_BOT)
    )

    cavity = (
        cq.Workplane("XY")
        .workplane(offset=Z_BOT_INNER)
        .center(0.0, CAVITY_YC)
        .rect(INNER_W, CAVITY_L)
        .extrude(Z_SPLIT - Z_BOT_INNER + 1.0)
        .edges("|Z")
        .fillet(FILLET_CAVITY)
    )
    bot = bot_outer.cut(cavity)

    # Stepped alignment lip on inner wall perimeter (Z = Z_SPLIT .. Z_SPLIT + LIP_H)
    lip_x_half = INNER_W / 2.0 + LIP_W_SIDE           # 22.90 (1.40 mm from outer side wall)
    lip_y_min = Y_INNER_MIN - LIP_W_FRONT             # -28.50 (1.30 mm from outer front wall)
    lip_y_max = Y_INNER_MAX + LIP_W_SIDE              # +67.60 (1.40 mm from outer rear wall)
    lip_r_out = 1.60

    w_lip_bot = _rounded_rect_wire_xy(Z_SPLIT - 0.2, lip_x_half, lip_y_min, lip_y_max, lip_r_out)
    w_lip_mid = _rounded_rect_wire_xy(Z_SPLIT + LIP_H - LIP_CHAMFER, lip_x_half, lip_y_min, lip_y_max, lip_r_out)
    w_lip_top = _rounded_rect_wire_xy(
        Z_SPLIT + LIP_H,
        lip_x_half - LIP_CHAMFER,
        lip_y_min + LIP_CHAMFER,
        lip_y_max - LIP_CHAMFER,
        lip_r_out - LIP_CHAMFER,
    )
    lip_lower = cq.Workplane("XY").newObject([cq.Solid.makeLoft([w_lip_bot, w_lip_mid], ruled=True)])
    lip_bevel = cq.Workplane("XY").newObject([cq.Solid.makeLoft([w_lip_mid, w_lip_top], ruled=True)])
    lip = lip_lower.union(lip_bevel)

    lip_inner_cut = (
        cq.Workplane("XY")
        .workplane(offset=Z_SPLIT - 0.5)
        .center(0.0, CAVITY_YC)
        .rect(INNER_W, CAVITY_L)
        .extrude(LIP_H + 1.0)
        .edges("|Z")
        .fillet(FILLET_CAVITY)
    )
    lip = lip.cut(lip_inner_cut)

    # Relieve lip around 4 corner screw bosses & USB opening so corners seat flush at Z_SPLIT
    for sx, sy in SCREW_POS:
        boss_relief = (
            cq.Workplane("XY")
            .workplane(offset=Z_SPLIT - 0.5)
            .center(sx, sy)
            .circle(R_LIP_BOSS_RELIEF)
            .extrude(LIP_H + 1.0)
        )
        lip = lip.cut(boss_relief)

    usb_lip_relief = (
        cq.Workplane("XY")
        .workplane(offset=Z_SPLIT - 0.5)
        .center(0.0, (Y_OUTER_MIN - 1.0 + (-26.0)) / 2.0)
        .rect(2.0 * USB_LIP_RELIEF_HALF_W, -26.0 - (Y_OUTER_MIN - 1.0))
        .extrude(LIP_H + 1.0)
    )
    lip = lip.cut(usb_lip_relief)
    bot = bot.union(lip)

    # Slimmed corner bosses (R2.35) + through M2 holes (Phi 2.30) + bottom counterbores (Phi 4.40 x 1.80)
    for sx, sy in SCREW_POS:
        boss = (
            cq.Workplane("XY")
            .workplane(offset=Z_BOT_INNER)
            .center(sx, sy)
            .circle(R_BOSS)
            .extrude(Z_SPLIT - Z_BOT_INNER)
        ).intersect(bot_outer)
        hole = (
            cq.Workplane("XY")
            .workplane(offset=Z_BOT_OUTER - 0.5)
            .center(sx, sy)
            .circle(M2_SCREW_D / 2.0)
            .extrude(Z_SPLIT - Z_BOT_OUTER + 1.0)
        )
        csink = (
            cq.Workplane("XY")
            .workplane(offset=Z_BOT_OUTER - 0.1)
            .center(sx, sy)
            .circle(M2_CSINK_D / 2.0)
            .extrude(M2_CSINK_DEPTH + 0.1)
        )
        bot = bot.union(boss).cut(hole).cut(csink)

    # PCB support rails along left & right edges (shifted by PCB_CY)
    for rx in (-PCB_W / 2.0 + 1.2, PCB_W / 2.0 - 1.2):
        rail = (
            cq.Workplane("XY")
            .workplane(offset=Z_BOT_INNER)
            .center(rx, PCB_CY)
            .rect(2.4, PCB_L - 4.0)
            .extrude(Z_PCB_BOT - Z_BOT_INNER)
        )
        bot = bot.union(rail)

    # PCB lateral locating ribs (shifted by PCB_CY)
    for rx in (-PCB_W / 2.0 - TOL - 0.8, PCB_W / 2.0 + TOL + 0.8):
        rib = (
            cq.Workplane("XY")
            .workplane(offset=Z_BOT_INNER)
            .center(rx, PCB_CY)
            .rect(1.6, 36.0)
            .extrude(Z_PCB_TOP - Z_BOT_INNER + 0.6)
        )
        bot = bot.union(rib)

    # PCB rear stop ribs (shifted by PCB_CY)
    for sx_rib in (-15.5, 15.5):
        stop_rib = (
            cq.Workplane("XY")
            .workplane(offset=Z_BOT_INNER)
            .center(sx_rib, PCB_CY + PCB_L / 2.0 + TOL + 0.8)
            .rect(6.0, 1.6)
            .extrude(Z_PCB_TOP - Z_BOT_INNER + 0.6)
        )
        bot = bot.union(stop_rib)

    # V3 NEW: PCB front anti-push/pull stop blocks (clear of USB-C and corner bosses)
    front_stop_y = PCB_CY - PCB_L / 2.0 - TOL - 0.8  # -24.85
    for sx_rib in (-13.5, 13.5):
        front_stop = (
            cq.Workplane("XY")
            .workplane(offset=Z_BOT_INNER)
            .center(sx_rib, front_stop_y)
            .rect(4.0, 1.6)
            .extrude(Z_PCB_TOP - Z_BOT_INNER + 0.6)
        )
        bot = bot.union(front_stop)

    # V3 GPS Antenna lowered pedestal (Z = 2.70) + 3.80 mm rim (top Z = 6.50) + solder/coax channel
    gps_pedestal = (
        cq.Workplane("XY")
        .workplane(offset=Z_BOT_INNER)
        .center(GPS_CX, GPS_CY)
        .rect(GPS_W + 2.6, GPS_L + 2.6)
        .extrude(GPS_Z_BOT - Z_BOT_INNER)
    )
    gps_rim = (
        cq.Workplane("XY")
        .workplane(offset=GPS_Z_BOT)
        .center(GPS_CX, GPS_CY)
        .rect(GPS_W + 2.6, GPS_L + 2.6)
        .extrude(GPS_RIM_H)
        .cut(
            cq.Workplane("XY")
            .workplane(offset=GPS_Z_BOT)
            .center(GPS_CX, GPS_CY)
            .rect(GPS_W + 0.45, GPS_L + 0.45)
            .extrude(GPS_RIM_H + 0.2)
        )
    )
    # Center-to-south solder pad & coax channel: Z in [1.50, 2.70], W = 5.00, Y in [Y_GPS_MIN - 2.00, GPS_CY + 2.50]
    slot_y_min = Y_GPS_MIN - 2.00    # 44.20 (breaks cleanly through south rim outer face at 45.20)
    slot_y_max = GPS_CY + 2.50       # 58.00
    slot_yc = (slot_y_min + slot_y_max) / 2.0
    slot_len = slot_y_max - slot_y_min
    gps_solder_channel = (
        cq.Workplane("XY")
        .workplane(offset=GPS_Z_BOT - GPS_SLOT_DEPTH)
        .center(GPS_CX, slot_yc)
        .rect(GPS_SLOT_W, slot_len)
        .extrude(GPS_SLOT_DEPTH + 0.1)
    )
    # South rim exit notch: same 5.00 mm width, open from channel floor Z = 1.50 to rim top Z = 6.50
    notch_y_min = slot_y_min         # 44.20
    notch_y_max = Y_GPS_MIN + 1.00   # 47.20 (well inside inner rim face at 46.275)
    gps_rim_notch = (
        cq.Workplane("XY")
        .workplane(offset=GPS_Z_BOT - GPS_SLOT_DEPTH)
        .center(GPS_CX, (notch_y_min + notch_y_max) / 2.0)
        .rect(GPS_SLOT_W, notch_y_max - notch_y_min)
        .extrude(GPS_SLOT_DEPTH + GPS_RIM_H + 0.2)
    )
    bot = bot.union(gps_pedestal).union(gps_rim).cut(gps_solder_channel).cut(gps_rim_notch)

    # R4.5 Cable Routing Post for GPS coax
    cable_post = (
        cq.Workplane("XY")
        .workplane(offset=Z_BOT_INNER)
        .center(POST_CX, POST_CY)
        .circle(4.5)
        .extrude(Z_TOP_INNER - Z_BOT_INNER - 0.4)
    )
    bot = bot.union(cable_post)

    # 2x Support Posts pressing against 4G FPC outer non-radiating edges (clear of top cover recess walls)
    for px in (-18.2, 18.2):
        lte_support = (
            cq.Workplane("XY")
            .workplane(offset=Z_BOT_INNER)
            .center(px, LTE_CY)
            .circle(1.8)
            .extrude(Z_TOP_INNER + 0.1 - Z_BOT_INNER)
        )
        bot = bot.union(lte_support)

    # V3 USB-C generous racetrack cutout (bottom half)
    bot = bot.cut(make_usb_cutter())

    return bot


def make_top_cover():
    """Build V3 top cover: stepped groove, external M2 hex traps, RF thin windows, pinholes, USB-C."""
    top_outer = (
        cq.Workplane("XY")
        .workplane(offset=Z_SPLIT)
        .center(0.0, Y_CENTER)
        .rect(OUTER_W, OUTER_L)
        .extrude(Z_TOP_OUTER - Z_SPLIT)
        .edges("|Z")
        .fillet(FILLET_OUTER)
        .edges(">Z")
        .fillet(FILLET_TOP_BOT)
    )

    cavity = (
        cq.Workplane("XY")
        .workplane(offset=Z_SPLIT - 0.5)
        .center(0.0, CAVITY_YC)
        .rect(INNER_W, CAVITY_L)
        .extrude(Z_TOP_INNER - Z_SPLIT + 0.5)
        .edges("|Z")
        .fillet(FILLET_CAVITY)
    )
    top = top_outer.cut(cavity)

    # Stepped mating groove (Z = Z_SPLIT .. Z_SPLIT + LIP_H + LIP_CLEAR_AX = 4.25)
    groove_x_half = INNER_W / 2.0 + LIP_W_SIDE + LIP_CLEAR_RAD    # 23.10 (1.20 mm outer skirt)
    groove_y_min = Y_INNER_MIN - LIP_W_FRONT - LIP_CLEAR_RAD      # -28.70 (1.10 mm front skirt)
    groove_y_max = Y_INNER_MAX + LIP_W_SIDE + LIP_CLEAR_RAD       # +67.80 (1.20 mm rear skirt)
    groove_r_out = 1.80
    groove_h = LIP_H + LIP_CLEAR_AX                               # 1.85

    groove_w = 2.0 * groove_x_half
    groove_l = groove_y_max - groove_y_min
    groove_yc = (groove_y_min + groove_y_max) / 2.0
    groove_cut = (
        cq.Workplane("XY")
        .workplane(offset=Z_SPLIT - 0.1)
        .center(0.0, groove_yc)
        .rect(groove_w, groove_l)
        .extrude(groove_h + 0.1)
        .edges("|Z")
        .fillet(groove_r_out)
    )

    # Preserve solid corner seats (R2.80) and USB flanking wall thickness at Z_SPLIT
    for sx, sy in SCREW_POS:
        boss_keep = (
            cq.Workplane("XY")
            .workplane(offset=Z_SPLIT - 0.5)
            .center(sx, sy)
            .circle(R_GROOVE_BOSS_RELIEF)
            .extrude(groove_h + 1.0)
        )
        groove_cut = groove_cut.cut(boss_keep)

    usb_groove_keep = (
        cq.Workplane("XY")
        .workplane(offset=Z_SPLIT - 0.5)
        .center(0.0, (Y_OUTER_MIN - 1.0 + (-26.0)) / 2.0)
        .rect(2.0 * USB_GROOVE_RELIEF_HALF_W, -26.0 - (Y_OUTER_MIN - 1.0))
        .extrude(groove_h + 1.0)
    )
    groove_cut = groove_cut.cut(usb_groove_keep)
    top = top.cut(groove_cut)

    # Corner M2 slim bosses (R2.35) + 45-deg cone transition + R3.20 top hex cap (clipped to top_outer)
    hex_circum_d = M2_NUT_AF / math.cos(math.radians(30.0))  # 4.9652 mm
    for sx, sy in SCREW_POS:
        shaft_boss = (
            cq.Workplane("XY")
            .workplane(offset=Z_SPLIT)
            .center(sx, sy)
            .circle(R_BOSS)
            .extrude(Z_BOSS_CONE_BOT - Z_SPLIT)
        )
        cone_solid = cq.Solid.makeCone(
            R_BOSS,
            R_HEX_CAP,
            Z_BOSS_CONE_TOP - Z_BOSS_CONE_BOT,
            pnt=cq.Vector(sx, sy, Z_BOSS_CONE_BOT),
            dir=cq.Vector(0.0, 0.0, 1.0),
        )
        cone_wp = cq.Workplane("XY").newObject([cone_solid])
        cap_boss = (
            cq.Workplane("XY")
            .workplane(offset=Z_BOSS_CONE_TOP)
            .center(sx, sy)
            .circle(R_HEX_CAP)
            .extrude(Z_TOP_OUTER - Z_BOSS_CONE_TOP)
        )
        full_boss = shaft_boss.union(cone_wp).union(cap_boss).intersect(top_outer)

        through_hole = (
            cq.Workplane("XY")
            .workplane(offset=Z_SPLIT - 0.5)
            .center(sx, sy)
            .circle(M2_SCREW_D / 2.0)
            .extrude(Z_TOP_OUTER - Z_SPLIT + 1.0)
        )
        # Rotate hex so one vertex points toward the 45-deg outer corner (max min wall thickness >= 1.00 mm)
        hex_rot = 45.0 if (sx * sy > 0.0) else -45.0
        hex_pocket = (
            cq.Workplane("XY")
            .workplane(offset=Z_TOP_OUTER - M2_NUT_DEPTH)
            .center(sx, sy)
            .transformed(rotate=(0.0, 0.0, hex_rot))
            .polygon(6, hex_circum_d)
            .extrude(M2_NUT_DEPTH + 0.5)
        )
        top = top.union(full_boss).cut(through_hole).cut(hex_pocket)

    # PCB hold-down standoffs (shifted by PCB_CY)
    for px, py in [
        (-18.2, PCB_CY - 23.5),
        ( 18.2, PCB_CY - 23.5),
        (-18.2, PCB_CY + 23.5),
        ( 18.2, PCB_CY + 23.5),
    ]:
        hold = (
            cq.Workplane("XY")
            .workplane(offset=Z_PCB_TOP + 0.1)
            .center(px, py)
            .circle(1.2)
            .extrude(Z_TOP_INNER - (Z_PCB_TOP + 0.1))
        )
        top = top.union(hold)

    # GPS 0.60 mm thin plastic RF window (ceiling at Z = 8.80 -> 6.10 mm above Z = 2.70 pedestal)
    gps_recess = (
        cq.Workplane("XY")
        .workplane(offset=Z_TOP_INNER)
        .center(GPS_CX, GPS_CY)
        .rect(GPS_W + 0.5, GPS_L + 0.5)
        .extrude(0.6)
    )
    top = top.cut(gps_recess)

    # 4G FPC 0.40 mm ceiling recess + 4 retention tabs (shifted to V3 LTE_CY = 37.00)
    lte_recess = (
        cq.Workplane("XY")
        .workplane(offset=Z_TOP_INNER)
        .center(LTE_CX, LTE_CY)
        .rect(LTE_W + 0.5, LTE_L + 0.5)
        .extrude(0.4)
    )
    top = top.cut(lte_recess)

    for tx in (-12.0, 12.0):
        for ty_off in (-LTE_L / 2.0 - 0.5, LTE_L / 2.0 + 0.5):
            tab = (
                cq.Workplane("XY")
                .workplane(offset=Z_TOP_INNER - 0.8)
                .center(tx, LTE_CY + ty_off)
                .rect(4.0, 1.8)
                .extrude(0.8)
            )
            top = top.union(tab)

    # V3 USB-C generous racetrack cutout (upper half)
    top = top.cut(make_usb_cutter())

    # RST & BOOT pinholes (Phi 1.30 mm, shifted by PCB_CY)
    for bx, by in [(RST_X, RST_Y), (BOOT_X, BOOT_Y)]:
        pinhole = (
            cq.Workplane("XY")
            .workplane(offset=Z_TOP_INNER - 0.5)
            .center(bx, by)
            .circle(0.65)
            .extrude(WALL_TOP_BOT + 1.0)
        )
        top = top.cut(pinhole)

    # Status LED light-view slot (shifted by PCB_CY)
    led_hole = (
        cq.Workplane("XY")
        .workplane(offset=Z_TOP_INNER - 0.5)
        .center(LED_X, LED_Y)
        .slot2D(4.0, 1.8, 0)
        .extrude(WALL_TOP_BOT + 1.0)
    )
    top = top.cut(led_hole)

    return top


def _self_check(bot, top, board):
    """Run built-in B-Rep validity, solid count, bbox, and volume/interference checks."""
    bot_solids = bot.solids().vals()
    top_solids = top.solids().vals()
    bot_valid = bot.val().isValid()
    top_valid = top.val().isValid()

    bb_bot = bot.val().BoundingBox()
    bb_top = top.val().BoundingBox()
    xmin = min(bb_bot.xmin, bb_top.xmin)
    xmax = max(bb_bot.xmax, bb_top.xmax)
    ymin = min(bb_bot.ymin, bb_top.ymin)
    ymax = max(bb_bot.ymax, bb_top.ymax)
    zmin = min(bb_bot.zmin, bb_top.zmin)
    zmax = max(bb_bot.zmax, bb_top.zmax)

    bot_vol = bot.val().Volume()
    top_vol = top.val().Volume()
    bt_inter = bot.intersect(top).val().Volume()
    pcb_bot_inter = bot.intersect(board).val().Volume()
    pcb_top_inter = top.intersect(board).val().Volume()

    print("=== V3 Self-Check ===")
    print(f"Bottom_Case: valid={bot_valid}, solids={len(bot_solids)}, vol={bot_vol:.2f} mm^3, "
          f"bbox=({bb_bot.xlen:.2f} x {bb_bot.ylen:.2f} x {bb_bot.zlen:.2f})")
    print(f"Top_Cover  : valid={top_valid}, solids={len(top_solids)}, vol={top_vol:.2f} mm^3, "
          f"bbox=({bb_top.xlen:.2f} x {bb_top.ylen:.2f} x {bb_top.zlen:.2f})")
    print(f"Assembly BB: X=[{xmin:.2f}, {xmax:.2f}] ({xmax - xmin:.2f}), "
          f"Y=[{ymin:.2f}, {ymax:.2f}] ({ymax - ymin:.2f}), "
          f"Z=[{zmin:.2f}, {zmax:.2f}] ({zmax - zmin:.2f})")
    print(f"Interference: Bot^Top={bt_inter:.6f} mm^3, Bot^PCB={pcb_bot_inter:.6f} mm^3, Top^PCB={pcb_top_inter:.6f} mm^3")

    assert bot_valid and len(bot_solids) == 1, f"Bottom_Case invalid or multi-solid ({len(bot_solids)})"
    assert top_valid and len(top_solids) == 1, f"Top_Cover invalid or multi-solid ({len(top_solids)})"
    assert abs((xmax - xmin) - OUTER_W) < 0.02, "Outer width mismatch"
    assert abs((ymax - ymin) - OUTER_L) < 0.02, "Outer length mismatch"
    assert abs((zmax - zmin) - (Z_TOP_OUTER - Z_BOT_OUTER)) < 0.02, "Outer height mismatch"
    assert bt_inter < 1e-4, f"Bottom/Top interference detected: {bt_inter}"
    assert pcb_bot_inter < 1e-4 and pcb_top_inter < 1e-4, "Enclosure/PCB interference detected"


def main():
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
    os.makedirs(out_dir, exist_ok=True)

    print("Building Bottom Case (V3)...")
    bot = make_bottom_case()
    print("Building Top Cover (V3)...")
    top = make_top_cover()
    print("Building Reference Electronics (V3)...")
    board, gps, lte = make_reference_electronics()

    _self_check(bot, top, board)

    cq.exporters.export(bot, os.path.join(out_dir, "Bottom_Case.step"))
    cq.exporters.export(top, os.path.join(out_dir, "Top_Cover.step"))
    cq.exporters.export(bot, os.path.join(out_dir, "Bottom_Case.stl"))
    cq.exporters.export(top, os.path.join(out_dir, "Top_Cover.stl"))

    assy = cq.Assembly(name="Air780EGG_Enclosure_Assembly_V3")
    assy.add(bot, name="Bottom_Case", color=cq.Color(0.22, 0.25, 0.30, 1.0))
    assy.add(top, name="Top_Cover", color=cq.Color(0.85, 0.87, 0.90, 0.85))
    assy.add(board, name="Air780EGG_PCB_Ref", color=cq.Color(0.35, 0.15, 0.45, 1.0))
    assy.add(gps, name="GPS_Antenna_Ref", color=cq.Color(0.75, 0.65, 0.55, 1.0))
    assy.add(lte, name="LTE_4G_FPC_Ref", color=cq.Color(0.15, 0.15, 0.15, 1.0))

    assy.save(os.path.join(out_dir, "Air780EGG_Assembly.step"))
    print("V3 STEP and STL files exported to:", out_dir)


if __name__ == "__main__":
    main()
