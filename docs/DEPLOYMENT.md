# 服务端部署指南（DEPLOYMENT）

本文档说明如何在 Linux 服务器上部署 AirGPSTracer 后端接收服务（Flask + SQLite + systemd + Nginx HTTPS）。

---

## 1. 环境准备

- 操作系统：Ubuntu 20.04+ / Debian 11+（或其他支持 systemd 的 Linux 发行版）
- Python：3.9+
- 依赖包：`flask`
- 域名与证书：建议准备一个已解析到服务器公网 IP 的域名，并通过 Let's Encrypt（`certbot`）申请 SSL 证书（Air780EGG 默认走 443 HTTPS 上报）。

---

## 2. 安装与文件放置

假设部署目录为 `/opt/gps-receiver`：

```bash
sudo mkdir -p /opt/gps-receiver/static
sudo cp code/server.py code/db.py /opt/gps-receiver/
```

> **提示（静态资源）**：Web 地图页面使用本地托管的 Leaflet（`/static/leaflet.css`、`/static/leaflet.js` 及 `static/images/` 下的 marker 图标）。请下载 Leaflet 1.9.x 发行包并将 `leaflet.css`、`leaflet.js` 和 `images/` 放入 `/opt/gps-receiver/static/`。

安装 Python 依赖：

```bash
pip3 install flask
```

---

## 3. 配置环境变量

复制 `deploy/.env.example` 到 `/opt/gps-receiver/.env`，并修改为强随机凭据：

```bash
sudo cp deploy/.env.example /opt/gps-receiver/.env
sudo chmod 600 /opt/gps-receiver/.env
sudo nano /opt/gps-receiver/.env
```

关键配置项说明：
- `GPS_TOKEN`：设备上报与心跳鉴权密钥，需与设备端 `code/config.lua` 中的 `token` 完全一致。
- `GPS_VIEW_USER` / `GPS_VIEW_PASS`：Web 控制台、导出接口及 `/diag` 诊断页的 HTTP Basic Auth 账号密码。
- `GPS_HOST` / `GPS_PORT`：默认绑定 `127.0.0.1:8089`，仅对本机 Nginx 暴露。
- `GPS_DB`、`GPS_LOG`、`GPS_DIAG_LOG`：SQLite 数据库与日志文件路径。

---

## 4. 配置 systemd 常驻服务

```bash
sudo cp deploy/gps-receiver.service.example /etc/systemd/system/gps-receiver.service
sudo systemctl daemon-reload
sudo systemctl enable --now gps-receiver
sudo systemctl status gps-receiver
```

查看运行日志：

```bash
journalctl -u gps-receiver -f
```

---

## 5. 配置 Nginx 反向代理与 HTTPS

1. 复制 `deploy/nginx-gps.conf.example` 到 `/etc/nginx/sites-available/gps-receiver.conf`，将 `your-domain.example.com` 替换为你的真实域名。
2. 创建软链接并测试配置：
   ```bash
   sudo ln -s /etc/nginx/sites-available/gps-receiver.conf /etc/nginx/sites-enabled/
   sudo nginx -t
   ```
3. 使用 `certbot` 申请并配置 Let's Encrypt 证书后重载 Nginx：
   ```bash
   sudo systemctl reload nginx
   ```

---

## 6. 日常运维与升级

- **数据库备份**：定期备份 `/opt/gps-receiver/gps.db`（建议先停止服务或使用 `sqlite3 gps.db ".backup 'gps.bak.db'"` 在线热备）。
- **版本升级**：备份原 `server.py` 后覆盖新版 `code/server.py`，执行 `sudo systemctl restart gps-receiver` 即可。
- **数据清理**：如需按条件清理异常轨迹点，请使用配套脚本 `code/db.py`。
