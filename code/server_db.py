#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SQLite 持久化层：建表迁移、系统设置/密码哈希、历史心跳、出行归档、数据清理。"""
import hmac
import json
import os
import secrets
import sqlite3
import time
from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

from server_track import compute_track_stats


def _now_iso():
    return datetime.now(timezone.utc).isoformat()


def connect_db(db_path):
    conn = sqlite3.connect(db_path, timeout=15.0)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path):
    conn = connect_db(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS records(
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                device  TEXT NOT NULL,
                ts      TEXT,
                unix    INTEGER,
                lat     REAL,
                lon     REAL,
                alt     REAL,
                speed   REAL,
                sats    INTEGER,
                rmc     TEXT,
                gga     TEXT,
                recv_at TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_records_unix ON records(unix)")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS app_settings(
                key        TEXT PRIMARY KEY,
                value      TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS heartbeats(
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                device    TEXT NOT NULL,
                recv_at   TEXT NOT NULL,
                recv_unix INTEGER NOT NULL,
                dev_unix  INTEGER,
                fix       INTEGER,
                gnss_on   INTEGER,
                cache     INTEGER,
                drop_cnt  INTEGER,
                bat       REAL,
                mem       INTEGER,
                free_mem  INTEGER,
                ver       TEXT,
                boots     INTEGER,
                heal      INTEGER,
                rst       TEXT,
                has_err   INTEGER DEFAULT 0,
                raw_json  TEXT
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_heartbeats_recv_unix ON heartbeats(recv_unix)")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS trips(
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                name            TEXT NOT NULL,
                notes           TEXT DEFAULT '',
                device          TEXT,
                source_start_id INTEGER,
                source_end_id   INTEGER,
                start_unix      INTEGER,
                end_unix        INTEGER,
                start_ts        TEXT,
                end_ts          TEXT,
                point_count     INTEGER NOT NULL,
                fix_count       INTEGER NOT NULL,
                distance_m      REAL DEFAULT 0,
                duration_s      INTEGER DEFAULT 0,
                max_speed_kn    REAL,
                created_at      TEXT NOT NULL
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS trip_points(
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                trip_id        INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
                orig_record_id INTEGER,
                device         TEXT,
                ts             TEXT,
                unix           INTEGER,
                lat            REAL,
                lon            REAL,
                alt            REAL,
                speed          REAL,
                sats           INTEGER,
                rmc            TEXT,
                gga            TEXT,
                recv_at        TEXT
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_trip_points_trip_id ON trip_points(trip_id, unix, id)")
        conn.commit()
    finally:
        conn.close()


# ---- 系统设置与密码管理 ----

def get_setting(db_path, key, default=None):
    conn = connect_db(db_path)
    try:
        row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row is not None else default
    finally:
        conn.close()


def set_setting(db_path, key, value):
    conn = connect_db(db_path)
    try:
        conn.execute(
            "INSERT INTO app_settings(key, value, updated_at) VALUES(?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (key, str(value), _now_iso()),
        )
        conn.commit()
    finally:
        conn.close()


def delete_setting(db_path, key):
    conn = connect_db(db_path)
    try:
        conn.execute("DELETE FROM app_settings WHERE key = ?", (key,))
        conn.commit()
    finally:
        conn.close()


def ensure_secret_key(db_path):
    conn = connect_db(db_path)
    try:
        conn.execute(
            "INSERT OR IGNORE INTO app_settings(key, value, updated_at) VALUES(?, ?, ?)",
            ("secret_key", secrets.token_hex(32), _now_iso()),
        )
        conn.commit()
        row = conn.execute("SELECT value FROM app_settings WHERE key = 'secret_key'").fetchone()
        return row[0]
    finally:
        conn.close()


def get_session_version(db_path):
    v = get_setting(db_path, "session_version", "1")
    try:
        return int(v)
    except Exception:
        return 1


def has_custom_password(db_path):
    return get_setting(db_path, "view_pass_hash") is not None


def verify_view_password(db_path, candidate, env_pass):
    if candidate is None:
        return False
    stored_hash = get_setting(db_path, "view_pass_hash")
    if stored_hash:
        try:
            return check_password_hash(stored_hash, str(candidate))
        except Exception:
            return False
    return hmac.compare_digest(str(candidate), str(env_pass))


def update_view_password(db_path, new_password):
    pw_hash = generate_password_hash(str(new_password), method="pbkdf2:sha256")
    now = _now_iso()
    conn = connect_db(db_path)
    try:
        conn.execute(
            "INSERT INTO app_settings(key, value, updated_at) VALUES('view_pass_hash', ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (pw_hash, now),
        )
        row = conn.execute("SELECT value FROM app_settings WHERE key = 'session_version'").fetchone()
        cur_ver = int(row[0]) if row else 1
        next_ver = cur_ver + 1
        conn.execute(
            "INSERT INTO app_settings(key, value, updated_at) VALUES('session_version', ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (str(next_ver), now),
        )
        conn.commit()
        return next_ver
    finally:
        conn.close()


# ---- 历史心跳落库与查询 ----

def _safe_int(val):
    if val is None or val == "":
        return None
    try:
        return int(val)
    except Exception:
        return None


def _safe_float(val):
    if val is None or val == "":
        return None
    try:
        return float(val)
    except Exception:
        return None


def insert_heartbeat(db_path, clean_data):
    recv_unix = int(time.time())
    recv_at = clean_data.get("recv_at") or _now_iso()
    device = str(clean_data.get("id") or "unknown")
    has_err = 1 if clean_data.get("err") else 0
    raw_json = json.dumps(clean_data, ensure_ascii=False)
    conn = connect_db(db_path)
    try:
        conn.execute(
            """
            INSERT INTO heartbeats(
                device, recv_at, recv_unix, dev_unix, fix, gnss_on, cache, drop_cnt,
                bat, mem, free_mem, ver, boots, heal, rst, has_err, raw_json
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                device,
                recv_at,
                recv_unix,
                _safe_int(clean_data.get("unix")),
                _safe_int(clean_data.get("fix")),
                _safe_int(clean_data.get("gnss_on")),
                _safe_int(clean_data.get("cache")),
                _safe_int(clean_data.get("drop")),
                _safe_float(clean_data.get("bat")),
                _safe_int(clean_data.get("mem")),
                _safe_int(clean_data.get("free_mem")),
                str(clean_data.get("ver")) if clean_data.get("ver") is not None else None,
                _safe_int(clean_data.get("boots")),
                _safe_int(clean_data.get("heal")),
                str(clean_data.get("rst")) if clean_data.get("rst") is not None else None,
                has_err,
                raw_json,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def load_latest_heartbeat(db_path):
    conn = connect_db(db_path)
    try:
        row = conn.execute(
            "SELECT raw_json FROM heartbeats ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if row and row[0]:
            try:
                data = json.loads(row[0])
                if isinstance(data, dict):
                    return data
            except Exception:
                return {}
        return {}
    finally:
        conn.close()


def query_heartbeats(db_path, hours=24, page=1, size=50):
    page = max(1, int(page))
    size = max(1, min(int(size), 200))
    now_u = int(time.time())
    since_u = (now_u - int(hours * 3600)) if (hours and hours > 0) else 0

    conn = connect_db(db_path)
    try:
        total_all = conn.execute("SELECT COUNT(*) FROM heartbeats").fetchone()[0]
        if since_u > 0:
            all_rows = conn.execute(
                """
                SELECT id, device, recv_at, recv_unix, dev_unix, fix, gnss_on,
                       cache, drop_cnt, bat, mem, free_mem, ver, boots, heal, rst, has_err
                FROM heartbeats
                WHERE recv_unix >= ?
                ORDER BY recv_unix ASC, id ASC
                """,
                (since_u,),
            ).fetchall()
        else:
            all_rows = conn.execute(
                """
                SELECT id, device, recv_at, recv_unix, dev_unix, fix, gnss_on,
                       cache, drop_cnt, bat, mem, free_mem, ver, boots, heal, rst, has_err
                FROM heartbeats
                ORDER BY recv_unix ASC, id ASC
                """
            ).fetchall()
    finally:
        conn.close()

    total_window = len(all_rows)
    cols = [
        "id", "device", "recv_at", "recv_unix", "dev_unix", "fix", "gnss_on",
        "cache", "drop", "bat", "mem", "free_mem", "ver", "boots", "heal", "rst", "has_err",
    ]

    enriched = []
    gaps = []
    bats = []
    mems = []
    free_mems = []
    caches = []
    max_drop = 0
    err_cnt = 0
    gnss_on_cnt = 0

    prev_u = None
    for r in all_rows:
        d = dict(zip(cols, r))
        gap_s = None
        if prev_u is not None:
            gap_s = max(0, d["recv_unix"] - prev_u)
            gaps.append(gap_s)
        d["gap_s"] = gap_s
        prev_u = d["recv_unix"]
        enriched.append(d)

        if d["bat"] is not None:
            bats.append(d["bat"])
        if d["mem"] is not None and d["mem"] >= 0:
            mems.append(d["mem"])
        if d["free_mem"] is not None:
            free_mems.append(d["free_mem"])
        if d["cache"] is not None:
            caches.append(d["cache"])
        if d["drop"] is not None and d["drop"] > max_drop:
            max_drop = d["drop"]
        if d["has_err"]:
            err_cnt += 1
        if d["gnss_on"]:
            gnss_on_cnt += 1

    # 趋势序列抽稀（最多 600 点，保留末尾点）
    max_series = 600
    if len(enriched) > max_series:
        step = (len(enriched) + max_series - 1) // max_series
        series = [enriched[i] for i in range(0, len(enriched), step)]
        if series and series[-1] is not enriched[-1]:
            series.append(enriched[-1])
    else:
        series = enriched

    latest = enriched[-1] if enriched else None
    summary = {
        "total_all": total_all,
        "total_window": total_window,
        "avg_gap_s": round(sum(gaps) / len(gaps), 1) if gaps else None,
        "max_gap_s": max(gaps) if gaps else None,
        "min_bat": round(min(bats), 2) if bats else None,
        "max_bat": round(max(bats), 2) if bats else None,
        "last_bat": round(bats[-1], 2) if bats else None,
        "avg_mem": round(sum(mems) / len(mems), 1) if mems else None,
        "max_mem": max(mems) if mems else None,
        "min_free_mem": min(free_mems) if free_mems else None,
        "max_cache": max(caches) if caches else 0,
        "max_drop": max_drop,
        "err_count": err_cnt,
        "gnss_on_ratio": round(gnss_on_cnt * 100.0 / total_window, 1) if total_window else None,
        "latest": latest,
    }

    # 分页明细：最新在前
    desc = list(reversed(enriched))
    offset = (page - 1) * size
    page_items = desc[offset: offset + size]

    return {
        "summary": summary,
        "series": series,
        "items": page_items,
        "total": total_window,
        "page": page,
        "size": size,
    }


# ---- 出行归档 ----

def _normalize_id_range(start_id, end_id):
    s = int(start_id)
    e = int(end_id)
    if s <= 0 or e <= 0:
        raise ValueError("起止编号必须为正整数")
    if s > e:
        s, e = e, s
    return s, e


def preview_trip(db_path, start_id, end_id):
    s, e = _normalize_id_range(start_id, end_id)
    conn = connect_db(db_path)
    try:
        rows = conn.execute(
            "SELECT id, ts, unix, lat, lon, alt, speed, sats "
            "FROM records WHERE id BETWEEN ? AND ? ORDER BY unix ASC, id ASC",
            (s, e),
        ).fetchall()
    finally:
        conn.close()

    stats = compute_track_stats(rows)
    fix_rows = [r for r in rows if r[3] is not None and r[4] is not None]
    max_pts = 600
    if len(fix_rows) > max_pts:
        step = (len(fix_rows) + max_pts - 1) // max_pts
        picked = [fix_rows[i] for i in range(0, len(fix_rows), step)]
        if picked and picked[-1] is not fix_rows[-1]:
            picked.append(fix_rows[-1])
    else:
        picked = fix_rows

    return {
        "start_id": s,
        "end_id": e,
        "stats": stats,
        "points": [{"id": r[0], "unix": r[2], "lat": r[3], "lon": r[4]} for r in picked],
    }


def create_trip(db_path, start_id, end_id, name, notes="", delete_source=False):
    s, e = _normalize_id_range(start_id, end_id)
    title = (name or "").strip()
    if not title:
        raise ValueError("请填写出行名称")
    notes_clean = (notes or "").strip()

    conn = connect_db(db_path)
    try:
        full_rows = conn.execute(
            "SELECT id, device, ts, unix, lat, lon, alt, speed, sats, rmc, gga, recv_at "
            "FROM records WHERE id BETWEEN ? AND ? ORDER BY id ASC",
            (s, e),
        ).fetchall()
        if not full_rows:
            raise ValueError("编号 %d ~ %d 范围内没有可归档的记录" % (s, e))

        # 统计计算按时间正序
        stat_rows = sorted(
            [(r[0], r[2], r[3], r[4], r[5], r[6], r[7], r[8]) for r in full_rows],
            key=lambda x: (x[2] if x[2] is not None else 0, x[0]),
        )
        stats = compute_track_stats(stat_rows)
        device = full_rows[0][1]
        created_at = _now_iso()

        cur = conn.execute(
            """
            INSERT INTO trips(
                name, notes, device, source_start_id, source_end_id,
                start_unix, end_unix, start_ts, end_ts,
                point_count, fix_count, distance_m, duration_s, max_speed_kn, created_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                title,
                notes_clean,
                device,
                s,
                e,
                stats["start_unix"],
                stats["end_unix"],
                stats["start_ts"],
                stats["end_ts"],
                stats["point_count"],
                stats["fix_count"],
                stats["distance_m"],
                stats["duration_s"],
                stats["max_speed_kn"],
                created_at,
            ),
        )
        trip_id = cur.lastrowid

        conn.executemany(
            """
            INSERT INTO trip_points(
                trip_id, orig_record_id, device, ts, unix,
                lat, lon, alt, speed, sats, rmc, gga, recv_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            [
                (trip_id, r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10], r[11])
                for r in full_rows
            ],
        )

        deleted_source = 0
        if delete_source:
            del_cur = conn.execute("DELETE FROM records WHERE id BETWEEN ? AND ?", (s, e))
            deleted_source = del_cur.rowcount

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    trip = get_trip(db_path, trip_id)
    trip["deleted_source"] = deleted_source
    return trip


def _row_to_trip_dict(r):
    cols = [
        "id", "name", "notes", "device", "source_start_id", "source_end_id",
        "start_unix", "end_unix", "start_ts", "end_ts",
        "point_count", "fix_count", "distance_m", "duration_s", "max_speed_kn", "created_at",
    ]
    return dict(zip(cols, r))


def list_trips(db_path):
    conn = connect_db(db_path)
    try:
        rows = conn.execute(
            """
            SELECT id, name, notes, device, source_start_id, source_end_id,
                   start_unix, end_unix, start_ts, end_ts,
                   point_count, fix_count, distance_m, duration_s, max_speed_kn, created_at
            FROM trips ORDER BY id DESC
            """
        ).fetchall()
        return [_row_to_trip_dict(r) for r in rows]
    finally:
        conn.close()


def get_trip(db_path, trip_id):
    conn = connect_db(db_path)
    try:
        row = conn.execute(
            """
            SELECT id, name, notes, device, source_start_id, source_end_id,
                   start_unix, end_unix, start_ts, end_ts,
                   point_count, fix_count, distance_m, duration_s, max_speed_kn, created_at
            FROM trips WHERE id = ?
            """,
            (int(trip_id),),
        ).fetchone()
        return _row_to_trip_dict(row) if row else None
    finally:
        conn.close()


def fetch_trip_rows(db_path, trip_id, only_fix=False):
    """返回与主表 _fetch_all 同构的元组列表: (orig_id, ts, unix, lat, lon, alt, speed, sats)."""
    sql = (
        "SELECT COALESCE(orig_record_id, id), ts, unix, lat, lon, alt, speed, sats "
        "FROM trip_points WHERE trip_id = ?"
    )
    if only_fix:
        sql += " AND lat IS NOT NULL AND lon IS NOT NULL"
    sql += " ORDER BY unix ASC, id ASC"
    conn = connect_db(db_path)
    try:
        return conn.execute(sql, (int(trip_id),)).fetchall()
    finally:
        conn.close()


def update_trip(db_path, trip_id, name, notes=""):
    title = (name or "").strip()
    if not title:
        raise ValueError("出行名称不能为空")
    conn = connect_db(db_path)
    try:
        cur = conn.execute(
            "UPDATE trips SET name = ?, notes = ? WHERE id = ?",
            (title, (notes or "").strip(), int(trip_id)),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def delete_trip(db_path, trip_id):
    conn = connect_db(db_path)
    try:
        cur = conn.execute("DELETE FROM trips WHERE id = ?", (int(trip_id),))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


# ---- 数据清理工具（对应原 db.py 能力） ----

def _build_delete_clause(action, params):
    if action == "del":
        rid = int(params.get("id"))
        if rid <= 0:
            raise ValueError("记录编号必须为正整数")
        return "id = ?", (rid,)
    if action == "del-range":
        s, e = _normalize_id_range(params.get("start_id"), params.get("end_id"))
        return "id BETWEEN ? AND ?", (s, e)
    if action == "del-last":
        n = int(params.get("count"))
        if n <= 0:
            raise ValueError("删除条数必须大于 0")
        return "id IN (SELECT id FROM records ORDER BY id DESC LIMIT ?)", (n,)
    if action == "del-before":
        u = int(params.get("before_unix"))
        if u <= 0:
            raise ValueError("时间点无效")
        return "unix < ?", (u,)
    if action in ("del-all", "init"):
        return "1=1", ()
    raise ValueError("不支持的操作类型: %s" % action)


def preview_data_action(db_path, action, params):
    where_sql, args = _build_delete_clause(action, params or {})
    conn = connect_db(db_path)
    try:
        row = conn.execute(
            "SELECT COUNT(*), MIN(id), MAX(id), MIN(unix), MAX(unix) FROM records WHERE " + where_sql,
            args,
        ).fetchone()
    finally:
        conn.close()

    affected = row[0] or 0
    will_reset_seq = (action == "init") or (action == "del-all" and bool((params or {}).get("reset_seq", True)))
    will_clear_log = (action == "init") or (action == "del-all" and bool((params or {}).get("clear_log", False)))
    needs_confirm_word = (action in ("del-all", "init")) or (affected >= 500)

    return {
        "action": action,
        "affected": affected,
        "min_id": row[1],
        "max_id": row[2],
        "min_unix": row[3],
        "max_unix": row[4],
        "will_reset_seq": will_reset_seq,
        "will_clear_log": will_clear_log,
        "needs_confirm_word": needs_confirm_word,
    }


def execute_data_action(db_path, log_path, action, params, confirm_word=""):
    preview = preview_data_action(db_path, action, params)
    if preview["needs_confirm_word"] and str(confirm_word or "").strip().upper() != "DELETE":
        raise ValueError("该高危操作需输入确认词 DELETE")

    where_sql, args = _build_delete_clause(action, params or {})
    conn = connect_db(db_path)
    try:
        cur = conn.execute("DELETE FROM records WHERE " + where_sql, args)
        deleted = cur.rowcount
        if preview["will_reset_seq"]:
            try:
                conn.execute("DELETE FROM sqlite_sequence WHERE name='records'")
            except sqlite3.OperationalError:
                pass
        conn.commit()
    finally:
        conn.close()

    cleared_log = False
    if preview["will_clear_log"] and log_path and os.path.exists(log_path):
        with open(log_path, "w", encoding="utf-8"):
            pass
        cleared_log = True

    return {
        "action": action,
        "deleted": deleted,
        "reset_seq": preview["will_reset_seq"],
        "cleared_log": cleared_log,
    }


def get_db_counts(db_path):
    conn = connect_db(db_path)
    try:
        rec_row = conn.execute("SELECT COUNT(*), MIN(id), MAX(id) FROM records").fetchone()
        trips_cnt = conn.execute("SELECT COUNT(*) FROM trips").fetchone()[0]
        tp_cnt = conn.execute("SELECT COUNT(*) FROM trip_points").fetchone()[0]
        hb_cnt = conn.execute("SELECT COUNT(*) FROM heartbeats").fetchone()[0]
        return {
            "records_count": rec_row[0] or 0,
            "min_record_id": rec_row[1],
            "max_record_id": rec_row[2],
            "trips_count": trips_cnt or 0,
            "trip_points_count": tp_cnt or 0,
            "heartbeats_count": hb_cnt or 0,
        }
    finally:
        conn.close()
