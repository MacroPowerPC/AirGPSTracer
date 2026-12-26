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

## 当前基线

- 实机运行版本：`1.3.0`，2026-12-27 01:45 烧录（归档于 [releases/v1.3.0/main.lua](releases/v1.3.0/main.lua)），与 `code/main.lua`、LuaTools 工作副本三者一致（设备内另含本地 `code/config.lua`）。
- 生产服务器 `server.py`：2026-12-27 01:28 部署上线（MD5 `d94626089902ed6d86d46e09d8d186b5`，凭据已迁入服务端 `.env`），与 [code/server.py](code/server.py) 一致。
- 历史归档 `1.2.1`、`1.2.0`、`1.1.0`、`1.0.0` 均保留在 `releases/`，可回滚。

## 注意

- 项目文档和配置里有明文凭据，不要复制到公开位置，也不要在回复中回显。
- 生产数据库 `server-live/gps.db` 只是只读快照，不要拿它覆盖服务器上的库。
