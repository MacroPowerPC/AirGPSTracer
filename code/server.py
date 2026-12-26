#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Air780EGG GPS 记录接收与管理服务 (Flask)"""
import functools
import hmac
import html
import json
import os
import secrets
import shutil
import sys
import threading
import time
from datetime import datetime, timedelta, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from flask import (
    Flask,
    Response,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)

import server_db as sdb
import server_track as strk

app = Flask(__name__, template_folder=os.path.join(BASE_DIR, "templates"))
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=14)

TOKEN = os.environ.get("GPS_TOKEN", "change-me-token")
DB_PATH = os.environ.get("GPS_DB", "gps.db")
LOG_PATH = os.environ.get("GPS_LOG", "gps_records.log")
DIAG_LOG_PATH = os.environ.get("GPS_DIAG_LOG", "device_diag.log")
MAX_BODY = 1024 * 1024
VIEW_USER = os.environ.get("GPS_VIEW_USER", "admin")
VIEW_PASS = os.environ.get("GPS_VIEW_PASS", "changeme")
STATIC_DIR = os.path.join(BASE_DIR, "static")
STARTED_AT = time.time()

LATEST_STATUS = {}
LAST_DIAG_SEEN = {"boots": None, "rst": None}
STATUS_LOCK = threading.Lock()
DIAG_LOCK = threading.Lock()

# 初始化数据库、持久 Session 密钥并尝试从历史心跳恢复最新状态
sdb.init_db(DB_PATH)
app.secret_key = sdb.ensure_secret_key(DB_PATH)
_restored = sdb.load_latest_heartbeat(DB_PATH)
if _restored:
    LATEST_STATUS.update(_restored)
    if _restored.get("boots") is not None:
        LAST_DIAG_SEEN["boots"] = _restored.get("boots")
    if _restored.get("rst") is not None:
        LAST_DIAG_SEEN["rst"] = _restored.get("rst")


def get_db():
    """向后兼容辅助函数：确保建表并返回 SQLite 连接。"""
    sdb.init_db(DB_PATH)
    return sdb.connect_db(DB_PATH)


def _safe_next_url(nxt):
    if not nxt or not isinstance(nxt, str):
        return "/"
    s = nxt.strip()
    if s.startswith("/") and not s.startswith("//") and "\\" not in s:
        return s
    return "/"


def _check_basic_auth():
    a = request.authorization
    if a is None or a.username != VIEW_USER:
        return False
    return sdb.verify_view_password(DB_PATH, a.password, VIEW_PASS)


def _check_session_auth():
    if session.get("auth_user") != VIEW_USER:
        return False
    cur_sv = sdb.get_session_version(DB_PATH)
    return session.get("sv") == cur_sv


def check_auth():
    if _check_session_auth():
        g.auth_mode = "session"
        return True
    if _check_basic_auth():
        g.auth_mode = "basic"
        return True
    g.auth_mode = None
    return False


def _is_browser_html_request():
    if request.method != "GET":
        return False
    if request.authorization is not None:
        return False
    if request.path.startswith("/api/"):
        return False
    if request.args.get("format") == "json":
        return False
    accept = request.headers.get("Accept", "")
    return "text/html" in accept


def auth_required(f):
    @functools.wraps(f)
    def wrapper(*args, **kwargs):
        if not check_auth():
            if _is_browser_html_request():
                nxt = request.full_path.rstrip("?")
                return redirect(url_for("login_page", next=nxt))
            return Response(
                "Authentication required",
                401,
                {"WWW-Authenticate": 'Basic realm="GPS Viewer"'},
            )
        return f(*args, **kwargs)
    return wrapper


def csrf_required(f):
    """Session Cookie 写操作校验 CSRF Token；Basic Auth 运维脚本放行。"""
    @functools.wraps(f)
    def wrapper(*args, **kwargs):
        if getattr(g, "auth_mode", None) == "session":
            expected = session.get("csrf_token") or ""
            provided = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token") or ""
            if not expected or not hmac.compare_digest(str(expected), str(provided)):
                return jsonify(code=403, msg="CSRF 校验失败，请刷新页面后重试"), 403
        return f(*args, **kwargs)
    return wrapper


