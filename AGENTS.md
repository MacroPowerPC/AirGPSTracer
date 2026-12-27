# AirGPSTracer 开发约定

本文件是给后续接手开发/调试的代理和开发者的简要约定，完整记录见 [CHANGELOG.md](CHANGELOG.md)。

## 烧录 Air780EGG 前的硬性规则

1. 修改设备端代码只改 `code/main.lua`。
2. **每次下载到 Air780 之前必须更新 `code/main.lua` 顶部的 `VERSION`**，并在 `CHANGELOG.md` 增加记录。
   - 修复 bug：递增第三位（补丁号）。
   - 小功能增强：递增第二位（次版本号），第三位归零。
   - 重大功能提升：递增第一位（主版本号），后两位归零。
3. 不要把旧版本号原样重复烧录；不要把未烧录的版本写成“已发布”。
4. 烧录前把定版后的 `code/main.lua` 复制到 `C:\Tools\LuaTools\project\air780egg-gps-logger\main.lua`
   再通过 LuaTools 下载。LuaTools 项目目录只是工作副本，不是源码主本。
5. 已发布版本归档在 `releases/vX.Y.Z/`，归档文件不再修改。

## 三端同步与脱敏上传硬性规则（烧录 / 部署 / GitHub 步调一致）

1. **统一发布闭环**：将 **生产服务器部署**、**Air780EGG 实机烧录**、**开发内容脱敏审计并及时推送至 GitHub** 视为同一变更周期的联动环节，保持三端步调一致；不得长期处于实机、线上服务端与 GitHub 仓库版本漂移的状态。
2. **单端变更同样收口**：若某次修改仅影响单端（如仅改服务端、仅改文档/硬件资料或规则配置），也须在同一轮任务内完成脱敏核查并推送至 GitHub，同时在下方「当前基线」与 `CHANGELOG.md` 中如实注明各端状态。
3. **标准执行顺序**：
   1. **开发与测试**：完成代码/文档修改（设备端按规则递增 `VERSION`），跑通 `tests/` 回归测试并更新 `CHANGELOG.md`。
   2. **生产服务器部署与验收**（服务端有变更时，部署前须经用户确认）：更新线上 `server.py` 并重启服务，核对 MD5 与 `/status`、`/diag`、`/` 健康状态；凭据仅留在服务端 `.env`。
   3. **Air780EGG 实机烧录与验收**（设备端有变更时）：复制定版 `code/main.lua` 到 LuaTools 工作副本烧录（敏感配置隔离在设备本地 `config.lua`），验证重启日志版本及服务端上报正常，并在本地归档至 `releases/vX.Y.Z/`（不入 Git）。
   4. **脱敏核查与基线对齐**：更新本文件「当前基线」与 `CHANGELOG.md` 发布状态，提交前强制核对：
      - 检查 `git status` 与 `git diff --cached`，确认 `.gitignore` 排除的私密文件（`code/config.lua`、`.env`、`releases/`、`notes/`、`server-live/`、`pclogs/`、`pcconf/`、数据库与日志等）均未被追踪或误加；
      - 扫描待提交变更与 commit message，严禁包含明文 Token、口令、真实公网 IP/私人域名、个人账号/邮箱、IMEI/ICCID/手机号、真实轨迹或常用坐标等敏感信息。
   5. **及时推送至 GitHub**（推送前须经用户确认）：执行 `git commit` 与 `git push origin main`，确认工作区干净且 `origin/main` 与当前实机/线上基线一致。

## 当前基线

- 实机运行版本：`1.3.0`，2026-12-27 01:45 烧录（归档于 [releases/v1.3.0/main.lua](releases/v1.3.0/main.lua)），与 `code/main.lua`、LuaTools 工作副本三者一致（设备内另含本地 `code/config.lua`）；本次服务端优化未改设备端固件。
- 生产服务器服务端：2026-12-27 02:56 部署上线并验收通过（`server.py` MD5 `cba4dcf0577fca689f2a1d0bef362ef9`、`server_db.py` MD5 `37ac2c909bcb46877ae23be86614b599`、`server_track.py` MD5 `32e04c5d6a3e4c072213c23de6db0ea5`、`db.py` MD5 `fd6f083d6fdb4ad8714652f941a6c747`，含 `templates/`，凭据继续保留在服务端 `.env`；上线前已热备 `server.py.bak.20261227_025514` 与 `gps.db.bak.20261227_025514`）。
- GitHub 远端同步：`origin/main` 与当前线上服务端及本地工作区保持同步（本次已脱敏推送 `hardware/BOX-MyAir780/` 外壳 V3 设计资料与配套文档）。
- 历史归档 `1.2.1`、`1.2.0`、`1.1.0`、`1.0.0` 均保留在 `releases/`，可回滚。

## 注意

- 项目文档和配置里有明文凭据，不要复制到公开位置，也不要在回复中回显。
- 生产数据库 `server-live/gps.db` 只是只读快照，不要拿它覆盖服务器上的库。
