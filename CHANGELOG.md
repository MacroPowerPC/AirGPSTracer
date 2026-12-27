# 版本记录（Air780EGG GPS 记录器）

设备端版本号保存在 `code/main.lua` 最顶部的 `VERSION` 字段（LuaTools 会读取该字段）。

## 版本号规则（2026-12-22 起生效）

1. **每次下载到 Air780 之前**必须更新 `VERSION`，并在本文件新增一条记录；禁止用旧版本号重复烧录。
2. 修复 bug：递增第三位（补丁号），例如 `1.0.0 → 1.0.1`。
3. 小功能增强：递增第二位（次版本号），第三位归零，例如 `1.0.1 → 1.1.0`。
4. 重大功能提升：递增第一位（主版本号），后两位归零，例如 `1.1.0 → 2.0.0`。
5. `code/main.lua` 是唯一开发源码；`C:\Tools\LuaTools\project\air780egg-gps-logger\main.lua` 只是 LuaTools 的工作副本。
   烧录前把已定版的 `code/main.lua` 复制到该工作副本，烧录后再把结果记录到本文件。
6. 已发布版本的归档放在 `releases/vX.Y.Z/`，归档文件不再修改。
7. **三端步调一致**：每次发布或有效开发变更完成验收后，须确保 **Air780EGG 实机烧录**、**生产服务器部署** 与 **脱敏核查后推送 GitHub** 保持同步（详见 `AGENTS.md`）。

## 版本记录

| 版本 | 状态 / 日期 | 类型 | 相对上一版的修改 |
|---|---|---|---|
| `1.0.0` | **历史基线**；2026-11-25 烧录（2026-12-22 归档） | 基线 | 原 11-24 版：HTTP 入口、环形缓存、心跳、停车断网等。归档：[releases/v1.0.0/main.lua](releases/v1.0.0/main.lua) |
| `1.0.1` | 未发布、未烧录（内容并入 1.1.0） | 补丁（部署入口迁移，无新增功能） | `upload_url` / `status_url` 从 HTTP 改为 HTTPS 域名入口，并更新 `max_cache` 注释。该改动来自 12-09 的 `code/main.lua`，当时未烧录，后并入 1.1.0。 |
| `1.1.0` | **历史基线**；2026-12-22 23:42 实机烧录（`仅下载脚本`，不清 fs/kv） | 次版本号：bug 修复 + 小功能增强 | 见下方「1.1.0 详细变更」。归档：[releases/v1.1.0/main.lua](releases/v1.1.0/main.lua) |
| `1.2.0` | **已烧录（由 1.2.1 替代）**；2026-12-26 19:28 实机烧录 | 次版本号：小功能增强（设备自愈 + 诊断留痕） | 见下方「1.2.0 详细变更」。归档：[releases/v1.2.0/main.lua](releases/v1.2.0/main.lua) |
| `1.2.1` | **已烧录（由 1.3.0 替代）**；2026-12-26 19:38 实机烧录（`仅下载脚本`，不清 fs/kv） | 补丁号：修复 1.2.0 两处实机固件适配问题 | 见下方「1.2.1 详细变更」。归档：[releases/v1.2.1/main.lua](releases/v1.2.1/main.lua) |
| `1.3.0` | **实机运行中**；2026-12-27 01:45 实机烧录（`仅下载脚本`，不清 fs/kv） | 次版本号：敏感配置抽离与开源准备 | 见下方「1.3.0 详细变更」。归档：[releases/v1.3.0/main.lua](releases/v1.3.0/main.lua) |

## 配套外壳设计入库：Air780EGG 双天线外壳 V3（2026-12-27，仅硬件资料与文档变更）

- **新增 `hardware/BOX-MyAir780/` 外壳设计包**：
  - 收录 Air780EGG 双天线外壳 V3（`48.6 × 98.8 × 13.8 mm`，全周阶梯子母止口免支撑打印、四角直通 M2 + 外置六角防转螺母、宽松 USB Type-C 开口及 PCB 防推拉挡块、降高 2 mm 的 GPS 陶瓷天线底座 + 背面焊点走线槽）；
  - 包含 CadQuery 参数化建模源码（`build_enclosure.py`）、工程图纸生成脚本（`make_docs.py`）、装配体与独立上下盖 `STEP`/`STL`、俯视尺寸图与天线走线装配图（PNG/PDF）、`docs/BOM.csv`、参考尺寸图及设计装配手册（`README.md`）。