@app.context_processor
def inject_template_globals():
    tok = session.get("csrf_token")
    if session.get("auth_user") == VIEW_USER and not tok:
        tok = secrets.token_hex(24)
        session["csrf_token"] = tok
    return {
        "csrf_token": tok or "",
        "current_user": VIEW_USER if session.get("auth_user") == VIEW_USER else (
            VIEW_USER if request.authorization else ""
        ),
        "auth_is_session": session.get("auth_user") == VIEW_USER,
    }


# ---- 登录 / 登出 ----

@app.route("/login", methods=["GET", "POST"])
def login_page():
    nxt = _safe_next_url(request.args.get("next") or request.form.get("next"))
    if request.method == "GET":
        if _check_session_auth():
            return redirect(nxt)
        return render_template("login.html", next_url=nxt, error="", default_user=VIEW_USER)

    username = (request.form.get("username") or "").strip()
    password = request.form.get("password") or ""
    if username == VIEW_USER and sdb.verify_view_password(DB_PATH, password, VIEW_PASS):
        session.clear()
        session.permanent = True
        session["auth_user"] = VIEW_USER
        session["sv"] = sdb.get_session_version(DB_PATH)
        session["csrf_token"] = secrets.token_hex(24)
        return redirect(nxt)

    return render_template(
        "login.html",
        next_url=nxt,
        error="用户名或密码错误",
        default_user=username or VIEW_USER,
    ), 401


@app.route("/logout", methods=["POST"])
@auth_required
@csrf_required
def logout_post():
    session.clear()
    if request.headers.get("X-Requested-With") == "fetch" or "application/json" in request.headers.get("Accept", ""):
        return jsonify(code=0)
    return redirect(url_for("login_page"))


# ---- 主页面路由 ----

@app.route("/", methods=["GET"])
@auth_required
def index():
    return render_template("index.html", active_nav="map")


@app.route("/trips", methods=["GET"])
@auth_required
def trips_page():
    return render_template("trips.html", active_nav="trips")


@app.route("/trips/<int:trip_id>", methods=["GET"])
@auth_required
def trip_detail_page(trip_id):
    trip = sdb.get_trip(DB_PATH, trip_id)
    if not trip:
        return Response("出行记录不存在", 404, mimetype="text/plain; charset=utf-8")
    return render_template("trip_detail.html", active_nav="trips", trip=trip)


@app.route("/data", methods=["GET"])
@auth_required
def data_page():
    return render_template("data.html", active_nav="data")


@app.route("/system", methods=["GET"])
@auth_required
def system_page():
    return render_template("system.html", active_nav="system")


# ---- 诊断日志落盘与查询 ----

