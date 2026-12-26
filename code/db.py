#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GPS 记录管理工具

用法:
  python3 db.py init              # 初始化：清空记录 + 重置 id 从 1 起 + 清空 NMEA 日志
  python3 db.py del-all           # 清空全部记录 + 重置 id
  python3 db.py del-last 150      # 批量删最近的 150 条（删测试数据常用）
  python3 db.py del-range 1 30    # 删 id 范围
  python3 db.py del-before <unix> # 删 unix 时间戳之前的所有记录
  python3 db.py del <id>          # 删单条
  python3 db.py list 20           # 查看（默认 20 条，最新在上）
  python3 db.py reset-pass        # 清除网页自定义密码，回退到 .env 中的 GPS_VIEW_PASS
"""
import os
import sqlite3
import sys

DB = os.environ.get("GPS_DB", "/opt/gps-receiver/gps.db")
LOG = os.environ.get("GPS_LOG", "/opt/gps-receiver/gps_records.log")


def reset_seq(conn):
    try:
        conn.execute("DELETE FROM sqlite_sequence WHERE name='records'")
    except sqlite3.OperationalError:
        pass


def main():
    argv = sys.argv
    if len(argv) < 2 or argv[1] in ("-h", "--help", "help"):
        print(__doc__)
        return
    cmd = argv[1]
    conn = sqlite3.connect(DB)
    if cmd == "list":
        n = int(argv[2]) if len(argv) > 2 else 20
        rows = conn.execute(
            "SELECT id, ts, lat, lon, alt FROM records ORDER BY id DESC LIMIT ?", (n,)).fetchall()
        for r in rows:
            print("id=%d  %s  lat=%.6f lon=%.6f alt=%.1f" % (r[0], r[1], r[2] or 0, r[3] or 0, r[4] or 0))
    elif cmd == "del":
        conn.execute("DELETE FROM records WHERE id = ?", (int(argv[2]),))
        conn.commit()
        print("deleted id=%s" % argv[2])
    elif cmd == "del-range":
        conn.execute("DELETE FROM records WHERE id BETWEEN ? AND ?", (int(argv[2]), int(argv[3])))
        conn.commit()
        print("deleted id %s..%s" % (argv[2], argv[3]))
    elif cmd == "del-last":
        n = int(argv[2])
        conn.execute("DELETE FROM records WHERE id IN (SELECT id FROM records ORDER BY id DESC LIMIT ?)", (n,))
        conn.commit()
        print("deleted last %d records" % n)
    elif cmd == "del-before":
        conn.execute("DELETE FROM records WHERE unix < ?", (int(argv[2]),))
        conn.commit()
        print("deleted before unix=%s" % argv[2])
    elif cmd == "del-all":
        conn.execute("DELETE FROM records")
        reset_seq(conn)
        conn.commit()
        print("all records deleted, id reset to 1")
    elif cmd == "init":
        conn.execute("DELETE FROM records")
        reset_seq(conn)
        conn.commit()
        if os.path.exists(LOG):
            open(LOG, "w").close()
        print("database initialized: records cleared, id reset, nmea log cleared")
    elif cmd == "reset-pass":
        try:
            conn.execute("DELETE FROM app_settings WHERE key='view_pass_hash'")
            conn.execute(
                "INSERT INTO app_settings(key, value, updated_at) VALUES('session_version', '9999', datetime('now')) "
                "ON CONFLICT(key) DO UPDATE SET value = CAST(CAST(value AS INTEGER) + 1 AS TEXT), updated_at = datetime('now')"
            )
            conn.commit()
            print("custom web password cleared; fallback to GPS_VIEW_PASS env")
        except sqlite3.OperationalError:
            print("app_settings table not found; already using GPS_VIEW_PASS env")
    else:
        print(__doc__)
    conn.close()


if __name__ == "__main__":
    main()