- **脱敏与仓库体积控制**：
  - 在 `.gitignore` 中排除内部历史会话记录 `hardware/BOX-MyAir780/docs/dsh-deepair.md` 与绑定特定打印机的切片文件 `hardware/BOX-MyAir780/output/*.gcode`（本地文件保留，不入库）。
- **文档整合与各端状态**：
  - 同步更新根目录 `README.md`、`docs/DESIGN.md`、`AGENTS.md`；本次仅涉及硬件结构资料与文档，设备端固件（`1.3.0`）与生产服务端均无变更。

## 服务端界面优化：实时地图页精简与全量导出归位（2026-12-27，仅前端模板变更）

- **全量导出迁移至数据管理页（`/data`）**：将主表全量导出（`KML 曲线`、`KML 带点`、`GPX`、`CSV`、`NMEA 原始`）统一迁移至 `code/templates/data.html` 顶部卡片，彻底移出实时地图页。
- **实时地图页精简重构（`/`）**：合并原双层深色顶栏为浅色单行工具条，地图高度扩展至 `62vh`，下方记录表统一为全站卡片风格；原冗长纯文本状态栏重构为右上角极简状态胶囊（行驶/休眠/异常色点 + 简要电量，点击展开详情浮层并可直达 `/system` 与 `/diag`）。
- **测试与上线验收（2026-12-27 03:24）**：`tests/server_status_test.py` 与更新后的 `tests/server_admin_test.py` 全部通过；已同步 `index.html`（MD5 `f036813cf98f3bdf2ba28dfbb6ecc06a`）与 `data.html`（MD5 `dd045f4e1e09f3f39b541fe6cc98566d`）至生产服务器并重启 `gps-receiver` 验收通过，随后脱敏推送至 GitHub。

## 服务端管理后台升级（2026-12-27，仅服务端变更，设备端保持 `1.3.0` 不变）

- **轻模块化拆分（零新增第三方依赖）**：
  - 后端拆分为 `code/server.py`（Flask 入口与鉴权/路由）、`code/server_db.py`（SQLite 建表迁移、设置/密码哈希、历史心跳、出行归档、数据清理）、`code/server_track.py`（轨迹统计、平滑抽稀与 CSV/GPX/KML 生成），前端采用 `code/templates/` 统一导航模板，Nginx 无需改动。
- **双通道认证与在线修改访问密码**：
  - 新增 Session Cookie 登录/登出页（带 CSRF 防护），同时保留 HTTP Basic Auth 兼容运维脚本与监控；
  - 支持在 `/system` 修改网页访问密码（PBKDF2-SHA256 加盐哈希落库，变更后旧会话与旧口令立即失效），与设备上传 `GPS_TOKEN` 完全隔离，不影响 Air780 数据上报；`code/db.py` 新增 `reset-pass` 应急回退命令。
- **数据管理页与轨迹出行归档（`/data`、`/trips`、`/trips/<id>`）**：
  - 支持按主表起止编号预览统计与小地图轨迹，将指定片段深拷贝保存为独立出行记录（支持可选勾选归档后删除主表记录），每条出行支持单独地图查看与 KML（平滑曲线/带点）/GPX/CSV 下载；
  - 将原 `code/db.py` 的全部删除/清空/初始化操作集成到网页端，强制前置范围预览，批量与全清操作要求输入确认词 `DELETE`，且清理主表不影响已归档出行。
- **系统管理页与历史心跳分析（`/system`）**：
  - `POST /status` 新增历史心跳落库（`heartbeats` 表），服务重启后自动恢复最新设备状态；
  - 提供原生 SVG 趋势图表（VBAT 电压、Lua 内存、设备缓存、心跳到达间隔）与分页明细，整合原 `/diag` 诊断日志视图与服务端存储/磁盘状态概览。
- **自动化验证与生产上线验收（2026-12-27 02:56）**：
  - `tests/server_status_test.py`、`tests/server_admin_test.py` 与老库副本自动迁移验证全部通过；
  - 生产服务器已热备 `server.py.bak.20261227_025514` 与 `gps.db.bak.20261227_025514`，同步 `server.py`（MD5 `cba4dcf0577fca689f2a1d0bef362ef9`）、`server_db.py`、`server_track.py`、`db.py` 与 `templates/` 后重启 `gps-receiver` 为 `active`；
  - 线上验收 `/login`、`/`、`/trips`、`/data`、`/system`、`/diag`、`/status`、`/meta`、`/api/trips`、`/api/heartbeats`、`/api/system/info` 均 `200`，未登录 HTML 正确 `302` 跳转 `/login`、未登录 API 返回 `401`。