def _record_diag_if_needed(data):
    """收到心跳中的异常日志(err)或新重启事件(boots/rst变化)时持久化到 DIAG_LOG_PATH。"""
    err_txt = data.get("err")
    has_err = isinstance(err_txt, str) and len(err_txt.strip()) > 0
    boots = data.get("boots")
    rst = data.get("rst")
    is_heal_rst = isinstance(rst, str) and rst.startswith("heal:")

    with DIAG_LOCK:
        kind = None
        if has_err:
            kind = "errdump"
        elif boots is not None and boots != LAST_DIAG_SEEN["boots"]:
            kind = "self_heal" if is_heal_rst else "boot"
        elif boots is None and is_heal_rst and rst != LAST_DIAG_SEEN["rst"]:
            kind = "self_heal"

        if boots is not None:
            LAST_DIAG_SEEN["boots"] = boots
        if rst is not None:
            LAST_DIAG_SEEN["rst"] = rst

        if not kind:
            return

        entry = {
            "recv_at": data.get("recv_at"),
            "kind": kind,
            "id": data.get("id"),
            "ver": data.get("ver"),
            "boots": boots,
            "heal": data.get("heal"),
            "rst": rst,
            "bat": data.get("bat"),
            "mem": data.get("mem"),
            "free_mem": data.get("free_mem"),
            "cache": data.get("cache"),
            "drop": data.get("drop"),
            "gnss_on": data.get("gnss_on"),
            "err": err_txt if has_err else None,
        }
        with open(DIAG_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            f.flush()


def _read_diag_entries(limit=50):
    if not os.path.exists(DIAG_LOG_PATH):
        return 0, []
    items = []
    with DIAG_LOCK:
        with open(DIAG_LOG_PATH, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                s = line.strip()
                if not s:
                    continue
                try:
                    items.append(json.loads(s))
                except Exception:
                    continue
    total = len(items)
    items.reverse()
    return total, items[:limit]


# ---- 设备上报入口（仅 GPS_TOKEN，独立于网页密码） ----

@app.route("/status", methods=["POST"])
def status_post():
    try:
        data = request.get_json(force=True)
    except Exception:
        return jsonify(code=400, msg="invalid json"), 400
    if not isinstance(data, dict):
        return jsonify(code=400, msg="bad payload"), 400
    tok = request.headers.get("X-Token") or data.get("token") or ""
    if TOKEN and tok != TOKEN:
        return jsonify(code=401, msg="bad token"), 401
    clean = dict(data)
    clean.pop("token", None)
    if "err" in clean:
        raw_err = clean.get("err")
        if isinstance(raw_err, str):
            cleaned_err = raw_err.replace("\x00", "").strip()
            if cleaned_err:
                clean["err"] = cleaned_err
            else:
                clean.pop("err", None)
        else:
            clean.pop("err", None)
    clean["recv_at"] = datetime.now(timezone.utc).isoformat()
    with STATUS_LOCK:
        LATEST_STATUS.clear()
        LATEST_STATUS.update(clean)
    try:
        sdb.insert_heartbeat(DB_PATH, clean)
    except Exception:
        pass
    _record_diag_if_needed(clean)
    return jsonify(code=0)


@app.route("/status", methods=["GET"])
@auth_required
def status_get():
    with STATUS_LOCK:
        return jsonify(dict(LATEST_STATUS))


@app.route("/diag", methods=["GET"])
@auth_required
def diag_get():
    """查看设备自愈重启与 errDump 异常诊断日志。默认 HTML，?format=json 返回 JSON。"""
    try:
        limit = int(request.args.get("limit", 50))
    except Exception:
        limit = 50
    limit = max(1, min(limit, 200))
    total, items = _read_diag_entries(limit)

    if request.args.get("format") == "json":
        return jsonify(code=0, total=total, items=items)

    rows_html = []
    for it in items:
        kind = str(it.get("kind") or "info")
        badge_color = "#e74c3c" if kind == "errdump" else ("#f39c12" if kind == "self_heal" else "#3498db")
        err_block = ""
        if it.get("err"):
            err_block = '<pre class="err">%s</pre>' % html.escape(str(it["err"]))
        rows_html.append(
            "<tr>"
            '<td class="num">%s</td>'
            '<td><span class="badge" style="background:%s">%s</span></td>'
            '<td class="num">%s</td>'
            '<td class="num">%s / %s</td>'
            '<td class="num">%s</td>'
            '<td class="num">%sV / %sKB</td>'
            "<td>%s</td>"
            "</tr>"
            % (
                html.escape(strk.fmt_iso_bj(it.get("recv_at"))),
                badge_color,
                html.escape(kind),
                html.escape(str(it.get("ver") or "-")),
                html.escape(str(it.get("boots") if it.get("boots") is not None else "-")),
                html.escape(str(it.get("heal") if it.get("heal") is not None else "-")),
                html.escape(str(it.get("rst") or "-")),
                html.escape(str(it.get("bat") if it.get("bat") is not None else "-")),
                html.escape(str(it.get("mem") if it.get("mem") is not None else "-")),
                err_block or "-",
            )
        )

    body = (
        '<!DOCTYPE html><html><head><meta charset="utf-8"><title>设备诊断与自愈日志</title>'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<style>"
        "body{font-family:-apple-system,sans-serif;margin:0;background:#f7f9fa}"
        ".bar{background:#2c3e50;color:#fff;padding:10px 14px;font-size:15px}"
        ".bar a{margin-left:10px;padding:4px 10px;background:#fff;color:#2c3e50;border-radius:3px;text-decoration:none;font-size:13px}"
        "#wrap{padding:12px}table{border-collapse:collapse;width:100%%;background:#fff;font-size:13px}"
        "th,td{border:1px solid #ddd;padding:6px 8px;vertical-align:top}th{background:#eef2f5;text-align:left}"
        ".num{font-family:monospace;white-space:nowrap}"
        ".badge{color:#fff;padding:2px 6px;border-radius:3px;font-size:12px;font-family:monospace}"
        "pre.err{margin:0;white-space:pre-wrap;word-break:break-all;background:#fdf2f2;padding:6px;border:1px solid #f5c6cb;border-radius:3px;max-height:220px;overflow:auto}"
        "</style></head><body>"
        '<div class="bar">设备诊断与自愈日志（共 %d 条，显示最新 %d 条）'
        '<a href="/">返回地图</a><a href="/system#diag">系统管理页</a><a href="/diag">刷新</a><a href="/diag?format=json">JSON</a></div>'
        '<div id="wrap"><table><thead><tr>'
        "<th>北京时间</th><th>类型</th><th>版本</th><th>启动/自愈</th><th>重启原因</th><th>电压/内存</th><th>异常日志 (errDump)</th>"
        "</tr></thead><tbody>%s</tbody></table></div></body></html>"
        % (total, len(items), "".join(rows_html) or '<tr><td colspan="7">暂无诊断记录</td></tr>')
    )
    return Response(body, mimetype="text/html; charset=utf-8")


@app.route("/static/<path:filename>")
def static_files(filename):
    return send_from_directory(STATIC_DIR, filename)


@app.route("/upload", methods=["POST"])
def upload():
    if request.content_length and request.content_length > MAX_BODY:
        return jsonify(code=413, msg="too large"), 413
    try:
        data = request.get_json(force=True)
    except Exception:
        return jsonify(code=400, msg="invalid json"), 400
    if not isinstance(data, dict):
        return jsonify(code=400, msg="bad payload"), 400

    tok = request.headers.get("X-Token") or data.get("token") or ""
    if TOKEN and tok != TOKEN:
        return jsonify(code=401, msg="bad token"), 401

    device = str(data.get("id", "unknown"))
    recs = data.get("recs")
    if not isinstance(recs, list):
        return jsonify(code=400, msg="recs must be list"), 400

    recv_at = datetime.now(timezone.utc).isoformat()

    def to_local_ts(v):
        if not v:
            return v
        t = str(v).strip()
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
            try:
                dt = datetime.strptime(t[:19], fmt).replace(tzinfo=timezone.utc)
                return dt.astimezone().strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                continue
        return v

    conn = get_db()
    n = 0
    log_lines = []
    try:
        for r in recs:
            if not isinstance(r, dict):
                continue
            conn.execute(
                "INSERT INTO records(device, ts, unix, lat, lon, alt, speed, sats, rmc, gga, recv_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (device, to_local_ts(r.get("t")), r.get("unix"), r.get("lat"), r.get("lon"),
                 r.get("alt"), r.get("speed"), r.get("sats"), r.get("rmc"), r.get("gga"),
                 recv_at),
            )
            n += 1
            if r.get("rmc"):
                log_lines.append(str(r["rmc"]))
            if r.get("gga"):
                log_lines.append(str(r["gga"]))
            log_lines.append("")
        conn.commit()
    finally:
        conn.close()

    if log_lines:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write("\n".join(log_lines) + "\n")
            f.flush()

    return jsonify(code=0, n=n)


# ---- 主表轨迹与分页查询 ----

@app.route("/records", methods=["GET"])
@auth_required
def records():
    """分页返回记录, 最新在前。支持可选 id_from / id_to 范围过滤。"""
    if request.args.get("n") is not None:
        try:
            size = int(request.args.get("n", 20))
        except Exception:
            size = 20
        page = 1
    else:
        try:
            page = int(request.args.get("page", 1))
        except Exception:
            page = 1
        try:
            size = int(request.args.get("size", 20))
        except Exception:
            size = 20
    page = max(1, page)
    size = max(1, min(size, 1000))
    offset = (page - 1) * size

    where_parts = []
    where_args = []
    if request.args.get("id_from"):
        try:
            where_parts.append("id >= ?")
            where_args.append(int(request.args.get("id_from")))
        except Exception:
            pass
    if request.args.get("id_to"):
        try:
            where_parts.append("id <= ?")
            where_args.append(int(request.args.get("id_to")))
        except Exception:
            pass
    where_sql = (" WHERE " + " AND ".join(where_parts)) if where_parts else ""

    conn = get_db()
    try:
        total = conn.execute("SELECT COUNT(*) FROM records" + where_sql, where_args).fetchone()[0]
        rng = conn.execute(
            "SELECT MIN(unix), MAX(unix) FROM records WHERE unix IS NOT NULL"
        ).fetchone()
        rows = conn.execute(
            "SELECT id, device, ts, unix, lat, lon, alt, speed, sats "
            "FROM records" + where_sql + " ORDER BY id DESC LIMIT ? OFFSET ?",
            tuple(where_args) + (size, offset),
        ).fetchall()
    finally:
        conn.close()
    cols = ["id", "device", "ts", "unix", "lat", "lon", "alt", "speed", "sats"]
    return jsonify(
        records=[dict(zip(cols, r)) for r in rows],
        total=total,
        page=page,
        size=size,
        min_unix=rng[0],
        max_unix=rng[1],
    )


@app.route("/meta", methods=["GET"])
@auth_required
def meta():
    conn = get_db()
    try:
        total = conn.execute("SELECT COUNT(*) FROM records").fetchone()[0]
        rng = conn.execute(
            "SELECT MIN(unix), MAX(unix) FROM records WHERE unix IS NOT NULL"
        ).fetchone()
        npts = conn.execute(
            "SELECT COUNT(*) FROM records WHERE lat IS NOT NULL AND lon IS NOT NULL"
        ).fetchone()[0]
        prng = conn.execute(
            "SELECT MIN(unix), MAX(unix) FROM records "
            "WHERE lat IS NOT NULL AND lon IS NOT NULL AND unix IS NOT NULL"
        ).fetchone()
    finally:
        conn.close()
    return jsonify(
        code=0,
        total=total,
        min_unix=rng[0],
        max_unix=rng[1],
        npts=npts,
        pmin_unix=prng[0],
        pmax_unix=prng[1],
    )


@app.route("/track", methods=["GET"])
@auth_required
def track():
    def _int(name, dflt=0):
        try:
            return int(request.args.get(name, dflt))
        except Exception:
            return dflt

    conn = get_db()
    try:
        if request.args.get("i0") is not None or request.args.get("i1") is not None:
            ttl = conn.execute(
                "SELECT COUNT(*) FROM records WHERE lat IS NOT NULL AND lon IS NOT NULL"
            ).fetchone()[0]
            i0 = max(0, _int("i0", 0))
            i1 = _int("i1", ttl - 1)
            if i1 < 0 or i1 > ttl - 1:
                i1 = ttl - 1
            if i0 > i1:
                i0, i1 = i1, i0
            n = i1 - i0 + 1
            rows = []
            if n > 0:
                rows = conn.execute(
                    "SELECT id, unix, lat, lon, speed "
                    "FROM records "
                    "WHERE lat IS NOT NULL AND lon IS NOT NULL "
                    "ORDER BY unix ASC, id ASC "
                    "LIMIT ? OFFSET ?",
                    (n, i0),
                ).fetchall()
        else:
            t_from = _int("from")
            t_to = _int("to")
            if t_to <= 0:
                t_to = 2 ** 31
            if t_from > t_to:
                t_from, t_to = t_to, t_from
            rows = conn.execute(
                "SELECT id, unix, lat, lon, speed "
                "FROM records "
                "WHERE unix BETWEEN ? AND ? AND lat IS NOT NULL AND lon IS NOT NULL "
                "ORDER BY unix ASC",
                (t_from, t_to),
            ).fetchall()
    finally:
        conn.close()

    MAXPTS = 5000
    step = 1
    if len(rows) > MAXPTS:
        step = int((len(rows) + MAXPTS - 1) / MAXPTS)
        picked = [rows[i] for i in range(0, len(rows), step)]
        if picked and picked[-1] is not rows[-1]:
            picked.append(rows[-1])
    else:
        picked = rows

    cols = ["id", "unix", "lat", "lon", "speed"]
    return jsonify(
        code=0,
        n=len(picked),
        raw=len(rows),
        step=step,
        points=[dict(zip(cols, r)) for r in picked],
    )


@app.route("/axmap", methods=["GET"])
@auth_required
def axmap():
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT unix FROM records "
            "WHERE lat IS NOT NULL AND lon IS NOT NULL "
            "ORDER BY unix ASC, id ASC"
        ).fetchall()
    finally:
        conn.close()
    return jsonify(code=0, n=len(rows), times=[r[0] for r in rows])


