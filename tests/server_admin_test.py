#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""服务端管理功能全面回归测试：
- Session Cookie + Basic Auth 双通道认证、CSRF 校验、访问密码修改与回退
- 修改网页密码后设备端 POST /upload 与 POST /status 零影响
- 历史心跳落库、服务重启自动恢复状态、心跳统计分析
- 轨迹归档预览、创建（保留/删主表）、独立查看、编辑、删除、CSV/GPX/KML 导出
- 数据管理（原 db.py 全部操作）预览、确认词防护、清理主表不影响已归档出行

运行：python tests/server_admin_test.py   （需要已安装 flask）
"""
import base64
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import time


def _basic(user, pw):
    return {"Authorization": "Basic " + base64.b64encode(("%s:%s" % (user, pw)).encode()).decode()}


def _load_server(module_name, root):
    path = os.path.join(root, "code", "server.py")
    spec = importlib.util.spec_from_file_location(module_name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _extract_csrf(html_text):
    m = re.search(r'<meta name="csrf-token" content="([^"]+)"', html_text)
    assert m, "未在页面中找到 csrf-token meta"
    return m.group(1)


def main():
    tmp = tempfile.mkdtemp(prefix="airgps-admin-test-")
    db_path = os.path.join(tmp, "gps.db")
    log_path = os.path.join(tmp, "gps_records.log")
    diag_path = os.path.join(tmp, "device_diag.log")

    os.environ["GPS_TOKEN"] = "dev-secret-token-xyz"
    os.environ["GPS_VIEW_USER"] = "admin"
    os.environ["GPS_VIEW_PASS"] = "init-pass-1234"
    os.environ["GPS_DB"] = db_path
    os.environ["GPS_LOG"] = log_path
    os.environ["GPS_DIAG_LOG"] = diag_path

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    srv = _load_server("gps_server_admin_1", root)
    client = srv.app.test_client()

    # 1. 未登录行为：浏览器 HTML 跳登录页，API 返回 401
    r_html = client.get("/", headers={"Accept": "text/html"})
    assert r_html.status_code == 302 and "/login" in r_html.headers["Location"], r_html.status_code
    r_api = client.get("/api/system/info")
    assert r_api.status_code == 401, r_api.status_code

    # 2. Session Cookie 登录与页面访问
    r_bad = client.post("/login", data={"username": "admin", "password": "wrong"})
    assert r_bad.status_code == 401
    r_ok = client.post("/login", data={"username": "admin", "password": "init-pass-1234", "next": "/system"})
    assert r_ok.status_code == 302 and r_ok.headers["Location"].endswith("/system"), r_ok.headers

    for pg in ("/", "/trips", "/data", "/system"):
        rp = client.get(pg, headers={"Accept": "text/html"})
        assert rp.status_code == 200, (pg, rp.status_code)

    # 实时地图页不应再堆积全量导出按钮，应包含极简状态胶囊；全量导出已统一迁移至数据管理页 /data
    idx_html = client.get("/", headers={"Accept": "text/html"}).get_data(as_text=True)
    for dl_href in ('href="/download.kml"', 'href="/download.gpx"', 'href="/download.csv"', 'href="/export"'):
        assert dl_href not in idx_html, "实时地图页不应保留全量导出按钮: %s" % dl_href
    assert 'id="stPill"' in idx_html and 'id="stPopover"' in idx_html, "实时地图页缺少状态胶囊或详情浮层"

    data_html = client.get("/data", headers={"Accept": "text/html"}).get_data(as_text=True)
    for dl_href in ('href="/download.kml"', 'href="/download.kml?pts=1"', 'href="/download.gpx"', 'href="/download.csv"', 'href="/export"'):
        assert dl_href in data_html, "数据管理页缺少全量导出入口: %s" % dl_href

    sys_html = client.get("/system", headers={"Accept": "text/html"}).get_data(as_text=True)
    csrf = _extract_csrf(sys_html)

    # CSRF 防护校验：Session 写请求缺 CSRF 必须被拒 403
    r_nocsrf = client.post("/api/system/password", json={
        "old_password": "init-pass-1234",
        "new_password": "new-pass-8888",
        "confirm_password": "new-pass-8888",
    })
    assert r_nocsrf.status_code == 403, r_nocsrf.status_code

    # 3. 修改访问密码：参数校验 + 成功变更 + 旧密/旧会话失效 + 设备上报不受影响
    r_short = client.post("/api/system/password", headers={"X-CSRF-Token": csrf}, json={
        "old_password": "init-pass-1234",
        "new_password": "123",
        "confirm_password": "123",
    })
    assert r_short.status_code == 400

    r_chg = client.post("/api/system/password", headers={"X-CSRF-Token": csrf}, json={
        "old_password": "init-pass-1234",
        "new_password": "NewStrongPass2026!",
        "confirm_password": "NewStrongPass2026!",
    })
    assert r_chg.status_code == 200, r_chg.data

    # 修改密码后当前旧会话已失效
    assert client.get("/api/system/info").status_code == 401
    # 旧 Basic Auth 立即失效
    assert client.get("/status", headers=_basic("admin", "init-pass-1234")).status_code == 401
    # 新 Basic Auth 生效
    new_auth = _basic("admin", "NewStrongPass2026!")
    info = client.get("/api/system/info", headers=new_auth).get_json()
    assert info["code"] == 0 and info["password_source"] == "custom", info
    assert "dev-secret-token-xyz" not in str(info), "不应回显明文 Token"
    assert info["token_configured"] is True

    # 设备端使用原 GPS_TOKEN 上报数据与心跳完全不受影响
    base_unix = int(time.time()) - 3600
    recs_payload = []
    for i in range(6):
        u = base_unix + i * 60
        recs_payload.append({
            "t": "2026-12-27 00:0%d:00" % i,
            "unix": u,
            "lat": 31.2300 + i * 0.0020,
            "lon": 121.4700 + i * 0.0025,
            "alt": 12.5 + i,
            "speed": 15.0 + i,
            "sats": 10,
            "rmc": "$GNRMC,000%d00.00,A,,,," % i,
            "gga": "$GNGGA,000%d00.00,,,,," % i,
        })
    r_up = client.post("/upload", json={"token": "dev-secret-token-xyz", "id": "air780", "recs": recs_payload})
    assert r_up.status_code == 200 and r_up.get_json()["n"] == 6, r_up.data

    # 4. 历史心跳落库、分析与重启恢复
    r_hb1 = client.post("/status", json={
        "token": "dev-secret-token-xyz", "id": "air780", "unix": base_unix + 100,
        "fix": 1, "gnss_on": 1, "cache": 2, "drop": 0, "bat": 3.96, "mem": 160, "free_mem": 3936,
        "ver": "1.3.0", "boots": 3, "heal": 0, "rst": "pm:0,0,5",
    })
    assert r_hb1.status_code == 200
    r_hb2 = client.post("/status", json={
        "token": "dev-secret-token-xyz", "id": "air780", "unix": base_unix + 400,
        "fix": 0, "gnss_on": 0, "cache": 0, "drop": 0, "bat": 4.02, "mem": 152, "free_mem": 3944,
        "ver": "1.3.0", "boots": 3, "heal": 0, "rst": "pm:0,0,5",
    })
    assert r_hb2.status_code == 200

    hb_res = client.get("/api/heartbeats?hours=24", headers=new_auth).get_json()
    assert hb_res["code"] == 0 and hb_res["total"] == 2, hb_res
    assert hb_res["summary"]["min_bat"] == 3.96 and hb_res["summary"]["max_bat"] == 4.02, hb_res["summary"]
    assert len(hb_res["series"]) == 2 and len(hb_res["items"]) == 2

    # 模拟服务重启：新加载 server 模块后应自动从 heartbeats 恢复最新状态
    srv2 = _load_server("gps_server_admin_2", root)
    c2 = srv2.app.test_client()
    st_after_restart = c2.get("/status", headers=new_auth).get_json()
    assert st_after_restart.get("bat") == 4.02 and st_after_restart.get("ver") == "1.3.0", st_after_restart

    # 5. 出行归档：预览 -> 创建(不删主表) -> 单独查看 -> 多格式下载 -> 编辑
    pv = c2.post("/api/trips/preview", headers=new_auth, json={"start_id": 1, "end_id": 4}).get_json()
    assert pv["code"] == 0 and pv["stats"]["point_count"] == 4 and pv["stats"]["distance_m"] > 0, pv

    tr1 = c2.post("/api/trips", headers=new_auth, json={
        "start_id": 1, "end_id": 4, "name": "测试出行A", "notes": "第一段", "delete_source": False
    }).get_json()
    assert tr1["code"] == 0 and tr1["trip"]["point_count"] == 4 and tr1["trip"]["deleted_source"] == 0, tr1
    tid1 = tr1["trip"]["id"]

    assert c2.get("/trips/%d" % tid1, headers=new_auth).status_code == 200
    td1 = c2.get("/api/trips/%d" % tid1, headers=new_auth).get_json()
    assert td1["code"] == 0 and len(td1["points"]) == 4

    # 导出验证
    csv_d = c2.get("/trips/%d/download.csv" % tid1, headers=new_auth).get_data(as_text=True)
    assert "beijing_time" in csv_d and "31.23" in csv_d
    gpx_d = c2.get("/trips/%d/download.gpx" % tid1, headers=new_auth).get_data(as_text=True)
    assert "<gpx" in gpx_d and "测试出行A" in gpx_d
    kml_d = c2.get("/trips/%d/download.kml?pts=1" % tid1, headers=new_auth).get_data(as_text=True)
    assert "<kml" in kml_d and "上报点" in kml_d

    # 编辑归档
    upd = c2.post("/api/trips/%d/update" % tid1, headers=new_auth, json={"name": "测试出行A-已改名", "notes": "新备注"}).get_json()
    assert upd["code"] == 0 and upd["trip"]["name"] == "测试出行A-已改名"

    # 创建第二个归档并同步删除主表记录 (id 5..6)
    tr2 = c2.post("/api/trips", headers=new_auth, json={
        "start_id": 5, "end_id": 6, "name": "测试出行B", "delete_source": True
    }).get_json()
    assert tr2["code"] == 0 and tr2["trip"]["deleted_source"] == 2, tr2
    tid2 = tr2["trip"]["id"]
    assert c2.get("/meta", headers=new_auth).get_json()["total"] == 4

    # 6. 数据管理清理工具：预览 + 执行（单条/范围/最近/时间之前/全清/初始化）
    p_one = c2.post("/api/data/preview", headers=new_auth, json={"action": "del", "params": {"id": 1}}).get_json()
    assert p_one["affected"] == 1
    e_one = c2.post("/api/data/execute", headers=new_auth, json={"action": "del", "params": {"id": 1}}).get_json()
    assert e_one["deleted"] == 1

    e_last = c2.post("/api/data/execute", headers=new_auth, json={"action": "del-last", "params": {"count": 1}}).get_json()
    assert e_last["deleted"] == 1

    # init 不传确认词 DELETE 必须拒绝
    bad_init = c2.post("/api/data/execute", headers=new_auth, json={"action": "init", "params": {}, "confirm_word": ""})
    assert bad_init.status_code == 400

    # 传入确认词 DELETE 执行 init：清空主表与 NMEA 日志，但已归档出行必须完整无损！
    ok_init = c2.post("/api/data/execute", headers=new_auth, json={"action": "init", "params": {}, "confirm_word": "DELETE"}).get_json()
    assert ok_init["code"] == 0 and ok_init["cleared_log"] is True and ok_init["reset_seq"] is True
    assert c2.get("/meta", headers=new_auth).get_json()["total"] == 0
    assert os.path.getsize(log_path) == 0

    # 验证主表清空后，两个出行归档的数据依然完整可查看可下载
    td1_after = c2.get("/api/trips/%d" % tid1, headers=new_auth).get_json()
    assert td1_after["code"] == 0 and len(td1_after["points"]) == 4
    td2_after = c2.get("/api/trips/%d" % tid2, headers=new_auth).get_json()
    assert td2_after["code"] == 0 and len(td2_after["points"]) == 2

    # 删除归档 2
    assert c2.post("/api/trips/%d/delete" % tid2, headers=new_auth, json={}).status_code == 200
    assert c2.get("/trips/%d" % tid2, headers=new_auth).status_code == 404

    # 7. 验证 db.py reset-pass 应急回退环境变量密码
    res_cli = subprocess.run(
        [sys.executable, os.path.join(root, "code", "db.py"), "reset-pass"],
        env=dict(os.environ, GPS_DB=db_path),
        capture_output=True,
        text=True,
        check=True,
    )
    assert "fallback to GPS_VIEW_PASS" in res_cli.stdout, res_cli.stdout
    assert c2.get("/status", headers=new_auth).status_code == 401
    assert c2.get("/status", headers=_basic("admin", "init-pass-1234")).status_code == 200

    print("SERVER_ADMIN_TEST_PASS")


if __name__ == "__main__":
    try:
        main()
    except ModuleNotFoundError as e:
        print("缺少依赖: %s（请先 pip install flask）" % e)
        sys.exit(2)
