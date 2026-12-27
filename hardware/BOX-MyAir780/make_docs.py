"""Generate detailed engineering layout & antenna routing/assembly drawings for Air780EGG V3 in MyAir780/docs/."""
import os
import math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import FancyBboxPatch, RegularPolygon

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs")
os.makedirs(OUT_DIR, exist_ok=True)

# ── V3 精确几何常量（单位：mm） ──────────────────────────────────────────
OUTER_W, OUTER_L = 48.6, 98.8
X_MIN, X_MAX = -24.3, 24.3
Y_MIN, Y_MAX = -29.8, 69.0

X_IN_MIN, X_IN_MAX = -21.9, 21.9      # 侧壁厚 2.4 mm -> 内腔宽 43.8 mm
Y_IN_MIN, Y_IN_MAX = -27.6, 66.6      # 前端壁厚 2.2 mm，后壁厚 2.4 mm

PCB_W, PCB_L = 38.8, 51.2
PCB_CY = 1.8                          # V3 整体向 +Y 平移 1.8 mm
PCB_Y_MIN, PCB_Y_MAX = PCB_CY - PCB_L / 2.0, PCB_CY + PCB_L / 2.0  # [-23.8, +27.4]

SCREW_COORDS = [(-20.9, -26.4), (20.9, -26.4), (-20.9, 65.6), (20.9, 65.6)]
R_BOSS = 2.35                         # 内腔加强柱半径（与 PCB 底角净空 0.65 mm）
M2_NUT_AF = 4.30                      # 顶面六角防转沉槽对边宽
M2_NUT_R = M2_NUT_AF / (2.0 * math.cos(math.pi / 6.0))

RST_POS = (-9.51, -21.91)
BOOT_POS = (9.55, -21.92)
LED_POS = (3.20, -16.40)
IPEX_GPS = (-10.60, 25.67)
IPEX_4G = (9.90, 25.65)

LTE_CX, LTE_CY = 0.0, 37.0            # 4G FPC 40×15 (槽 Y ∈ [29.2, 44.8])
GPS_CX, GPS_CY = -7.2, 55.5           # GPS 18×18×4 (围框内腔 Y ∈ [46.2, 64.8])
POST_CX, POST_CY = 12.5, 55.5         # R4.5 理线柱


def draw_step_lip_indicator(ax):
    """在俯视图上用青色点划线示意全周阶梯子母止口（避让四角螺柱 R2.8 与 USB 开口）。"""
    lip_kw = dict(color="#00838F", linewidth=1.6, linestyle=(0, (4, 2)), zorder=3)
    ax.plot([-22.4, -22.4], [-23.2, 62.4], **lip_kw)
    ax.plot([22.4, 22.4], [-23.2, 62.4], **lip_kw)
    ax.plot([-17.8, 17.8], [67.1, 67.1], **lip_kw)
    ax.plot([-17.8, -8.2], [-28.05, -28.05], **lip_kw)
    ax.plot([8.2, 17.8], [-28.05, -28.05], **lip_kw)