@app.route("/export", methods=["GET"])
@auth_required
def export():
    if not os.path.exists(LOG_PATH):
        return Response("", mimetype="text/plain")
    with open(LOG_PATH, "rb") as f:
        return Response(f.read(), mimetype="text/plain")


# ---- 全量导出（复用 server_track） ----

def _fetch_all(only_fix=False):
    sql = "SELECT id, ts, unix, lat, lon, alt, speed, sats FROM records"
    if only_fix:
        sql += " WHERE lat IS NOT NULL AND lon IS NOT NULL"
    sql += " ORDER BY unix ASC, id ASC"
    conn = get_db()
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def _parse_curve_params():
    tol = float(request.args.get("tol", 0))
    sm = int(request.args.get("smooth", 4))
    dense = float(request.args.get("dense", 60))
    gap = float(request.args.get("gap", 3000))
    want_pts = request.args.get("pts", "0") in ("1", "true", "yes")
    return tol, sm, dense, gap, want_pts


@app.route("/download.csv", methods=["GET"])
@auth_required
def download_csv():
    data = strk.render_csv(_fetch_all())
    name = "gps_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".csv"
    return Response(
        data,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="%s"' % name},
    )


@app.route("/download.gpx", methods=["GET"])
@auth_required
def download_gpx():
    tol, sm, dense, _, want_pts = _parse_curve_params()
    data = strk.render_gpx(
        _fetch_all(only_fix=True),
        name="GPS 轨迹",
        tol=tol,
        smooth_passes=sm,
        dense=dense,
        want_pts=want_pts,
    )
    name = "gps_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".gpx"
    return Response(
        data,
        mimetype="application/gpx+xml; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="%s"' % name},
    )


