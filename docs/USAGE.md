# 操作与使用指南（USAGE）

本文档介绍设备端配置、烧录流程、LED 状态识别、Web 控制台操作以及常见故障排查方法。

---

## 1. 设备端配置与烧录

### 1.1 准备设备端配置文件
1. 在项目目录复制模板文件：
   ```text
   code/config.example.lua  -->  code/config.lua
   ```
2. 编辑 `code/config.lua`，填入你的服务端地址与鉴权 Token：
   ```lua
   return {
       upload_url = "https://your-domain.example.com/upload",
       status_url = "https://your-domain.example.com/status",
       token      = "your-strong-token",
   }
   ```
   > **注意**：`code/config.lua` 已被 `.gitignore` 忽略，请勿手动强行提交到公开仓库。

### 1.2 使用 LuaTools 烧录到 Air780EGG
1. 打开合宙 **LuaTools**，选择 Air780EGG 对应型号与底层固件（推荐 V2056+ 64bit）。
2. 在工程文件列表中确保包含以下脚本文件：
   - `code/main.lua`
   - `code/config.lua`
   - `code/exvib.lua`
3. 通过 USB 连接开发板并进入下载模式，点击 **「仅下载脚本」**（日常升级脚本无需勾选清除 `fs` / `kv`，以便保留累计开机次数和自愈状态）。
4. 观察启动日志，确认出现：
   - `boot version 1.3.0 project gps_logger`（或当前版本号）
   - 若看到 `config_placeholder` 告警，说明 `config.lua` 未一并烧录或 `token` 未修改。

> 本项目另在 `tools/flash_luatools.ps1` 提供了 Windows 下辅助同步与烧录脚本，可按需参考。

---

## 2. 板载 LED 状态说明

开发板使用 `GPIO27` 蓝色 LED 表达当前网络与 GNSS 状态：

- **常亮 / 规律闪烁**：提示 4G 注册与 GNSS 定位状态（无定位搜星中 vs 已定位 `FIXED`）。
- **熄灭**：设备已进入停车省电模式（GNSS 关闭且 4G 进入飞行模式）。

---

## 3. Web 控制台、出行归档与系统管理

使用浏览器访问 `https://your-domain.example.com/`，会自动跳转至登录页（输入 `GPS_VIEW_USER` 与当前密码登录；同时保留 HTTP Basic Auth 兼容运维脚本）。顶部导航栏串联四个主要功能页：

### 3.1 实时地图（`/`）
- **清爽单行工具条与状态胶囊**：保留时段选择、双滑块序号时间轴与刷新按钮，地图视野提升至 `62vh`；设备状态收敛为右上角极简状态胶囊（行驶/休眠/超时/异常自动区分指示色，仅在有 `errDump` 或近期自愈时高亮提醒），点击胶囊可展开规整的实时状态浮层并直达 `/system` 或 `/diag`。
- **卡片化轨迹记录表**：拖动双滑块时间轴可筛选任意时间段轨迹；点击表格任意一行可在地图上定位对应采样点。

### 3.2 出行归档（`/trips` 与 `/trips/<id>`）
- 展示已归档的历次出行记录（名称、备注、原编号范围、起止时间、自动计算的去漂移里程、耗时、最高速与有效点数）。
- 点击任意出行可进入独立轨迹查看页（带起终点标记与点位明细），并支持单独下载该次出行的 **KML（平滑曲线/带点）、GPX、CSV**。
- 出行数据以独立快照保存，后续清理主表记录不会影响已归档的出行记录。

### 3.3 数据管理（`/data`）
- **主表全量数据导出**：统一提供主表 `records` 的 `KML 平滑曲线`、`KML 带点`、`GPX`、`CSV` 与 `NMEA 原始报文` 导出（`GPX`/`KML` 默认自动收拢原地漂移、加密并平滑；如需查看原始未平滑点位，可在 URL 后附加 `?pts=1&smooth=0`）。
- **按起止编号创建归档**：输入起止 ID（或直接在下方主表速查表点击「设为起点」「设为终点」），先预览统计与小地图轨迹，再保存为独立出行记录；可按需勾选「归档后顺便从主表删除该段记录」。
- **数据库清理工具（网页版 `db.py`）**：支持删单条、删 ID 范围、删最近 N 条、删指定北京时间之前、清空全部记录与初始化数据库（重置自增 ID + 清空 NMEA 原始日志）。所有删除操作均强制**前置预览受影响范围**，批量（≥500 条）与全清/初始化操作需输入确认词 `DELETE`。

### 3.4 系统管理（`/system`）
- **心跳监控与分析**：每次设备心跳均持久化落库（重启服务后自动恢复最新设备状态）；提供近 24 小时 / 3 天 / 7 天 / 30 天 / 全部历史窗口下的 VBAT 电压、Lua 内存、设备缓存及心跳到达间隔原生趋势图与分页明细表。
- **设备诊断日志**：整合原 `/diag` 的开机/自愈/`errDump` 事件视图（原 `/diag` 与 `/diag?format=json` 路由继续保留）。
- **访问密码与安全**：支持验证旧密码后在线修改网页访问密码（以 PBKDF2-SHA256 加盐哈希存入 SQLite，旧会话立即失效）；与设备上传 `GPS_TOKEN` 完全隔离，**不影响 Air780 上传数据**。如忘记自定义密码，可在服务器执行 `python3 db.py reset-pass` 回退至 `.env` 初始密码。
- **服务端状态**：查看服务运行时长、主表/归档/心跳记录数、数据库与日志文件体积及磁盘剩余空间。

---

## 4. 诊断日志与故障排查

### 4.1 查看 `/diag` 诊断页
访问 `https://your-domain.example.com/diag`（或 `/diag?format=json`）：
- `kind = "boot"`：记录设备每次新的启动事件及硬件复位原因（如 `pm:...` 或 `heal:...`）。
- `kind = "errdump"`：设备端发生 Lua 运行异常或自愈重启前捕获的 `errDump` 日志，联网恢复后自动上报至此，便于远程定位问题。

### 4.2 常见问题
1. **设备端日志报 `config_placeholder` 或服务端返回 `401`**：
   - 检查 `code/config.lua` 是否已正确放入 LuaTools 工程并一同下载；核对 `config.lua` 中的 `token` 与服务端 `.env` 的 `GPS_TOKEN` 是否一致。
2. **长期停在地下车库后一直不上报**：
   - 属正常省电行为：无定位超 60 分钟后关闭 GNSS 并进入飞行模式，每 4 小时尝试联网一次；若地库完全无 4G 信号，L4 退避机制会在连续失败后放宽至 24 小时尝试一次，避免耗尽电瓶。
3. **测试验证**：
   - 可在本地运行 `python tests/server_status_test.py`、`python tests/server_admin_test.py`、`lua tests/parking_logic_test.lua` 与 `lua tests/self_heal_test.lua` 验证核心逻辑。
