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

## 3. Web 控制台与轨迹导出

使用浏览器访问 `https://your-domain.example.com/`，输入配置的 `GPS_VIEW_USER` 和 `GPS_VIEW_PASS` 登录：

- **顶部状态栏**：实时显示设备最新心跳时间、电池/VBAT 电压（`bat`）、内存占用（`mem` / `free_mem`）、缓存丢弃计数（`drop`）、固件版本（`ver`）、重启与自愈次数（`rst` / `heal`），以及跳转 **「诊断日志」**（`/diag`）的快捷入口。
- **地图与时间轴**：拖动双滑块时间轴可筛选任意时间段轨迹；点击表格任意一行可在地图上定位对应采样点。
- **轨迹导出**：
  - `CSV`：原始结构化数据表。
  - `GPX` / `KML`：默认自动执行原地漂移收拢、稀疏段加密与移动平均平滑，适合导入地图软件或 Google Earth 查看；如需查看原始未平滑点位，可在 URL 后附加 `?pts=1&smooth=0`。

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
   - 可在本地运行 `python tests/server_status_test.py`、`lua tests/parking_logic_test.lua` 与 `lua tests/self_heal_test.lua` 验证核心逻辑。