def draw_top_layout():
    fig = plt.figure(figsize=(13.8, 9.0), dpi=180)
    ax = fig.add_axes([0.02, 0.04, 0.455, 0.92])
    ax.set_xlim(-37.5, 33.5)
    ax.set_ylim(-39.5, 83.5)
    ax.set_aspect("equal")
    ax.axis("off")

    # 1. 外壳外轮廓与内腔轮廓
    shell = FancyBboxPatch(
        (X_MIN, Y_MIN), OUTER_W, OUTER_L,
        boxstyle="round,pad=0,rounding_size=2.5",
        facecolor="#EAECEF", edgecolor="#2C3E50", linewidth=2.0, zorder=1
    )
    ax.add_patch(shell)

    inner = FancyBboxPatch(
        (X_IN_MIN, Y_IN_MIN), X_IN_MAX - X_IN_MIN, Y_IN_MAX - Y_IN_MIN,
        boxstyle="round,pad=0,rounding_size=1.2",
        facecolor="#F8F9FA", edgecolor="#7F8C8D", linewidth=1.0, linestyle="--", zorder=2
    )
    ax.add_patch(inner)

    # 阶梯子母止口示意
    draw_step_lip_indicator(ax)

    # 2. USB-C 宽松开口（14.4×8.2 R3.0 + 外侧 0.6×45° 导向倒角 + 后方 3.8 mm 敞开通道）
    ax.add_patch(patches.Rectangle(
        (-7.2, Y_IN_MIN), 14.4, PCB_Y_MIN - Y_IN_MIN,
        facecolor="#CFD8DC", edgecolor="#607D8B", linewidth=0.8, linestyle=":", alpha=0.7, zorder=3
    ))
    ax.add_patch(patches.Rectangle(
        (-7.2, Y_MIN), 14.4, Y_IN_MIN - Y_MIN,
        facecolor="#546E7A", edgecolor="#263238", linewidth=1.1, zorder=4
    ))
    ax.plot([-7.8, -7.2], [Y_MIN, Y_MIN + 0.6], color="#263238", linewidth=1.1, zorder=5)
    ax.plot([7.8, 7.2], [Y_MIN, Y_MIN + 0.6], color="#263238", linewidth=1.1, zorder=5)
    ax.text(
        0, -32.4,
        "USB-C 宽松跑道孔 14.4×8.2 (R3.0)\n+ 外侧 0.6×45° 倒角 + 3.8mm 敞开通道",
        ha="center", va="top", fontsize=7.6, color="#263238", fontweight="bold"
    )

    # 3. PCB 主控区（整体向 +Y 平移 1.8 mm -> Y ∈ [-23.8, +27.4]）
    pcb = patches.Rectangle(
        (-PCB_W / 2.0, PCB_Y_MIN), PCB_W, PCB_L,
        facecolor="#C8E6C9", edgecolor="#2E7D32", linewidth=1.5, alpha=0.88, zorder=4
    )
    ax.add_patch(pcb)
    ax.text(
        0, 5.5,
        "Air780EGG 主控区\n38.80 × 51.20 mm\n中心 Y=+1.8 (Y∈[-23.8, +27.4])\n板底 Z=0.0, 板顶 Z=1.6",
        ha="center", va="center", fontsize=7.9, color="#1B5E20", fontweight="bold", zorder=6
    )

    # 支撑导轨（同步平移至 Y = +1.8）
    for rx in (-18.2, 18.2):
        ax.add_patch(patches.Rectangle(
            (rx - 1.2, PCB_CY - 23.6), 2.4, 47.2,
            facecolor="#81C784", edgecolor="#1B5E20", linewidth=0.7, alpha=0.65, zorder=5
        ))

    # 前端 2 处防推拉挡块 (X=±13.5, Y=-24.85, 4.0×1.6)
    for bx in (-13.5, 13.5):
        ax.add_patch(patches.Rectangle(
            (bx - 2.0, -24.85 - 0.8), 4.0, 1.6,
            facecolor="#388E3C", edgecolor="#1B5E20", linewidth=0.9, zorder=6
        ))
    ax.annotate(
        "防推拉挡块\n(±13.5,-24.85)",
        xy=(-14.5, -24.85), xytext=(-26.0, -15.0),
        ha="right", va="center", fontsize=6.8, color="#1B5E20", fontweight="bold",
        arrowprops=dict(arrowstyle="->", color="#1B5E20", lw=0.9, shrinkA=0, shrinkB=2),
        zorder=8
    )

    # 4. RST / BOOT 针孔与状态 LED 观察窗
    for (x, y), lbl in [(RST_POS, "RST Φ1.3"), (BOOT_POS, "BOOT Φ1.3")]:
        ax.add_patch(patches.Circle((x, y), 0.95, facecolor="#E74C3C", edgecolor="#922B21", zorder=7))
        ax.text(x, y + 1.8, lbl, ha="center", va="bottom", fontsize=7.0, color="#922B21", fontweight="bold", zorder=7)

    ax.add_patch(FancyBboxPatch(
        (LED_POS[0] - 2.0, LED_POS[1] - 0.9), 4.0, 1.8,
        boxstyle="round,pad=0,rounding_size=0.8",
        facecolor="#F39C12", edgecolor="#B7950B", zorder=7
    ))
    ax.text(LED_POS[0], LED_POS[1] + 1.6, "LED 窗 4.0×1.8", ha="center", va="bottom", fontsize=7.0, color="#9A7D0A", fontweight="bold", zorder=7)

    # 5. IPEX 接口
    ax.add_patch(patches.Circle(IPEX_GPS, 1.15, facecolor="#F1C40F", edgecolor="#7D6608", zorder=7))
    ax.text(IPEX_GPS[0], IPEX_GPS[1] - 2.0, "GPS IPEX\n(-10.60,25.67)", ha="center", va="top", fontsize=6.6, color="#7D6608", fontweight="bold", zorder=7)
    ax.add_patch(patches.Circle(IPEX_4G, 1.15, facecolor="#F1C40F", edgecolor="#7D6608", zorder=7))
    ax.text(IPEX_4G[0], IPEX_4G[1] - 2.0, "4G IPEX\n(9.90,25.65)", ha="center", va="top", fontsize=6.6, color="#7D6608", fontweight="bold", zorder=7)

    # 6. 4G FPC 天线 (0.0, +37.0), 40×15 + 浅槽 + 4 压舌 + 2 下盖支撑柱
    ax.add_patch(patches.Rectangle(
        (-20.25, 29.2), 40.5, 15.6,
        facecolor="#FFF3E0", edgecolor="#FB8C00", linewidth=0.9, linestyle=":", alpha=0.85, zorder=4
    ))
    ax.add_patch(patches.Rectangle(
        (-20.0, LTE_CY - 7.5), 40.0, 15.0,
        facecolor="#FFE0B2", edgecolor="#E65100", linewidth=1.4, linestyle="--", alpha=0.9, zorder=5
    ))
    ax.text(
        0, LTE_CY,
        "4G FPC 天线 (40 × 15 mm)\n中心 (0.0, +37.0) · 上盖 0.4mm 浅槽\n+ 4×压舌卡扣 + 2×下盖支撑柱",
        ha="center", va="center", fontsize=7.5, color="#BF360C", fontweight="bold", zorder=7
    )
    for tx in (-12.0, 12.0):
        for ty in (29.0, 45.0):
            ax.add_patch(patches.Rectangle((tx - 2.0, ty - 0.55), 4.0, 1.1, facecolor="#E65100", zorder=6))
    for px in (-18.5, 18.5):
        ax.add_patch(patches.Circle((px, LTE_CY), 1.6, facecolor="none", edgecolor="#1565C0", linewidth=1.3, zorder=6))

    # 7. GPS 陶瓷天线 (-7.2, +55.5), 18×18×4 + 围框 + 背面焊点/同轴线引出槽
    ax.add_patch(patches.Rectangle(
        (GPS_CX - 10.3, GPS_CY - 10.3), 20.6, 20.6,
        facecolor="#EFEBE9", edgecolor="#8D6E63", linewidth=1.0, zorder=4
    ))
    ax.add_patch(patches.Rectangle(
        (GPS_CX - 9.0, GPS_CY - 9.0), 18.0, 18.0,
        facecolor="#D7CCC8", edgecolor="#5D4037", linewidth=1.5, zorder=5
    ))
    # 背面焊点与同轴线引出槽（宽 5.0 mm，深 1.2 mm，中心向南贯通至围框前缘）
    ax.add_patch(patches.Rectangle(
        (GPS_CX - 2.5, 44.8), 5.0, 12.2,
        facecolor="#FFCCBC", edgecolor="#BF360C", linewidth=1.1, linestyle="--", alpha=0.88, zorder=6
    ))
    # 将 GPS 标题放于焊点槽上方空白处（Y=60.8），避免压到槽线
    ax.text(
        GPS_CX, 60.9,
        "GPS 陶瓷天线 18×18×4\n底座 Z=2.70 (净高 6.10)",
        ha="center", va="center", fontsize=6.7, color="#3E2723", fontweight="bold", zorder=7
    )
    ax.annotate(
        "焊点/出线槽\n宽5.0×深1.2",
        xy=(GPS_CX - 2.3, 49.0), xytext=(-26.0, 49.0),
        ha="right", va="center", fontsize=6.8, color="#BF360C", fontweight="bold",
        arrowprops=dict(arrowstyle="->", color="#BF360C", lw=0.9, shrinkA=0, shrinkB=2),
        zorder=8
    )

    # 8. 右侧理线柱 (12.5, +55.5) R4.5
    ax.add_patch(patches.Circle((POST_CX, POST_CY), 4.5, facecolor="#80CBC4", edgecolor="#00695C", linewidth=1.3, zorder=5))
    ax.text(POST_CX, POST_CY, "R4.5\n理线柱", ha="center", va="center", fontsize=7.4, color="#004D40", fontweight="bold", zorder=6)

    # 9. 四角直通 M2 紧固（加强柱 R2.35 + 通孔 Φ2.3 + 顶面六角防转沉槽 4.3）
    for sx, sy in SCREW_COORDS:
        ax.add_patch(patches.Circle((sx, sy), R_BOSS, facecolor="#CFD8DC", edgecolor="#455A64", linewidth=1.0, zorder=6))
        hex_patch = RegularPolygon(
            (sx, sy), numVertices=6, radius=M2_NUT_R, orientation=math.radians(30),
            facecolor="none", edgecolor="#D81B60", linewidth=1.25, zorder=7
        )
        ax.add_patch(hex_patch)
        ax.add_patch(patches.Circle((sx, sy), 1.15, facecolor="#FFFFFF", edgecolor="#263238", linewidth=0.9, zorder=8))

    # 标注螺柱与 PCB 净空（放在左侧下方走廊，彻底避开底部 USB 标注）
    ax.annotate(
        "M2直通+顶面六角沉槽\nR2.35柱(距PCB净空0.65)",
        xy=(-20.9, -26.4), xytext=(-25.8, -28.0),
        ha="right", va="center", fontsize=6.6, color="#AD1457", fontweight="bold",
        arrowprops=dict(arrowstyle="->", color="#AD1457", lw=0.9, shrinkA=0, shrinkB=2),
        zorder=8
    )

    # 10. 尺寸标注线
    ax.annotate("", xy=(X_MIN, 71.8), xytext=(X_MAX, 71.8), arrowprops=dict(arrowstyle="<->", color="#2C3E50", lw=1.1))
    ax.text(0, 72.9, "外形宽度 48.6 mm（内腔 43.8 mm）", ha="center", va="bottom", fontsize=8.3, fontweight="bold", color="#2C3E50")

    ax.annotate("", xy=(27.6, Y_MIN), xytext=(27.6, Y_MAX), arrowprops=dict(arrowstyle="<->", color="#2C3E50", lw=1.1))
    ax.text(28.9, 19.6, "外形长度 98.8 mm（高 13.8 mm）", ha="left", va="center", rotation=90, fontsize=8.3, fontweight="bold", color="#2C3E50")

    # 顶部图例（位于 Y=82 以上，与“外形宽度”完全分离）
    legend_handles = [
        patches.Patch(facecolor="none", edgecolor="#D81B60", linewidth=1.3, label="顶面 M2 六角沉槽"),
        plt.Line2D([0], [0], color="#00838F", lw=1.6, linestyle=(0, (4, 2)), label="全周阶梯止口"),
        patches.Patch(facecolor="#FFCCBC", edgecolor="#BF360C", linestyle="--", label="GPS 焊点/出线槽"),
    ]
    ax.legend(handles=legend_handles, loc="upper center", bbox_to_anchor=(0.52, 1.00),
              frameon=True, facecolor="white", edgecolor="#CFD8DC", fontsize=6.9, ncol=3, handlelength=1.6, columnspacing=0.9)

    # 11. 右侧 V3 规格说明面板
    ax_txt = fig.add_axes([0.485, 0.04, 0.495, 0.92])
    ax_txt.axis("off")
    spec_text = (
        "Air780EGG 外壳 V3 · 俯视安装尺寸与定位说明\n"
        "════════════════════════════════════════════════\n\n"
        "1. 外形、壁厚与阶梯子母止口（V3 升级，单位：mm）\n"
        "   • 外形尺寸：48.6 × 98.8 × 13.8 mm（X∈[-24.3,+24.3], Y∈[-29.8,+69.0], R2.5）\n"
        "   • 壁厚分布：侧/后壁 2.4 mm（内腔 X∈[-21.9,+21.9], Ymax=+66.6）；\n"
        "     前端壁 2.2 mm（Ymin=-27.6）。总高 Z=-3.8~+10.0（分型面 Z=2.4）\n"
        "   • 全周阶梯子母止口：下盖内唇高 1.6×宽 1.0 mm，单边径向间隙 0.20 mm，\n"
        "     顶留 0.25 mm 轴向间隙，四角螺柱与 USB 处平滑避让；正/倒放 100% 免支撑。\n\n"
        "2. 四角直通 M2 紧固与外置防转螺母（V3 升级）\n"
        "   • 螺丝坐标：(±20.9, -26.4) 与 (±20.9, +65.6)，直通孔 Φ2.3 mm\n"
        "   • 内腔加强柱收细至 R2.35 mm（与 PCB 底角净空 0.65 mm，彻底零干涉）\n"
        "   • 底面 Ø4.4×深 1.8 mm 圆沉孔 + 顶面 4.3×深 1.8 mm M2 六角防转沉槽\n"
        "   • 紧固件：4× M2×12 mm 沉头/盘头机丝 + 4× M2 标准六角螺母\n"
        "     （上下两端完全齐平不凸出，单手拧紧不打转）。\n\n"
        "3. 开发板平移、USB-C 宽松开口与功能开孔（V3 升级）\n"
        "   • PCB（38.8×51.2×1.6 mm）：整体向 +Y 平移 1.8 mm（中心 Y=+1.8, Y∈[-23.8,+27.4]）\n"
        "   • USB-C 开口：前壁 2.2 mm + 后方 3.8 mm 敞开通道，开 14.4×8.2 mm（R3.0）\n"
        "     直通跑道孔 + 外侧 0.6×45° 导向倒角，兼容各类较粗 Type-C 护套。\n"
        "   • 新增前端 2 处防推拉挡块：(±13.5, -24.85)，防止插拔 USB 推动主板。\n"
        "   • 同步平移开孔：RST (-9.51, -21.91) Φ1.3 | BOOT (+9.55, -21.92) Φ1.3\n"
        "     状态 LED 观察窗 (+3.20, -16.40) 4.0×1.8 mm 跑道孔\n"
        "     IPEX 座：GPS (-10.60, +25.67) | 4G (+9.90, +25.65)\n\n"
        "4. 双天线固定结构（V3 升级）\n"
        "   • 4G FPC（40×15 mm）：中心 (0.0, +37.0)（Y∈[29.2, 44.8]），\n"
        "     上盖内顶 0.4 mm 浅槽 + 4×防脱压舌 + 下盖 2×边缘支撑柱。\n"
        "   • GPS 陶瓷天线（18×18×4 mm）：中心 (-7.2, +55.5)（Y∈[46.2, 64.8]），\n"
        "     下盖底座较 V2 降 2.0 mm 至 Z=2.70 mm（至上盖 0.6mm 薄窗净高 6.10 mm），\n"
        "     围框高 3.8 mm，底座新增深 1.2×宽 5.0 mm 中心-前缘背面焊点与同轴线\n"
        "     引出槽；右侧设 R4.5 理线柱 (12.5, +55.5) 收纳 85 mm 馈线。"
    )
    ax_txt.text(0.0, 0.99, spec_text, va="top", ha="left", fontsize=8.85, linespacing=1.42, color="#1F2937")

    for ext in ("png", "pdf"):
        fig.savefig(os.path.join(OUT_DIR, f"01_top_layout_and_dimensions.{ext}"))
    plt.close(fig)