## 1.3.0 详细变更与实机验收（2026-12-27，已发布）

- **敏感配置分离（`code/main.lua` + `code/config.example.lua`）**：
  - 将 `upload_url`、`status_url`、`token` 等敏感信息从 `code/main.lua` 抽离；`CFG` 内仅保留安全占位符，开机通过 `pcall(require, "config")` 加载本地 `config.lua` 覆盖配置。
  - 若缺失 `config.lua` 或仍为占位符 `CHANGE_ME_TOKEN`，启动时打印 `config_placeholder` 告警日志，同时保证离线回归测试（`tests/parking_logic_test.lua`、`tests/self_heal_test.lua`）在无 `config.lua` 时仍可正常运行。
- **开源工程规范与文档补全**：
  - 新增 `deploy/` 部署模板（`.env.example`、`gps-receiver.service.example`、`nginx-gps.conf.example`）；
  - 新增 `LICENSE`（MIT）、重写根目录 `README.md`，并补充 `docs/DESIGN.md`、`docs/DEPLOYMENT.md`、`docs/USAGE.md`。
- **1.3.0 实机烧录与服务端部署验收（2026-12-27 01:45）**：
  - 服务端更新 `code/server.py`（MD5 `d94626089902ed6d86d46e09d8d186b5`），轮换强随机 `GPS_TOKEN` 与网页口令并迁入 `.env`（`chmod 600`），`gps-receiver` 重启后 `/status`、`/diag`、`/` 均 `200`。
  - 设备端通过 LuaTools 3.4.21「仅下载脚本」（未清 fs/kv）将 `main.lua` 与 `config.lua` 一并烧录；重启日志确认 `boot version 1.3.0 project gps_logger`、`boots=3`、`beat vbat 3.96 ver 1.3.0 mem 162 err 0`，服务端同步收到 `POST /status 200`。

## 1.2.1 详细变更与实机验收（2026-12-26，已发布）

- **修复 `errDump.dump` 空缓冲误报 `\0`**：在 Air780EGG V2056 实机上无异常日志时 `errDump.dump(buf, typ, false)` 返回 `false` 且 `buf:used() == 0`；现严格以 `buf:used() > 0` 作为有数据唯一判据，且仅读 `buf:toStr(0, used)` 并剥离 `\0` 与空白，彻底杜绝假异常上报。
- **适配 Air780EGG（EC718HM）硬件看门狗**：对照官方 `demo/wdt/internal_wdt.lua`，底层固件已自动启用 20 s 硬件看门狗，`wdt.init()` 返回 `false` 属正常；现只要 `wdt and wdt.feed` 可用即照常注册 3000 ms 周期 `wdt.feed()`，不再因 `wdt.init` 返回 `false` 而跳过喂狗。
- **服务器端配套上线（`code/server.py`）**：
  - 复用 `POST /status` 剥离 `token` 与清洗 `\0` 后，将新重启与 `errDump` 事件落盘至 `device_diag.log`；新增 `GET /diag`（Basic Auth 保护，HTML/JSON 双格式）；升级网页顶部状态栏与表格表头。
  - 生产部署：2026-12-26 19:37 重启 `gps-receiver`，新 MD5 `567b4bd42c479784cdb1b5249d8056ce`；历史备份 `/opt/gps-receiver/server.py.bak.20261226_192703`（`1.1.0` 版）等。
- **1.2.1 实机验收（2026-12-26 19:38 ~ 19:50）**：
  - 设备端日志确认：`diag boot boots=2 heal=0 streak=0 rst=pm:0,0,5`、`wdt on hw_auto feed=3000ms`、`boot version 1.2.1 project gps_logger`；连续多次心跳 `vbat 3.95~3.98V`、`ver 1.2.1`、`mem 146~209KB`、`err 0`，零告警零错误。
  - 线上 `/status`、`/diag`、`/` 全 `200`；`device_diag.log` 干净记录 1 条 `kind: "boot"`（同开机重复心跳已去重，无假 `\0` 异常，无 `token` 泄露）。
  - 自动化回归：LuatOS-PC 64bit 运行 `tests/parking_logic_test.lua`（19/19）与 `tests/self_heal_test.lua`（37/37）全通过；Flask `tests/server_status_test.py` 全通过。

