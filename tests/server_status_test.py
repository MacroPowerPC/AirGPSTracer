#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""server.py /status 旧字段残留回归测试（不需要真实数据库或网络）。

运行：python tests/server_status_test.py   （需要已安装 flask）
"""
import base64
import importlib.util
import os
import sys
import tempfile


def main():
    tmp = tempfile.mkdtemp(prefix="airgps-server-test-")
    os.environ["GPS_TOKEN"] = "test-token"
    os.environ["GPS_VIEW_USER"] = "tester"
    os.environ["GPS_VIEW_PASS"] = "test-pass"
    os.environ["GPS_DB"] = os.path.join(tmp, "gps.db")
    os.environ["GPS_LOG"] = os.path.join(tmp, "gps_records.log")
    os.environ["GPS_DIAG_LOG"] = os.path.join(tmp, "device_diag.log")

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, "code", "server.py")
    spec = importlib.util.spec_from_file_location("gps_server_under_test", path)
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)

    client = srv.app.test_client()
    auth = {"Authorization": "Basic " + base64.b64encode(b"tester:test-pass").decode()}

    # 模拟旧心跳带 bat，后续心跳不再带 bat：旧实现 update 合并会让它永远残留。
    r = client.post("/status", json={"token": "test-token", "id": "dev", "bat": 4.1, "mem": 100, "fix": 1})
    assert r.status_code == 200, r.data
    old = client.get("/status", headers=auth).get_json()
    assert old.get("bat") == 4.1, old
    assert "token" not in old, "token 不应回显到 /status GET: %r" % (old,)

    r = client.post("/status", json={"token": "test-token", "id": "dev", "mem": 101, "fix": 0,
                                     "gnss_on": 0, "ver": "1.2.0", "boots": 5, "heal": 0,
                                     "rst": "pm:0,0,0"})
    assert r.status_code == 200, r.data
    new = client.get("/status", headers=auth).get_json()
    assert "bat" not in new, "旧 bat 字段没有被清除: %r" % (new,)
    assert new["mem"] == 101 and new["ver"] == "1.2.0", new
    assert new["recv_at"] and new["recv_at"] != old["recv_at"], new

    # 全 NUL 假异常不应触发 errdump 落盘，也不应留在 /status 中
    r = client.post("/status", json={"token": "test-token", "id": "dev", "mem": 102, "fix": 0,
                                     "gnss_on": 0, "ver": "1.2.1", "boots": 5, "heal": 0,
                                     "rst": "pm:0,0,0", "err": "\x00\x00\x00   \x00"})
    assert r.status_code == 200, r.data
    st_nul = client.get("/status", headers=auth).get_json()
    assert "err" not in st_nul, "全 NUL 的 err 未被清洗: %r" % (st_nul,)
    diag1 = client.get("/diag?format=json", headers=auth).get_json()
    assert diag1["total"] == 1 and diag1["items"][0]["kind"] == "boot", diag1

    # 模拟一次自愈重启 + 携带 errDump 异常日志（包含 HTML 字符测试转义）
    r = client.post("/status", json={"token": "test-token", "id": "dev", "mem": 150, "free_mem": 3946,
                                     "bat": 3.98, "fix": 1, "gnss_on": 1, "ver": "1.2.0",
                                     "boots": 6, "heal": 1, "rst": "heal:net_run|pm:0,0,0",
                                     "err": "[USR]\n<script>alert(1)</script> heal_reboot"})
    assert r.status_code == 200, r.data

    # /diag 鉴权校验
    unauth = client.get("/diag")
    assert unauth.status_code == 401, unauth.status_code

    diag2 = client.get("/diag?format=json", headers=auth).get_json()
    assert diag2["total"] == 2, diag2
    assert diag2["items"][0]["kind"] == "errdump", diag2["items"][0]
    assert diag2["items"][0]["rst"] == "heal:net_run|pm:0,0,0", diag2["items"][0]
    assert "token" not in diag2["items"][0], diag2["items"][0]

    # /diag HTML 渲染及 XSS 转义校验
    diag_html = client.get("/diag", headers=auth).get_data(as_text=True)
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in diag_html, "errDump 内容未做 HTML 转义"
    assert "<script>alert(1)</script>" not in diag_html, "存在未转义脚本标签"

    # 首页状态栏与表头回归校验
    idx_html = client.get("/", headers=auth).get_data(as_text=True)
    assert 'href="/diag"' in idx_html, "首页缺少诊断日志入口"
    assert "<th>记录时间</th>" in idx_html and "<th>UTC</th>" not in idx_html, "表头未更新"
    assert "function load(){" not in idx_html, "旧死代码 load() 未清理"

    # 错误 token 仍应被拒绝
    bad = client.post("/status", json={"token": "wrong", "bat": 123})
    assert bad.status_code == 401, bad.status_code
    print("SERVER_STATUS_TEST_PASS")


if __name__ == "__main__":
    try:
        main()
    except ModuleNotFoundError as e:
        print("缺少依赖: %s（请先 pip install flask）" % e)
        sys.exit(2)