def draw_routing_and_assembly():
    fig = plt.figure(figsize=(13.8, 9.0), dpi=180)
    ax = fig.add_axes([0.02, 0.04, 0.455, 0.92])
    ax.set_xlim(-31.0, 31.0)
    ax.set_ylim(-36.5, 79.0)
    ax.set_aspect("equal")
    ax.axis("off")

    # 外壳与内腔
    shell = FancyBboxPatch(
        (X_MIN, Y_MIN), OUTER_W, OUTER_L,
        boxstyle="round,pad=0,rounding_size=2.5",
        facecolor="#F4F6F7", edgecolor="#34495E", linewidth=1.8, zorder=1
    )
    ax.add_patch(shell)
    ax.add_patch(FancyBboxPatch(
        (X_IN_MIN, Y_IN_MIN), X_IN_MAX - X_IN_MIN, Y_IN_MAX - Y_IN_MIN,
        boxstyle="round,pad=0,rounding_size=1.2",
        facecolor="#FFFFFF", edgecolor="#B0BEC5", linewidth=0.9, linestyle="--", zorder=2
    ))

    # USB-C 宽松开口与敞开通道
    ax.add_patch(patches.Rectangle((-7.2, Y_IN_MIN), 14.4, PCB_Y_MIN - Y_IN_MIN, facecolor="#ECEFF1", edgecolor="#90A4AE", linewidth=0.7, linestyle=":", zorder=3))
    ax.add_patch(patches.Rectangle((-7.2, Y_MIN), 14.4, Y_IN_MIN - Y_MIN, facecolor="#607D8B", edgecolor="#37474F", linewidth=1.0, zorder=3))
    ax.text(0, -31.8, "USB-C 14.4×8.2 宽松开口", ha="center", va="top", fontsize=7.6, color="#37474F", fontweight="bold")

    # PCB（平移后 Y ∈ [-23.8, +27.4]）
    ax.add_patch(patches.Rectangle((-PCB_W / 2.0, PCB_Y_MIN), PCB_W, PCB_L, facecolor="#E8F5E9", edgecolor="#66BB6A", linewidth=1.2, zorder=3))
    ax.text(0, -7.5, "Air780EGG 主板\n(Y ∈ [-23.8, +27.4])", ha="center", va="center", fontsize=8.0, color="#2E7D32", fontweight="bold", zorder=4)

    # 前端防推拉挡块
    for bx in (-13.5, 13.5):
        ax.add_patch(patches.Rectangle((bx - 2.0, -24.85 - 0.8), 4.0, 1.6, facecolor="#43A047", edgecolor="#1B5E20", linewidth=0.8, zorder=4))

    # 4G FPC（中心 0.0, +37.0）——标签移至左侧避开斜向蓝线
    ax.add_patch(patches.Rectangle((-20.0, LTE_CY - 7.5), 40.0, 15.0, facecolor="#FFF3E0", edgecolor="#FB8C00", linewidth=1.2, linestyle="--", zorder=3))
    ax.text(-10.5, 39.8, "4G FPC\n(0.0, +37.0)", ha="center", va="center", fontsize=7.2, color="#E65100", fontweight="bold", zorder=4)

    # GPS 陶瓷天线（中心 -7.2, +55.5）+ 背面焊点/同轴线引出槽
    ax.add_patch(patches.Rectangle((GPS_CX - 10.3, GPS_CY - 10.3), 20.6, 20.6, facecolor="#F5F0EE", edgecolor="#A1887F", linewidth=0.9, zorder=3))
    ax.add_patch(patches.Rectangle((GPS_CX - 9.0, GPS_CY - 9.0), 18.0, 18.0, facecolor="#EFEBE9", edgecolor="#6D4C41", linewidth=1.4, zorder=4))
    ax.add_patch(patches.Rectangle((GPS_CX - 2.5, 44.8), 5.0, 12.2, facecolor="#FFCCBC", edgecolor="#D84315", linewidth=1.0, linestyle="--", alpha=0.85, zorder=5))
    ax.text(GPS_CX, 60.9, "GPS 陶瓷面朝上\n底座 Z=2.70", ha="center", va="center", fontsize=6.9, color="#4E342E", fontweight="bold", zorder=6)

    # 理线柱 (12.5, +55.5) R4.5
    ax.add_patch(patches.Circle((POST_CX, POST_CY), 4.5, facecolor="#B2DFDB", edgecolor="#00695C", linewidth=1.4, zorder=4))
    ax.text(POST_CX, POST_CY, "R4.5\n理线柱", ha="center", va="center", fontsize=7.3, color="#004D40", fontweight="bold", zorder=5)

    # 四角直通螺丝柱 + 六角沉槽示意
    for sx, sy in SCREW_COORDS:
        ax.add_patch(patches.Circle((sx, sy), R_BOSS, facecolor="#CFD8DC", edgecolor="#455A64", linewidth=0.9, zorder=4))
        ax.add_patch(RegularPolygon((sx, sy), 6, radius=M2_NUT_R, orientation=math.radians(30),
                                    facecolor="none", edgecolor="#D81B60", linewidth=1.0, zorder=5))
        ax.add_patch(patches.Circle((sx, sy), 1.1, facecolor="#FFFFFF", edgecolor="#263238", linewidth=0.8, zorder=6))

    # IPEX 接口（V3 新坐标）
    ax.add_patch(patches.Circle(IPEX_GPS, 1.3, facecolor="#FBC02D", edgecolor="#F57F17", zorder=7))
    ax.add_patch(patches.Circle(IPEX_4G, 1.3, facecolor="#FBC02D", edgecolor="#F57F17", zorder=7))
    ax.text(IPEX_GPS[0] - 0.5, IPEX_GPS[1] - 2.2, "GPS IPEX", ha="center", va="top", fontsize=7.0, color="#7D6608", fontweight="bold", zorder=8)
    ax.text(IPEX_4G[0] + 0.5, IPEX_4G[1] + 2.2, "4G IPEX", ha="center", va="bottom", fontsize=7.0, color="#7D6608", fontweight="bold", zorder=8)

    # GPS 85mm 馈线（蓝色）：从背面焊点中心 (-7.2, 55.5) 沿 5mm 槽向南引出 -> 绕右侧 R4.5 理线柱 -> 接 GPS IPEX (-10.60, 25.67)
    gps_x = [-7.2, -7.2, -7.2, 3.8, 13.8, 18.2, 17.6, 12.5, 7.2, 4.2, -2.5, -10.60]
    gps_y = [55.5, 50.0, 45.2, 45.2, 48.5, 54.0, 58.8, 61.3, 56.5, 48.0, 35.0, 25.67]
    ax.plot(gps_x, gps_y, color="#0277BD", linewidth=2.6, zorder=6, label="GPS 85mm 馈线（经背面引出槽绕柱）")
    ax.add_patch(patches.Circle((-7.2, 55.5), 1.1, facecolor="#0277BD", edgecolor="white", linewidth=0.8, zorder=7))
    # 标注放于理线柱上方且加白底框，避开 GPS 围框与右上螺柱
    ax.text(
        11.2, 63.3, "绕 R4.5 柱收纳",
        ha="center", va="bottom", fontsize=7.0, color="#01579B", fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.88), zorder=8
    )

    # 4G 50mm 馈线（橙色）：从 4G FPC 中下侧 (1.5, 29.8) 引出 -> 柔和圆弧绕过中区 -> 接入 4G IPEX (9.90, 25.65)
    lte_x = [1.5, -2.0, -3.5, 0.5, 7.5, 11.8, 9.90]
    lte_y = [29.8, 24.5, 18.5, 15.2, 16.5, 21.8, 25.65]
    ax.plot(lte_x, lte_y, color="#E65100", linewidth=2.6, zorder=6, label="4G 50mm 馈线（大圆弧走线）")
    ax.add_patch(patches.Circle((1.5, 29.8), 1.0, facecolor="#E65100", edgecolor="white", linewidth=0.8, zorder=7))
    ax.text(2.5, 12.8, "4G 50mm 馈线大圆弧走线", ha="center", va="top", fontsize=7.4, color="#BF360C", fontweight="bold", zorder=7)

    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.00), frameon=True, facecolor="white", edgecolor="#CFD8DC", fontsize=7.4)

    # 右侧装配步骤说明面板
    ax_txt = fig.add_axes([0.485, 0.04, 0.495, 0.92])
    ax_txt.axis("off")
    guide_text = (
        "Air780EGG 外壳 V3 · 馈线走线与装配步骤说明\n"
        "════════════════════════════════════════════════\n\n"
        "【准备物料】\n"
        "  • 3D 打印件：Bottom_Case.stl、Top_Cover.stl（PETG/PLA，均 100% 免支撑）\n"
        "  • 紧固件：M2×12 mm 沉头或盘头机丝 ×4，M2 标准六角螺母 ×4\n"
        "  • 电子件：Air780EGG 裸板、GPS 陶瓷天线(18×18×4)、4G FPC 天线(40×15)\n\n"
        "【装配步骤（5 步）】\n"
        "  Step 1：固定 4G FPC 天线（上盖内侧）\n"
        "    撕去背胶，将 4G FPC 贴入上盖内顶 Y∈[29.2, 44.8] 的 0.4 mm 浅槽，\n"
        "    确保长边卡入 4 个防脱压舌内；50 mm 馈线从靠近 PCB 侧引出。\n\n"
        "  Step 2：放置 GPS 陶瓷天线（下盖 Z=2.70 底座）\n"
        "    将 GPS 天线白色陶瓷面【朝上】放入围框内，背面中心焊点与同轴线\n"
        "    顺入深 1.2×宽 5.0 mm 引出槽；85 mm 馈线从南缘缺口穿出，\n"
        "    富余线长顺时针绕右侧 R4.5 理线柱 (12.5, +55.5) 收纳防折弯。\n\n"
        "  Step 3：扣合 IPEX 接头与放入主板\n"
        "    将 GPS 与 4G 的 IPEX 一代插头垂直扣紧至主板 (-10.60, +25.67) 与\n"
        "    (+9.90, +25.65)；再将主板水平放入下盖导轨，前端紧靠 2 处防推拉\n"
        "    挡块 (±13.5, -24.85)，USB-C 正对 14.4×8.2 mm 宽松开口。\n\n"
        "  Step 4：阶梯子母止口对位合盖\n"
        "    沿全周阶梯子母止口合上上盖（压柱压住板角、2 支撑柱轻抵 4G FPC\n"
        "    边缘），确认止口完全贴合、四周缝隙均匀无卡线。\n\n"
        "  Step 5：外置螺母直通锁紧（单手防转）\n"
        "    将 4 颗 M2 标准六角螺母压入上盖顶面 4.3×1.8 mm 六角防转沉槽，\n"
        "    自下盖底面 Ø4.4×1.8 mm 沉孔穿入 M2×12 mm 机丝均匀拧紧，\n"
        "    螺帽与螺母上下两端均完全齐平不凸出。"
    )
    ax_txt.text(0.0, 0.99, guide_text, va="top", ha="left", fontsize=8.9, linespacing=1.42, color="#1F2937")

    for ext in ("png", "pdf"):
        fig.savefig(os.path.join(OUT_DIR, f"02_antenna_routing_and_assembly.{ext}"))
    plt.close(fig)


if __name__ == "__main__":
    draw_top_layout()
    draw_routing_and_assembly()
    print("Generated V3 docs in:", OUT_DIR)