@app.route("/download.kml", methods=["GET"])
@auth_required
def download_kml():
    tol, sm, dense, gap, want_pts = _parse_curve_params()
    data = strk.render_kml(
        _fetch_all(only_fix=True),
        name="GPS 轨迹",
        tol=tol,
        smooth_passes=sm,
        dense=dense,
        gap=gap,
        want_pts=want_pts,
    )
    name = "gps_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".kml"
    return Response(
        data,
        mimetype="application/vnd.google-earth.kml+xml; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="%s"' % name},
    )


# ---- 出行归档 API 与独立下载 ----

@app.route("/api/trips", methods=["GET"])
@auth_required
def api_trips_list():
    return jsonify(code=0, trips=sdb.list_trips(DB_PATH))


@app.route("/api/trips/preview", methods=["POST"])
@auth_required
@csrf_required
def api_trips_preview():
    data = request.get_json(silent=True) or {}
    try:
        res = sdb.preview_trip(DB_PATH, data.get("start_id"), data.get("end_id"))
        return jsonify(code=0, **res)
    except Exception as e:
        return jsonify(code=400, msg=str(e)), 400


@app.route("/api/trips", methods=["POST"])
@auth_required
@csrf_required
def api_trips_create():
    data = request.get_json(silent=True) or {}
    try:
        trip = sdb.create_trip(
            DB_PATH,
            data.get("start_id"),
            data.get("end_id"),
            data.get("name"),
            notes=data.get("notes", ""),
            delete_source=bool(data.get("delete_source", False)),
        )
        return jsonify(code=0, trip=trip)
    except Exception as e:
        return jsonify(code=400, msg=str(e)), 400