## 1.2.0 详细变更（2026-12-26，已归档）

- **L1 看门狗保护**：启动 `wdt.init(9000)` 与 `3000ms` 周期喂狗（固件支持时自动启用），防止主事件循环卡死。
- **L2/L3 行驶期 4G 分级恢复 + 缓存感知保护**：
  - `do_heartbeat()` 改为校验 HTTP 200 且 `resp.code == 0` 返回布尔状态；任意 `/upload` 或 `/status` 成功即清零通信失败计数与连续自愈计数。
  - 连续 2 次心跳失败（约 10 分钟）先执行飞行模式软复位（`mobile.flymode` 断 5 秒后重连），不重启 MCU、不清空内存轨迹缓存。
  - 仅在软复位后仍持续失联时才执行硬重启：无/少量缓存（`cache_cnt <= 10`）满 25 分钟重启（`net_run`）；有较多未上传缓存（`cache_cnt > 10`）延后至 120 分钟（`net_cache`），避免山区/隧道无信号区频繁清空轨迹。
- **L4 停车期失联兜底与防地库耗电风暴**：
  - 停车期间连续 3 个联网窗口（12 小时）失败才触发一次硬重启（`net_park`）；
  - 叠加 `fskv` 24 小时冷却期 + 无 RTC 时的连续自愈退避（`heal_streak >= 1` 或上次即为停车自愈重启时自动退避至 6 窗口 = 24 小时），防止长期停在无信号地下室反复重启搜星耗电。
- **L5 内存水位自愈**：每次心跳周期检测 Lua 剩余堆（总堆 4096 KB），剩余 `< 512 KB` 时先执行 `collectgarbage("collect")` 复核，连续 2 次 GC 后仍不足才执行 `low_mem` 重启。
- **L6 诊断留痕与自建回传（不走合宙第三方云）**：
  - 启动 `errDump.config(true, 0)` 本地落盘；重启前调用 `errDump.record()` 并写入 `fskv`（`boots`、`heal_cnt`、`heal_streak`、`heal_reason`），结合 `pm.lastReson()` 在心跳新增 `rst`、`boots`、`heal`、`free_mem`、`err` 字段；
  - 仅在心跳收到服务器 HTTP 200 且 `code == 0` 后清空本地 `errDump`，弱网失败不丢异常现场。
- **修复 1.1.0 休眠日志打印顺序小瑕疵**：在 `gnss_power_off()` 清零前缓存 `park_still_sec` / `nofix_sec`，休眠日志不再打印 `0s`。
- **服务器端配套升级（`code/server.py`，待部署生产）**：
  - 复用 `POST /status`（零 Nginx 改动，同时兼容 443 与 10087），剥离 `token` 后落盘新重启与 `errDump` 事件至 `device_diag.log`；
  - 新增 `GET /diag`（Basic Auth 保护，支持 HTML 可读页与 `?format=json`）；
  - 网页顶部状态栏补全展示 `bat`、`mem`/`free_mem`、`drop`、`ver`、`rst`/`heal` 及「诊断日志」快捷入口；清理旧死代码 `load()`，表格表头 `UTC` 修正为 `记录时间`。

## 1.1.0 详细变更（2026-12-22）

- **包含 1.0.1 的 HTTPS 入口迁移**：`upload_url` / `status_url` 迁移至 HTTPS 域名入口。
- **修复停车省电判定（核心 bug）**：`gnss_power_on()` 在 G-Sensor 唤醒后会清空
  `park_anchor_lat/lon`，但旧代码只在开机首条定位时设置锚点，导致**第一次休眠/唤醒之后
  停车判定永远被跳过**（12-08~12-13 长时间原地不动却未关 GNSS/4G 的直接原因）。
  现在锚点为空时会在下一有效定位自动重建。
- **停车判定改用实际位移**：不再用静止时毛刺严重的 `rmc.speed` 做闸门；
  离锚点超过 `park_dist=100m` 且连续 `park_confirm=2` 次才确认移动、重置锚点与计时；
  否则 `park_still_sec` 每采样加 60s，连续 15 分钟即 `gnss_power_off()`；
  随后心跳主循环检测到停车，上报后调用 `mobile.flymode` 关闭 4G，并每 4 小时联网一次。
