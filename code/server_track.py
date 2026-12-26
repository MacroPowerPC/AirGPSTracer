#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""轨迹计算、平滑抽稀与多格式导出工具（主表与出行归档共用）。"""
import csv
import io
import math
import time
from datetime import datetime, timedelta, timezone
from xml.sax.saxutils import escape as xml_escape

BJ_TZ = timezone(timedelta(hours=8))


def fmt_utc(u):
    if u is None:
        return ""
    return datetime.fromtimestamp(int(u), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fmt_bj(u):
    if u is None:
        return ""
    return datetime.fromtimestamp(int(u), BJ_TZ).strftime("%Y-%m-%d %H:%M:%S")


def fmt_iso_bj(iso_str):
    if not iso_str:
        return "-"
    try:
        dt = datetime.fromisoformat(str(iso_str))
        return dt.astimezone(BJ_TZ).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return str(iso_str)


def seg_dist_m(p, a, b):
    """点 p 到线段 ab 的近似距离(米)。经纬度按等距圆柱投影本地展开。"""
    lat0 = math.radians((a[0] + b[0]) / 2.0)
    kx = math.cos(lat0) * 111320.0
    ky = 110540.0
    px, py = p[1] * kx, p[0] * ky
    ax, ay = a[1] * kx, a[0] * ky
    bx, by = b[1] * kx, b[0] * ky
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def simplify(pts, tol_m):
    """道格拉斯-普克抽稀。pts 为 [(lat, lon, ...)]。返回保留的点。"""
    n = len(pts)
    if n <= 2 or tol_m <= 0:
        return list(pts)
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        best, idx = -1.0, -1
        for k in range(i + 1, j):
            d = seg_dist_m(pts[k], pts[i], pts[j])
            if d > best:
                best, idx = d, k
        if idx > 0 and best > tol_m:
            keep[idx] = True
            stack.append((i, idx))
            stack.append((idx, j))
    return [p for p, k in zip(pts, keep) if k]


def smooth(pts, passes=3):
    """移动平均平滑, 首尾点固定。pts 为 [(lat, lon, alt)]。"""
    if len(pts) < 3 or passes <= 0:
        return list(pts)
    cur = [list(p) for p in pts]
    n = len(cur)
    for _ in range(passes):
        nxt = [list(p) for p in cur]
        for i in range(1, n - 1):
            for d in range(3):
                nxt[i][d] = (cur[i - 1][d] + 2.0 * cur[i][d] + cur[i + 1][d]) / 4.0
        cur = nxt
    return [tuple(p) for p in cur]


def dist_m(a, b):
    kx = math.cos(math.radians((a[0] + b[0]) / 2.0)) * 111320.0
    return math.hypot((b[1] - a[1]) * kx, (b[0] - a[0]) * 110540.0)


def dedupe_stationary(series, radius_m=30.0, min_gap_s=180):
    """把原地漂移的点收拢成一个点。
    判定: 与上一个保留点距离 < radius_m 且时间间隔 >= min_gap_s。
    保留该簇的第一个点(位置更接近真实停车点), 后续漂移点丢弃。
    """
    if len(series) < 2:
        return list(series)
    out = [series[0]]
    for p in series[1:]:
        last = out[-1]
        if dist_m(last, p) < radius_m and (p[3] - last[3]) >= min_gap_s:
            out[-1] = (last[0], last[1], last[2], p[3])
        else:
            out.append(p)
    return out


def densify(series, step_m=50.0, max_gap_m=3000.0, max_points=20000):
    """把稀疏段按线性插值加密, 让 Google Earth 里的折线看起来圆滑。
    只对 <= max_gap_m 的段插值; 更大的跳跃(断网/休眠)保持原样, 避免画出假的直线。
    """
    if len(series) < 2:
        return [(p[0], p[1], p[2]) for p in series]
    if step_m <= 0:
        return [(p[0], p[1], p[2]) for p in series]
    out = []
    total = 0
    for i in range(len(series) - 1):
        a, b = series[i], series[i + 1]
        out.append((a[0], a[1], a[2]))
        d = dist_m(a, b)
        if d <= step_m or d > max_gap_m:
            continue
        n = int(d / step_m)
        if total + n > max_points:
            continue
        for k in range(1, n):
            t = k / float(n)
            out.append((a[0] + (b[0] - a[0]) * t,
                        a[1] + (b[1] - a[1]) * t,
                        a[2] + (b[2] - a[2]) * t))
        total += n
    out.append((series[-1][0], series[-1][1], series[-1][2]))
    return out


def rows_to_series(rows):
    """行结构: (id, ts, unix, lat, lon, alt, speed, sats) -> [(lat, lon, alt, unix)]."""
    out = []
    for r in rows:
        if r[3] is None or r[4] is None:
            continue
        u = int(r[2]) if r[2] is not None else 0
        out.append((
            float(r[3]),
            float(r[4]),
            float(r[5]) if r[5] is not None else 0.0,
            u,
        ))
    return out


def compute_track_stats(rows):
    """统计一组记录的基础摘要：点数、定位数、起止时间、时长、去漂移里程(米)、最高速度(节)。"""
    point_count = len(rows)
    unix_vals = [int(r[2]) for r in rows if r[2] is not None]
    start_unix = min(unix_vals) if unix_vals else None
    end_unix = max(unix_vals) if unix_vals else None
    duration_s = max(0, end_unix - start_unix) if (start_unix is not None and end_unix is not None) else 0

    speeds = [float(r[6]) for r in rows if r[6] is not None]
    max_speed_kn = max(speeds) if speeds else None

    series = rows_to_series(rows)
    fix_count = len(series)
    cleaned = dedupe_stationary(series)
    distance_m = 0.0
    for i in range(1, len(cleaned)):
        distance_m += dist_m(cleaned[i - 1], cleaned[i])

    return {
        "point_count": point_count,
        "fix_count": fix_count,
        "start_unix": start_unix,
        "end_unix": end_unix,
        "start_ts": fmt_bj(start_unix) if start_unix is not None else (rows[0][1] if rows else ""),
        "end_ts": fmt_bj(end_unix) if end_unix is not None else (rows[-1][1] if rows else ""),
        "duration_s": duration_s,
        "distance_m": round(distance_m, 1),
        "max_speed_kn": round(max_speed_kn, 2) if max_speed_kn is not None else None,
    }


def build_curve_from_rows(rows, tol=0.0, smooth_passes=4, densify_m=60.0, max_gap_m=3000.0):
    """完整处理链: 收拢漂移 -> 抽稀 -> 加密 -> 平滑。
    返回 (点列表[(lat,lon,alt)], 原始点数)
    """
    series = rows_to_series(rows)
    orig = len(series)
    series = dedupe_stationary(series)
    if tol and tol > 0:
        kept = simplify([(p[0], p[1], p[2]) for p in series], tol)
        idx = 0
        restored = []
        for p in kept:
            best, bi = 1e18, idx
            for j in range(idx, len(series)):
                dd = dist_m((p[0], p[1]), (series[j][0], series[j][1]))
                if dd < best:
                    best, bi = dd, j
                elif best < 1.0:
                    break
            restored.append(series[bi])
            idx = bi
        series = restored
    dense = densify(series, step_m=densify_m, max_gap_m=max_gap_m)
    if smooth_passes and smooth_passes > 0:
        dense = smooth(dense, smooth_passes)
    return dense, orig


def render_csv(rows):
    """生成带 UTF-8 BOM 的 CSV 文本。rows: [(id, ts, unix, lat, lon, alt, speed, sats)]."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "utc_time", "unix", "beijing_time",
                "lat", "lon", "alt_m", "speed_kn", "sats"])
    for r in rows:
        u = r[2]
        utc_s = fmt_utc(u) if u is not None else (r[1] or "")
        bj_s = fmt_bj(u) if u is not None else ""
        w.writerow([
            r[0],
            utc_s,
            "" if u is None else u,
            bj_s,
            "" if r[3] is None else r[3],
            "" if r[4] is None else r[4],
            "" if r[5] is None else r[5],
            "" if r[6] is None else r[6],
            "" if r[7] is None else r[7],
        ])
    return "\ufeff" + buf.getvalue()


def render_gpx(rows, name="GPS 轨迹", tol=0.0, smooth_passes=4, dense=60.0, want_pts=False):
    pts, orig = build_curve_from_rows(rows, tol=tol, smooth_passes=smooth_passes, densify_m=dense)
    now = fmt_utc(int(time.time()))
    safe_name = xml_escape(name or "GPS 轨迹")
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<gpx version="1.1" creator="gps-receiver"',
        '     xmlns="http://www.topografix.com/GPX/1/1">',
        '  <metadata><name>%s</name><time>%s</time>' % (safe_name, now),
        '    <desc>原始 %d 点, 曲线 %d 点 (加密 %.0fm, 平滑 %d 次)</desc>' % (
            orig, len(pts), dense, smooth_passes),
        '  </metadata>',
    ]
    if want_pts:
        for i, p in enumerate(pts):
            out.append('  <wpt lat="%.7f" lon="%.7f"><ele>%.1f</ele><name>%d</name></wpt>' % (
                p[0], p[1], p[2], i + 1))
    out.append('  <trk><name>%s</name><trkseg>' % safe_name)
    for p in pts:
        out.append('    <trkpt lat="%.7f" lon="%.7f"><ele>%.1f</ele></trkpt>' % (p[0], p[1], p[2]))
    out.append('  </trkseg></trk>')
    out.append('</gpx>')
    return "\n".join(out)


def render_kml(rows, name="GPS 轨迹", tol=0.0, smooth_passes=4, dense=60.0, gap=3000.0, want_pts=False):
    pts, orig = build_curve_from_rows(rows, tol=tol, smooth_passes=smooth_passes,
                                      densify_m=dense, max_gap_m=gap)
    safe_name = xml_escape(name or "GPS 轨迹")
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<kml xmlns="http://www.opengis.net/kml/2.2">',
        '<Document>',
        '  <name>%s</name>' % safe_name,
        '  <description>原始 %d 点, 曲线 %d 点 (加密 %.0fm, 平滑 %d 次)</description>' % (
            orig, len(pts), dense, smooth_passes),
        '  <Style id="trk">',
        '    <LineStyle><color>ffe53935</color><width>4</width></LineStyle>',
        '  </Style>',
        '  <Placemark>',
        '    <name>轨迹路线</name>',
        '    <styleUrl>#trk</styleUrl>',
        '    <LineString>',
        '      <tessellate>1</tessellate>',
        '      <altitudeMode>clampToGround</altitudeMode>',
        '      <coordinates>',
    ]
    out.append(" ".join("%.7f,%.7f,%.1f" % (p[1], p[0], p[2]) for p in pts))
    out.append('      </coordinates>')
    out.append('    </LineString>')
    out.append('  </Placemark>')
    if want_pts:
        out.append('  <Folder><name>上报点</name>')
        for i, p in enumerate(pts):
            out.append('    <Placemark><name>%d</name>'
                       '<Point><coordinates>%.7f,%.7f,%.1f</coordinates></Point></Placemark>' % (
                           i + 1, p[1], p[0], p[2]))
        out.append('  </Folder>')
    out.append('</Document>')
    out.append('</kml>')
    return "\n".join(out)