@app.route("/api/trips/<int:trip_id>", methods=["GET"])
@auth_required
def api_trip_detail(trip_id):
    trip = sdb.get_trip(DB_PATH, trip_id)
    if not trip:
        return jsonify(code=404, msg="出行记录不存在"), 404
    rows = sdb.fetch_trip_rows(DB_PATH, trip_id, only_fix=False)
    cols = ["id", "ts", "unix", "lat", "lon", "alt", "speed", "sats"]
    points = [dict(zip(cols, r)) for r in rows]
    return jsonify(code=0, trip=trip, points=points)


@app.route("/api/trips/<int:trip_id>/update", methods=["POST"])
@auth_required
@csrf_required
def api_trip_update(trip_id):
    data = request.get_json(silent=True) or {}
    try:
        ok = sdb.update_trip(DB_PATH, trip_id, data.get("name"), data.get("notes", ""))
        if not ok:
            return jsonify(code=404, msg="出行记录不存在"), 404
        return jsonify(code=0, trip=sdb.get_trip(DB_PATH, trip_id))
    except Exception as e:
        return jsonify(code=400, msg=str(e)), 400


@app.route("/api/trips/<int:trip_id>/delete", methods=["POST"])
@auth_required
@csrf_required
def api_trip_delete(trip_id):
    ok = sdb.delete_trip(DB_PATH, trip_id)
    if not ok:
        return jsonify(code=404, msg="出行记录不存在"), 404
    return jsonify(code=0)