- **新增真实电量采样**：每次心跳用 `adc.open(adc.CH_VBAT)` 读 7 次 mV，去掉最高/最低后
  取平均，`bat` 以伏为单位（两位小数）上报。官方 Air780EGG ADC demo 的 API 与量程确认可用。
  `bat` 读不到时不上报该字段。注意：这是模块 VBAT 主供电脚电压，不是库仑计电量百分比。
- **新增版本上报和启动日志**：心跳新增 `ver` 字段（`VERSION`），开机打印
  `boot version 1.1.0 project gps_logger`，方便远程核对烧录版本。
- **为什么是 1.1.0（次版本号）**：同时包含 bug 修复（停车省电）和新增功能（真实 VBAT 电量上报），
  按规则取较高的「小功能增强」→ 第二位 +1，即 `1.0.0 → 1.1.0`。
- **服务器端配套修复（`server.py`）**：`/status` POST 的 `LATEST_STATUS.update(data)`
  改为先 `clear()` 再整体 `update()`，上一条有、本条不再上报的旧字段不再残留。
  生产部署：2026-12-22 23:46:21 重启 `gps-receiver`，新 MD5
  `5f32159de54bcaf635ecc65f455afb07`；备份 `/opt/gps-receiver/server.py.bak.20261222_234616`
  （旧 MD5 `7138019396c45f77aef4766393adff24`）。

## 烧录/验证记录

- 2026-12-22 23:42:17（北京时间）：LuaTools 3.4.19「仅下载脚本」→ 100%「下载成功」，
  日志 `Burn OK!`；`清除fs`/`清除kv` 未勾选。设备重启后型号 Air780EGG、
  固件 V2056 124 64bit，boot 日志 `boot version 1.1.0 project gps_logger`，
  `boot started ... park=100/15min park_confirm=2 ...`。
- 23:42:34 首次心跳日志 `beat vbat 3.96 ver 1.1.0`；服务器 `/status` 收到 `bat=3.96, ver=1.1.0`。
- 23:46:21 重启 `gps-receiver` 后清空内存状态；23:47:37 下一次真实心跳到达后 `/status` 仅含设备
  上报字段（`bat:3.97, ver:"1.1.0"` 等），不再有旧 `bat:4.1` 残留。
- 23:53:24 室内冷启动定位成功（trace `gnss state FIXED`）；23:54:20 产生升级后第一条记录
  （`record boot_marker ... cache=1`）；23:54:56 `upload ok 1 left=0`，生产 `/meta`
  从 4887 增至 **4888**（id 4888，23:54:20，坐标已记录）。HTTPS 上传实机验证通过。
- **实机停车省电验证通过**：1.1.0 重启后自 23:54:20 起连续 15 次有效定位均在 100m 锚点内，
  **00:08:20 打印 `gnss power off` / `gnss parked, sleep`**；00:08:38 心跳 `beat vbat 4.01 ver 1.1.0`
  后 `beat parked net_off next_net=4.0h`、`net off just parked`，随后 `NETIF_LINK_OFF -> IP_LOSE`。
  `/status` 收到 `gnss_on=0, fix=0, bat=4.01, ver=1.1.0`；`/meta` 至 00:08 为 4891 条。
  说明新的停车判定、关 GNSS、关 4G 链路在实机上均已生效（G-Sensor 唤醒后的再次休眠由逻辑测试覆盖）。
- 已知显示小问题（不影响动作）：原代码 `gnss_power_off()` 会先清零 `park_still_sec` 再打印
  `parked, sleep still=0s`，所以日志里 still 总是 0；实际计时/休眠已由时间线确认，下次发版可一并改为先保存再清零。
- 逻辑回归测试：`tests/parking_logic_test.lua`（Lua 5.4+ 运行）18 项通过，覆盖静止+速度毛刺、
  休眠唤醒后再次停车、单次跳点不清零、持续行驶不误休眠、心跳 bat/ver 字段。
- 服务器接口测试（Flask test_client）：旧心跳带 `bat` → 新心跳不带 `bat` 后 GET 中 `bat` 消失；
  错 token 仍返回 401。

## 当前待烧录说明

- 实机当前运行版本为 **`1.3.0`**（归档于 `releases/v1.3.0/main.lua`），与 `code/main.lua`、LuaTools 工作副本三者一致。
- 后续每次修改设备端代码并准备下载前，务必再次按规则递增 `VERSION` 并更新本文件。
