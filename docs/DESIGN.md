# 系统设计文档（DESIGN）

本文档介绍 AirGPSTracer 的软硬件架构、设备端状态机、省电策略、分级自愈机制及前后端通信协议。

---

## 1. 硬件平台与外设

- **主控与通信模组**：合宙 Air780EGG（EC718HM 4G Cat.1 + 内置 UC6228 GNSS 定位芯片）。
- **震动传感器（G-Sensor）**：DA221（通过 `code/exvib.lua` 驱动，用于停车休眠后的震动唤醒）。
- **状态指示灯**：板载蓝色 LED（`GPIO27`，高电平点亮），由独立协程 `led_task` 统一驱动，避免多任务抢占引脚。
- **电源测量**：通过 `adc.open(adc.CH_VBAT)` 采集 7 次 VBAT 主供电脚电压（mV），去极值平均后换算为伏特（V）随心跳上报。
- **扩展硬件**：
  - `hardware/BOX-MyAir780/`：Air780EGG 双天线 3D 打印外壳 V3（外形 `48.6 × 98.8 × 13.8 mm`，全周阶梯子母止口免支撑打印、四角 M2 外置防转螺母紧固、USB-C 宽松开口、GPS 降高底座与 4G FPC 天线浅槽）。
  - `hardware/power-supply/`：Air780EGG 电源管理板设计。
  - `hardware/pt7-float-charger/`：12V 浮充电源管理设计。

---

## 2. 设备端配置与状态机

### 2.1 敏感配置分离（v1.3.0+）
`code/main.lua` 在初始化 `CFG` 默认表后，通过 `pcall(require, "config")` 加载同目录下的 `code/config.lua` 并合并覆盖对应字段（如 `upload_url`、`status_url`、`token`、`ntp_server` 等）。`config.lua` 不纳入版本控制；若未提供 `config.lua`，系统保持占位符配置并打印告警日志，同时保证离线单元测试可正常执行。

### 2.2 采样与环形缓存
- **采样频率**：默认 `freq = 60` 秒；有效定位点与上一条已记录点距离小于 `min_move`（默认 10 米）时跳过记录（开机首条 `boot_marker` 无条件记录）。
- **环形队列**：`max_cache = 2000`，使用取模环形下标覆盖写入，防止 Lua table 下标无限增长导致内存膨胀；在 4096 KB Lua 堆下 2000 条缓存约占 200–300 KB。
- **批量上传**：每 `upload_interval = 30` 秒检查一次缓存，每次最多打包 `upload_batch = 50` 条通过 `POST /upload` 上传，确认收到 `HTTP 200` 且响应 JSON `code == 0` 后出队。

### 2.3 停车省电与唤醒流程
为避免静止状态下 `rmc.speed` 漂移毛刺导致无法进入休眠，系统采用**锚点位移判定**：
1. 获取有效定位后若锚点为空则建立锚点。
2. 每次采样计算当前点与锚点距离：
   - 若超过 `park_dist`（100 米）且连续 `park_confirm`（2 次）均越界，则确认车辆移动，重置锚点与静止计时。
   - 否则累计 `park_still_sec`，达到 `park_min`（15 分钟）后关闭 GNSS（`gnss_power_off()`）。
3. 若连续无定位信号（如进入地下车库）达到 `nofix_park_min`（60 分钟），同样判定为停车并关闭 GNSS。
4. 心跳主循环检测到已进入停车状态且缓存已清空后，调用 `mobile.flymode(0, true)` 关闭 4G 射频，进入深度省电；每隔 `park_net_min`（240 分钟）临时退出飞行模式联网上报一次心跳与剩余缓存，完成后再次关闭 4G。
5. 当 DA221 G-Sensor 检测到连续震动唤醒后，重新开启 GNSS 与 4G 链路。

---

## 3. 分级自愈与诊断留痕

设备端内置多层自愈保护，防止在无人值守车载场景下死机或耗尽电瓶：

| 层级 | 触发条件 | 动作与保护机制 |
|---|---|---|
| **L1 看门狗** | 主事件循环阻塞超过固件硬件看门狗阈值 | 启动后每 3000 ms 周期调用 `wdt.feed()` 喂狗（适配 Air780EGG 底层自动硬件看门狗） |
| **L2 4G 软复位** | 行驶期连续 `net_soft_fail = 2` 次心跳失败 | 执行 `mobile.flymode` 断网 5 秒后重连，不重启 MCU、不丢内存轨迹缓存 |
| **L3 行驶硬重启** | 软复位后仍持续失联 | 无/少缓存（`<= 10` 条）满 25 分钟重启（`heal:net_run`）；较多缓存（`> 10` 条）延后至 120 分钟（`heal:net_cache`） |
| **L4 停车兜底与退避** | 停车期连续 3 个联网窗口（12 小时）失败 | 触发一次硬重启（`heal:net_park`）；叠加 `fskv` 24 小时冷却期与连续自愈退避（6 窗口 = 24 小时），防地库耗电风暴 |
| **L5 内存水位保护** | Lua 剩余堆低于 512 KB | 先触发 `collectgarbage("collect")`，连续 2 次 GC 后仍不足才执行 `heal:low_mem` 重启 |
| **L6 诊断留痕回传** | 开机或发生自愈重启、`errDump` 非空 | 通过 `fskv` 持久化开机次数 `boots`、自愈次数 `heal`、重启原因 `rst`，并随 `POST /status` 回传自建服务端后清空本地 `errDump` |

---

## 4. 服务端接口与数据存储

### 4.1 SQLite 表结构（`gps.db`）
核心表 `records` 存储轨迹点：
- `id`（自增主键）
- `device_id`（设备标识 / IMEI）
- `ts`（设备采集 Unix 时间戳）
- `lat`、`lon`、`alt`（纬度、经度、海拔）
- `speed`、`course`、`sats`（速度、航向、卫星数）
- `extra`（扩展 JSON，如 `boot_marker`）
- `recv_at`（服务端接收时间戳）

### 4.2 HTTP API 概览

| 接口 | 方法 | 鉴权方式 | 说明 |
|---|---|---|---|
| `/upload` | `POST` | JSON `token` 或 `Bearer` | 接收单条或 `records` 数组批量轨迹点，写入 SQLite 与追加日志文件 |
| `/status` | `POST` | JSON `token` | 接收设备心跳，清洗 NUL 字符，去重记录开机/异常事件到 `device_diag.log` |
| `/status` | `GET` | Basic Auth | 获取最新设备心跳状态 JSON |
| `/diag` | `GET` | Basic Auth | 查看设备启动与 `errDump` 诊断历史（支持 `?format=json`） |
| `/` | `GET` | Basic Auth | Web 地图与表格控制台 |
| `/records`、`/meta`、`/track` | `GET` | Basic Auth | 分页记录查询、库元信息、简化轨迹数组 |
| `/download.csv`、`/download.gpx`、`/download.kml` | `GET` | Basic Auth | 轨迹导出（支持平滑、加密、抽稀参数） |