@app.route("/trips/<int:trip_id>/download.csv", methods=["GET"])
@auth_required
def trip_download_csv(trip_id):
    trip = sdb.get_trip(DB_PATH, trip_id)
    if not trip:
        return Response("出行记录不存在", 404, mimetype="text/plain; charset=utf-8")
    rows = sdb.fetch_trip_rows(DB_PATH, trip_id, only_fix=False)
    data = strk.render_csv(rows)
    name = "trip_%d_%s.csv" % (trip_id, datetime.now().strftime("%Y%m%d_%H%M%S"))
    return Response(
        data,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="%s"' % name},
    )


@app.route("/trips/<int:trip_id>/download.gpx", methods=["GET"])
@auth_required
def trip_download_gpx(trip_id):
    trip = sdb.get_trip(DB_PATH, trip_id)
    if not trip:
        return Response("出行记录不存在", 404, mimetype="text/plain; charset=utf-8")
    tol, sm, dense, _, want_pts = _parse_curve_params()
    rows = sdb.fetch_trip_rows(DB_PATH, trip_id, only_fix=True)
    data = strk.render_gpx(
        rows,
        name=trip["name"],
        tol=tol,
        smooth_passes=sm,
        dense=dense,
        want_pts=want_pts,
    )
    name = "trip_%d_%s.gpx" % (trip_id, datetime.now().strftime("%Y%m%d_%H%M%S"))
    return Response(
        data,
        mimetype="application/gpx+xml; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="%s"' % name},
    )


@app.route("/trips/<int:trip_id>/download.kml", methods=["GET"])
@auth_required
def trip_download_kml(trip_id):
    trip = sdb.get_trip(DB_PATH, trip_id)
    if not trip:
        return Response("出行记录不存在", 404, mimetype="text/plain; charset=utf-8")
    tol, sm, dense, gap, want_pts = _parse_curve_params()
    rows = sdb.fetch_trip_rows(DB_PATH, trip_id, only_fix=True)
    data = strk.render_kml(
        rows,
        name=trip["name"],
        tol=tol,
        smooth_passes=sm,
        dense=dense,
        gap=gap,
        want_pts=want_pts,
    )
    name = "trip_%d_%s.kml" % (trip_id, datetime.now().strftime("%Y%m%d_%H%M%S"))
    return Response(
        data,
        mimetype="application/vnd.google-earth.kml+xml; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="%s"' % name},
    )


# ---- 数据清理工具 API ----

@app.route("/api/data/preview", methods=["POST"])
@auth_required
@csrf_required
def api_data_preview():
    data = request.get_json(silent=True) or {}
    action = data.get("action")
    params = data.get("params") or {}
    try:
        res = sdb.preview_data_action(DB_PATH, action, params)
        return jsonify(code=0, **res)
    except Exception as e:
        return jsonify(code=400, msg=str(e)), 400


