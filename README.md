# AirGPSTracer

基于 **合宙 Air780EGG（EC718HM + UC6228 GNSS + G-Sensor）** 的低功耗 4G GPS 轨迹记录器与自建后端系统。支持断网环形缓存、智能停车休眠（关 GNSS + 飞行模式断 4G）、7 层分级自愈、本地异常诊断回传，以及带时间轴回放和轨迹导出的轻量级 Web 控制台。

## 核心特性

- **低功耗与智能停车省电**
  - 位移过滤 + 锚点距离判定（`park_dist = 100m`，`park_confirm = 2`），避免静止时 GNSS 速度毛刺误触发。
  - 连续静止超时（默认 15 分钟）或长期无定位信号（默认 60 分钟）自动关闭 GNSS，并结合板载 G-Sensor（DA221）实现震动唤醒。
  - 停车后进入 4G 飞行模式（`mobile.flymode`）深度省电，仅按周期（默认每 4 小时）临时联网上报心跳与缓存轨迹。
- **高可靠数据缓存与自愈**
  - 2000 条环形内存队列缓存，断网/进隧道/进地库不丢轨迹。
  - 硬件看门狗喂狗、行驶期 4G 软复位与缓存感知长延后硬重启、停车期防地库耗电风暴退避、内存水位 GC/重启保护。
  - 内置 `errDump` 异常捕获与 `fskv` 重启计数/原因持久化，联网恢复后自动随心跳回传自建服务端 `/diag`。
- **轻量自建后端与 Web 控制台**
  - Python Flask + SQLite 单文件服务（`code/server.py`），支持 Bearer/JSON Token 校验与 Basic Auth 网页鉴权。
  - 内置地图轨迹回放、双滑块时间范围筛选、分页列表、实时设备状态栏（电压 `bat`、内存 `mem/free_mem`、版本 `ver`、自愈/重启原因 `rst/heal`）与诊断日志页 `/diag`。
  - 支持导出 **CSV**、**GPX 1.1**、**KML**（支持漂移收拢、稀疏段加密与移动平均平滑）。
- **配套硬件设计**
  - `hardware/BOX-MyAir780/`：Air780EGG 双天线 3D 打印外壳 V3（CadQuery 建模源码、STEP/STL、BOM 与装配图纸）。
  - `hardware/power-supply/`：Air780EGG 电源管理板原理图/PCB 与 BOM。
  - `hardware/pt7-float-charger/`：12V 浮充电源管理硬件资料。

## 系统架构

```text
+-----------------------------------+          HTTPS POST (/upload, /status)          +-----------------------------------+
|      Air780EGG 设备端 (LuatOS)     | -----------------------------------------------> |       Nginx (443 TLS 反向代理)     |
|  - code/main.lua (v1.3.0)         |                                                  +-----------------------------------+
|  - code/config.lua (本地私有配置)  |                                                                    |
|  - code/exvib.lua (G-Sensor 驱动) |                                                                    v
|  - UC6228 GNSS + 4G Cat.1         |                                                  +-----------------------------------+
+-----------------------------------+                                                  |     Flask Server (127.0.0.1:8089) |
                                                                                       |  - code/server.py                 |
                                                                                       |  - SQLite (gps.db)                |
                                                                                       |  - 诊断日志 (device_diag.log)     |
                                                                                       +-----------------------------------+
```

## 目录结构

```text
AirGPSTracer/
├─ code/
│  ├─ main.lua               # 设备端主程序（LuatOS）
│  ├─ config.example.lua     # 设备端敏感配置模板（需复制为 config.lua）
│  ├─ exvib.lua              # DA221 G-Sensor 驱动
│  ├─ uc6228.lua             # UC6228 GNSS 驱动（备用）
│  ├─ server.py              # 服务端主程序（Flask + SQLite）
│  ├─ db.py                  # 数据库运维工具脚本
│  ├─ 续航与断网评估.md       # 功耗与续航测算说明
│  └─ 离线12小时评估.md       # 离线缓存容量评估
├─ deploy/
│  ├─ .env.example           # 服务端环境变量模板
│  ├─ gps-receiver.service.example  # systemd 服务配置模板
│  └─ nginx-gps.conf.example # Nginx HTTPS 反向代理模板
├─ docs/
│  ├─ DESIGN.md              # 系统设计、状态机与协议说明
│  ├─ DEPLOYMENT.md          # 服务端部署与 HTTPS 配置指南
│  └─ USAGE.md               # 设备烧录、Web 端操作与排查指南
├─ hardware/
│  ├─ BOX-MyAir780/          # Air780EGG 双天线 3D 打印外壳 V3（STEP/STL、脚本、BOM、图纸）
│  ├─ power-supply/          # 电源管理板原理图/PCB 与 BOM
│  └─ pt7-float-charger/     # 12V 浮充电源管理硬件资料
├─ tests/                    # 设备端（Lua）与服务端（Python）回归测试
├─ tools/                    # LuaTools 烧录辅助脚本
├─ CHANGELOG.md              # 版本变更记录
└─ LICENSE                   # MIT 开源协议
```

## 快速开始

### 1. 服务端部署
1. 准备 Python 3.9+ 环境并安装依赖：`pip install flask`。
2. 复制 `deploy/.env.example` 为 `.env` 并填入强随机 `GPS_TOKEN` 与网页访问口令 `GPS_VIEW_USER` / `GPS_VIEW_PASS`。
3. 运行 `python code/server.py`（生产环境建议使用 `systemd` + `Nginx` HTTPS 反代，详见 [部署文档](docs/DEPLOYMENT.md)）。

### 2. 设备端配置与烧录
1. 复制 `code/config.example.lua` 为 `code/config.lua`，填入你的服务器 `upload_url`、`status_url` 及与服务端一致的 `token`。
2. 使用合宙 **LuaTools** 将 `code/main.lua`、`code/config.lua`、`code/exvib.lua` 一并下载至 Air780EGG 开发板。
3. 详细步骤与指示灯状态说明请查看 [使用指南](docs/USAGE.md)。

### 3. 运行回归测试
```bash
# 服务端状态与诊断接口测试
python tests/server_status_test.py

# 设备端停车逻辑与自愈逻辑测试（需 Lua 5.4+ 或 LuatOS-PC）
lua tests/parking_logic_test.lua
lua tests/self_heal_test.lua
```

## 文档导航

- [系统设计文档 (DESIGN.md)](docs/DESIGN.md)
- [部署指南 (DEPLOYMENT.md)](docs/DEPLOYMENT.md)
- [操作与使用指南 (USAGE.md)](docs/USAGE.md)
- [版本变更记录 (CHANGELOG.md)](CHANGELOG.md)

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。