@app.route("/api/data/execute", methods=["POST"])
@auth_required
@csrf_required
def api_data_execute():
    data = request.get_json(silent=True) or {}
    action = data.get("action")
    params = data.get("params") or {}
    confirm_word = data.get("confirm_word", "")
    try:
        res = sdb.execute_data_action(DB_PATH, LOG_PATH, action, params, confirm_word=confirm_word)
        return jsonify(code=0, **res)
    except Exception as e:
        return jsonify(code=400, msg=str(e)), 400


# ---- 系统管理与心跳分析 API ----

@app.route("/api/heartbeats", methods=["GET"])
@auth_required
def api_heartbeats():
    try:
        hours = float(request.args.get("hours", 24))
    except Exception:
        hours = 24
    try:
        page = int(request.args.get("page", 1))
    except Exception:
        page = 1
    try:
        size = int(request.args.get("size", 50))
    except Exception:
        size = 50
    res = sdb.query_heartbeats(DB_PATH, hours=hours, page=page, size=size)
    return jsonify(code=0, **res)


@app.route("/api/system/info", methods=["GET"])
@auth_required
def api_system_info():
    counts = sdb.get_db_counts(DB_PATH)

    def _fsize(p):
        try:
            return os.path.getsize(p) if (p and os.path.exists(p)) else 0
        except Exception:
            return 0

    disk_free = None
    disk_total = None
    try:
        target_dir = os.path.dirname(os.path.abspath(DB_PATH)) or "."
        du = shutil.disk_usage(target_dir)
        disk_free = du.free
        disk_total = du.total
    except Exception:
        pass

    with STATUS_LOCK:
        latest_st = dict(LATEST_STATUS)

    return jsonify(
        code=0,
        user=VIEW_USER,
        password_source="custom" if sdb.has_custom_password(DB_PATH) else "env",
        token_configured=bool(TOKEN and TOKEN != "change-me-token"),
        uptime_s=int(max(0, time.time() - STARTED_AT)),
        started_at=datetime.fromtimestamp(STARTED_AT, strk.BJ_TZ).strftime("%Y-%m-%d %H:%M:%S"),
        db_size_bytes=_fsize(DB_PATH),
        log_size_bytes=_fsize(LOG_PATH),
        diag_log_size_bytes=_fsize(DIAG_LOG_PATH),
        disk_free_bytes=disk_free,
        disk_total_bytes=disk_total,
        counts=counts,
        latest_status=latest_st,
    )


@app.route("/api/system/password", methods=["POST"])
@auth_required
@csrf_required
def api_system_password():
    data = request.get_json(silent=True) or {}
    old_pass = str(data.get("old_password") or "")
    new_pass = str(data.get("new_password") or "")
    confirm_pass = str(data.get("confirm_password") or "")

    if not sdb.verify_view_password(DB_PATH, old_pass, VIEW_PASS):
        return jsonify(code=400, msg="当前密码不正确"), 400
    if len(new_pass) < 8:
        return jsonify(code=400, msg="新密码长度至少为 8 位"), 400
    if len(new_pass) > 128:
        return jsonify(code=400, msg="新密码长度不能超过 128 位"), 400
    if new_pass != confirm_pass:
        return jsonify(code=400, msg="两次输入的新密码不一致"), 400
    if old_pass == new_pass:
        return jsonify(code=400, msg="新密码不能与当前密码相同"), 400

    new_sv = sdb.update_view_password(DB_PATH, new_pass)
    # 清除当前会话，提示用户用新密码重新登录（所有旧 Session 因 sv 变更立即作废）
    if getattr(g, "auth_mode", None) == "session":
        session.clear()
    return jsonify(code=0, msg="访问密码已更新，请使用新密码重新登录（设备上传 Token 未受影响）", session_version=new_sv)


if __name__ == "__main__":
    host = os.environ.get("GPS_HOST", "127.0.0.1")
    port = int(os.environ.get("GPS_PORT", "8089"))
    app.run(host=host, port=port, threaded=True)
