-- LuaTools需要PROJECT和VERSION这两个信息
PROJECT = "gps_logger"
VERSION = "1.3.0"   -- 1.3.0: 敏感配置抽离至 config.lua（规则见 CHANGELOG.md）

_G.sys = require("sys")
require("sysplus")   -- http.request(...).wait() 需要

-- ======================= 配置区 =======================
local CFG = {
    -- 记录频度档位(秒): 60 = 每1分钟 / 300 = 每5分钟 / 3600 = 每60分钟
    freq = 60,

    -- 与上一条已记录点的最小直线距离(米), 低于该值不记录
    -- 建议: 1分钟档 5~10 米; 5分钟档 20~50 米; 60分钟档 100~500 米
    min_move = 10,

    -- 停车判定半径(米): 离锚点不超过该值就累计静止时长; 超过且连续 park_confirm 次
    -- 才判定真的移动, 重置锚点与计时.
    -- 只用实际位移, 不再用 rmc.speed 做速度闸门 —— 静止时 rmc.speed 毛刺很多
    -- (旧记录里静止采样约 91% 仍 >=1kn), 会把停车误判为行驶、反复清零计时.
    -- 实测静止漂移常见 30~40m; 100m 上限 + 连续确认可避开单次 GNSS 跳点.
    park_dist = 100,
    -- 连续 N 次越过 park_dist 才确认真的移动(防单次 GNSS 跳点清零)
    park_confirm = 2,

    -- 停车休眠: 连续 N 分钟内位移不超过 park_dist → 关闭 GNSS 省电
    park_min = 15,

    -- 无定位信号(no_fix)持续多久判为停车并关 GNSS(分钟)
    -- 隧道一般不超过几十分钟; 超时说明大概率停在地下深层车库
    nofix_park_min = 60,

    -- 环形队列最大缓存条数(超出后丢弃最旧未上传记录)
    -- 实测 Lua 堆 4096 KB，单条约 100~150 字节，2000 条约 195~293 KB(仅占堆 11%)，余量充裕
    -- 真正危险的是下标无限自增(cache[43200]=rec 会预留 43200 个槽)，已改为环形取模
    max_cache = 2000,

    -- 上传相关（默认占位符，实际值请在同目录 config.lua 中配置，参考 config.example.lua）
    upload_url = "https://your-domain.example.com/upload",
    status_url = "https://your-domain.example.com/status",
    token      = "CHANGE_ME_TOKEN",
    upload_batch   = 50,              -- 每次上传最多携带条数
    upload_interval = 30,             -- 上传检查间隔(秒)

    -- 心跳上报间隔(秒): 行驶中频繁报, 停车后大幅降低以省电
    -- 心跳本身要走 4G 发射, 是停车期间的主要功耗来源之一
    hb_interval_run   = 300,      -- 行驶中: 5 分钟

    -- 停车断网省电: 判定停车后进入飞行模式(4G 完全关闭), 每隔 park_net_min 分钟
    -- 临时退出飞行模式, 上报心跳 + 上传缓存, 完成后再进飞行模式
    -- 4G 保持注册是停车期间最大的功耗项, 断网比单纯降心跳频率省得多
    park_net_min      = 240,      -- 停车后每 4 小时联网一次(分钟)
    net_wait_sec      = 90,       -- 退出飞行模式后等网络注册的最长时间(秒)

    -- 时间同步(NTP), 网络就绪后同步一次, 失败不影响业务
    ntp_server = "ntp.aliyun.com",

    -- 板载蓝色 LED(核心板: 网络灯=GPIO27, 状态灯=GPIO26, 高电平点亮)
    led_enable = true,
    -- 实测: GPIO27 可控(常亮验证通过), GPIO26 无反应(原理图标注与实际不一致)
    -- 因此只用 GPIO27 一颗灯, 用闪烁节奏表达 GNSS 三态
    led_pin      = 27,    -- 唯一的板载蓝色 LED

    -- ===== 自愈与诊断配置(1.2.0 新增) =====
    wdt_timeout_ms       = 9000,   -- 看门狗超时(ms), 0=关闭
    wdt_feed_ms          = 3000,   -- 看门狗喂狗间隔(ms)

    -- 行驶期 4G 分级恢复: 先飞行模式软复位(不丢缓存), 超时再硬重启
    net_soft_fail        = 2,      -- 连续心跳失败 N 次执行一次 4G 软复位(约 10 分钟)
    net_soft_wait_sec    = 5,      -- 软复位进入飞行模式保持秒数
    net_reboot_min       = 25,     -- 无/少量缓存时, 连续失联满 N 分钟执行硬重启
    net_reboot_cache_min = 120,    -- 有较多未上传缓存时, 延后至连续失联满 N 分钟才硬重启
    cache_protect_cnt    = 10,     -- 缓存超过该条数即启用长延后保护(防山区/隧道丢轨迹)

    -- 停车期失联兜底与防风暴限频
    park_fail_reboot     = 3,      -- 停车期连续 N 个联网窗口(3x4h=12h)失败触发硬重启
    park_fail_backoff    = 6,      -- 若上次重启因停车失联且至今未连网, 退避至 N 个窗口(24h)
    park_reboot_cd_sec   = 86400,  -- 停车失联自愈冷却时间(24 小时最多 1 次)

    -- 内存水位自愈(Air780EGG V2056 64bit Lua 总堆实测 4096 KB)
    mem_free_min_kb      = 512,    -- 剩余堆低于该值先 GC, 仍不足则计一次低内存
    mem_low_confirm      = 2,      -- 连续 N 次 GC 后仍低内存才执行硬重启

    -- errDump 本地落盘与随心跳回传自建服务器
    errdump_max_bytes    = 2048,   -- 单次随心跳携带的最大异常日志字节数
}

-- 加载外部私有配置（config.lua 不入库；缺失时保持占位符，不影响本地离线逻辑测试）
local ok_cfg, user_cfg = pcall(require, "config")
if ok_cfg and type(user_cfg) == "table" then
    for k, v in pairs(user_cfg) do
        CFG[k] = v
    end
end

-- ======================= 全局状态 =======================
local cache = {}        -- 环形队列存储区
local cache_head = 1    -- 最旧记录下标
local cache_tail = 0    -- 最新记录下标
local cache_cnt  = 0
local last_lat, last_lon     -- 上一条已记录坐标
local uploading = false
local IMEI = "unknown"
local gnss_on = false         -- GNSS 当前是否供电(初始false, 由 gnss_power_on 开启)
local boot_recorded = false   -- 开机首条标志(重启后无条件记录一次)
local park_anchor_lat, park_anchor_lon   -- 停车判定锚点(窗口起点)
local park_still_sec = 0                  -- 锚点内连续秒数(有 fix 但没挪窝的累计时长)
local park_move_strikes = 0               -- 连续出现移动证据的次数(达到 park_confirm 才重置锚点)
local nofix_sec = 0                       -- 连续无定位信号的累计时长(有 fix 时清零)

-- LED 状态(两个协程只要设置标志, 由 led_task 统一驱动, 避免争抢引脚)
local led_net_ok = false      -- 4G 是否已注册上网络
local in_park_net = false     -- 是否处于"停车后临时联网"窗口
local need_net_on = false     -- 标记"网络需要恢复"(由唤醒路径置位, 主循环执行)

-- 自愈与诊断状态(1.2.0 新增)
local fskv_ready = false          -- fskv 是否初始化成功
local boot_count = 0              -- 累计开机次数(fskv 持久化)
local heal_count = 0              -- 累计自愈主动重启次数(fskv 持久化)
local heal_streak = 0             -- 连续自愈重启且尚未成功连网的次数(防重启风暴)
local boot_rst = "unknown"        -- 本次开机原因摘要(heal:... 或 pm:...)
local last_park_reboot_unix = 0   -- 上次因停车失联重启的 unix 时间戳
local last_boot_was_park_heal = false -- 上次重启是否为停车失联自愈(用于无 RTC 时的退避)
local comm_fail_cnt = 0           -- 行驶期连续心跳失败次数
local comm_fail_sec = 0           -- 行驶期累计失联秒数(不依赖 os.time, 抗 NTP 跳变)
local park_net_fail_cnt = 0       -- 停车期连续失败的联网窗口次数
local low_mem_strikes = 0         -- 连续 GC 后仍低内存的次数
local last_window_comm_ok = false -- 本次停车联网窗口内是否有任意一次心跳/上传成功

-- ======================= 自愈、持久化与诊断工具 =======================
local function fskv_get(key)
    if not (fskv_ready and fskv and fskv.get) then return nil end
    local ok, val = pcall(fskv.get, key)
    if ok then return val end
    return nil
end

local function fskv_set(key, val)
    if not (fskv_ready and fskv and fskv.set) then return false end
    local ok, res = pcall(fskv.set, key, val)
    return ok and (res ~= false)
end

local function fskv_del(key)
    if not (fskv_ready and fskv and fskv.del) then return false end
    local ok = pcall(fskv.del, key)
    return ok
end

local function read_pm_reason()
    if not (pm and pm.lastReson) then return "na" end
    local ok, r1, r2, r3 = pcall(pm.lastReson)
    if not ok or r1 == nil then return "na" end
    return tostring(r1) .. "," .. tostring(r2 or 0) .. "," .. tostring(r3 or 0)
end

-- 初始化 errDump(仅本地落盘, 关闭合宙云自动上报) + fskv 重启追踪
local function diag_boot_init()
    if errDump and errDump.config then
        -- period=0: 开启本地异常记录, 关闭自动上传合宙第三方云, 改由自建心跳回传
        pcall(errDump.config, true, 0)
    end
    local pm_rst = read_pm_reason()
    if fskv and fskv.init then
        local ok, res = pcall(fskv.init)
        fskv_ready = ok and (res ~= false)
    end
    if fskv_ready then
        boot_count = (tonumber(fskv_get("boots")) or 0) + 1
        fskv_set("boots", boot_count)
        heal_count = tonumber(fskv_get("heal_cnt")) or 0
        heal_streak = tonumber(fskv_get("heal_streak")) or 0
        last_park_reboot_unix = tonumber(fskv_get("heal_park_unix")) or 0
        local pending_reason = fskv_get("heal_reason")
        if type(pending_reason) == "string" and pending_reason ~= "" then
            boot_rst = "heal:" .. pending_reason .. "|pm:" .. pm_rst
            last_boot_was_park_heal = (pending_reason == "net_park")
            fskv_del("heal_reason")   -- 消费后即清, 避免下次普通断电误报旧原因
        else
            boot_rst = "pm:" .. pm_rst
            last_boot_was_park_heal = false
        end
    else
        boot_rst = "pm:" .. pm_rst
    end
    log.info("diag", "boot", "boots=" .. boot_count, "heal=" .. heal_count,
        "streak=" .. heal_streak, "rst=" .. boot_rst)
end

-- 启动看门狗喂狗: Air780EGG(EC718HM) 底层固件已自动启用 20s 硬件看门狗,
-- wdt.init() 在该平台返回 false, 只要 wdt.feed 可用即必须注册周期喂狗.
local function wdt_start()
    if not CFG.wdt_feed_ms or CFG.wdt_feed_ms <= 0 then return end
    if not (wdt and wdt.feed) then
        log.info("wdt", "unavailable")
        return
    end
    local mode = "hw_auto"
    if CFG.wdt_timeout_ms and CFG.wdt_timeout_ms > 0 and wdt.init then
        local ok, res = pcall(wdt.init, CFG.wdt_timeout_ms)
        if ok and res ~= false then
            mode = "init=" .. CFG.wdt_timeout_ms .. "ms"
        end
    end
    sys.timerLoopStart(function() pcall(wdt.feed) end, CFG.wdt_feed_ms)
    log.info("wdt", "on", mode, "feed=" .. CFG.wdt_feed_ms .. "ms")
end

-- 读取待上报的 errDump(系统异常 + 用户记录), 只读不删; 确认服务器 200+code=0 后再清
local function read_errdump()
    if not (errDump and errDump.dump and zbuff and zbuff.create) then
        return nil, false, false
    end
    local parts = {}
    local has_sys, has_usr = false, false

    local function read_one(typ, tag)
        if not typ then return false end
        local ok_b, buf = pcall(zbuff.create, 4096)
        if not ok_b or not buf then return false end
        local ok_d = pcall(errDump.dump, buf, typ, false)
        if not ok_d then return false end
        local used = 0
        local ok_u, u = pcall(function() return buf:used() end)
        if ok_u and type(u) == "number" then used = u end
        -- Air780EGG V2056 实机确认: 必须严格以 buf:used() > 0 判断是否有数据,
        -- 且仅读取 [0, used) 并剔除 NUL 字节, 避免将未写入的空缓冲区误报为异常日志
        if used > 0 then
            local ok_s, s = pcall(function() return buf:toStr(0, used) end)
            if ok_s and type(s) == "string" then
                s = s:gsub("%z", ""):match("^%s*(.-)%s*$") or ""
                if #s > 0 then
                    parts[#parts + 1] = "[" .. tag .. "]\n" .. s
                    return true
                end
            end
        end
        return false
    end

    has_sys = read_one(errDump.TYPE_SYS, "SYS")
    has_usr = read_one(errDump.TYPE_USR, "USR")
    if #parts == 0 then return nil, false, false end

    local text = table.concat(parts, "\n")
    local limit = CFG.errdump_max_bytes or 2048
    if #text > limit then
        -- 保留尾部最新异常上下文
        text = "...(truncated)\n" .. text:sub(#text - limit + 16)
    end
    return text, has_sys, has_usr
end

local function clear_errdump(has_sys, has_usr)
    if not (errDump and errDump.dump) then return end
    if has_sys and errDump.TYPE_SYS then
        pcall(errDump.dump, nil, errDump.TYPE_SYS, true)
    end
    if has_usr and errDump.TYPE_USR then
        pcall(errDump.dump, nil, errDump.TYPE_USR, true)
    end
end

-- 任意一次通信成功(心跳或上传 200+code=0): 清零失联计数与连续自愈计数
local function mark_comm_ok(src)
    comm_fail_cnt = 0
    comm_fail_sec = 0
    park_net_fail_cnt = 0
    last_boot_was_park_heal = false
    if in_park_net then last_window_comm_ok = true end
    if heal_streak > 0 then
        heal_streak = 0
        fskv_set("heal_streak", 0)
        log.info("heal", "streak_cleared", src or "")
    end
end

-- 记录原因与现场后执行受控重启
local function trigger_self_heal_reboot(reason, detail)
    local msg = string.format("heal_reboot reason=%s %s cache=%d boots=%d streak=%d",
        tostring(reason), tostring(detail or ""), cache_cnt, boot_count, heal_streak + 1)
    log.warn("heal", msg)
    if errDump and errDump.record then
        pcall(errDump.record, msg .. " unix=" .. tostring(os.time()))
    end
    heal_count = heal_count + 1
    heal_streak = heal_streak + 1
    fskv_set("heal_cnt", heal_count)
    fskv_set("heal_streak", heal_streak)
    fskv_set("heal_reason", tostring(reason))
    if reason == "net_park" then
        local now = os.time()
        if now and now > 1700000000 then
            last_park_reboot_unix = now
            fskv_set("heal_park_unix", now)
        end
    end
    sys.wait(500)
    if rtos and rtos.reboot then
        rtos.reboot()
    end
end

-- 检查 Lua 堆剩余内存: 低于阈值先 GC 再复核, 连续确认仍低则自愈重启
-- 返回: used_kb, free_kb (读取失败返回 -1, nil)
local function check_memory_health()
    if not (rtos and rtos.meminfo) then return -1, nil end
    local ok, total, used = pcall(rtos.meminfo, "lua")
    if not ok or not total or not used or total <= 0 then return -1, nil end
    local used_kb = math.floor(used / 1024)
    local free_kb = math.floor((total - used) / 1024)

    if free_kb < CFG.mem_free_min_kb then
        pcall(collectgarbage, "collect")
        local ok2, total2, used2 = pcall(rtos.meminfo, "lua")
        if ok2 and total2 and used2 and total2 > 0 then
            used_kb = math.floor(used2 / 1024)
            free_kb = math.floor((total2 - used2) / 1024)
        end
        if free_kb < CFG.mem_free_min_kb then
            low_mem_strikes = low_mem_strikes + 1
            log.warn("mem", "low_after_gc", "free=" .. free_kb .. "KB",
                "used=" .. used_kb .. "KB", "strikes=" .. low_mem_strikes)
            if low_mem_strikes >= CFG.mem_low_confirm then
                trigger_self_heal_reboot("low_mem",
                    string.format("free=%dKB used=%dKB", free_kb, used_kb))
            end
        else
            low_mem_strikes = 0
            log.info("mem", "gc_recovered", "free=" .. free_kb .. "KB", "used=" .. used_kb .. "KB")
        end
    else
        low_mem_strikes = 0
    end
    return used_kb, free_kb
end

-- ======================= 工具函数 =======================
local function get_imei()
    local cands = {
        function() return mobile.imei() end,
        function() return misc.getImei() end,
        function() return hmeta.imei() end,
    }
    for _, f in ipairs(cands) do
        local ok, v = pcall(f)
        if ok and v and tostring(v) ~= "" then return tostring(v) end
    end
    return "unknown"
end

-- 两点球面距离(米), haversine
local function dist_m(lat1, lon1, lat2, lon2)
    if not (lat1 and lon1 and lat2 and lon2) then return 1e9 end
    local R = 6371000
    local rad = math.pi / 180
    local dlat = (lat2 - lat1) * rad
    local dlon = (lon2 - lon1) * rad
    local a = math.sin(dlat / 2) ^ 2
            + math.cos(lat1 * rad) * math.cos(lat2 * rad) * math.sin(dlon / 2) ^ 2
    return 2 * R * math.asin(math.min(1, math.sqrt(a)))
end

-- NMEA 校验和(异或)
local function nmea_checksum(body)
    local cs = 0
    for i = 1, #body do
        cs = cs ~ string.byte(body, i)
    end
    return string.format("%02X", cs)
end

-- 十进制度 -> NMEA ddmm.mmm(lat) / dddmm.mmm(lon)
local function deg_to_nmea(deg, is_lat)
    local a = math.abs(deg)
    local d = math.floor(a)
    local m = (a - d) * 60
    m = math.floor(m * 1000 + 0.5) / 1000   -- 保留 3 位小数
    if m >= 60 then d = d + 1; m = 0 end
    if is_lat then
        return string.format("%02d%06.3f", d, m)
    else
        return string.format("%03d%06.3f", d, m)
    end
end

local function fmt_time(rmc)
    return string.format("%02d%02d%02d",
        math.floor(rmc.hour or 0), math.floor(rmc.min or 0), math.floor(rmc.sec or 0))
end

local function fmt_date(rmc)
    return string.format("%02d%02d%02d",
        math.floor(rmc.day or 1), math.floor(rmc.month or 1), math.floor(rmc.year or 2000) % 100)
end

local function build_rmc(rmc)
    local ns = rmc.lat >= 0 and "N" or "S"
    local ew = rmc.lng >= 0 and "E" or "W"
    local body = string.format("GPRMC,%s,A,%s,%s,%s,%s,%.1f,%.1f,%s,,",
        fmt_time(rmc), deg_to_nmea(rmc.lat, true), ns,
        deg_to_nmea(rmc.lng, false), ew, rmc.speed or 0, rmc.course or 0, fmt_date(rmc))
    return "$" .. body .. "*" .. nmea_checksum(body)
end

local function build_gga(gga, rmc)
    local lat = gga.latitude or rmc.lat
    local lon = gga.longitude or rmc.lng
    local ns = lat >= 0 and "N" or "S"
    local ew = lon >= 0 and "E" or "W"
    local hdop = gga.hdop and tostring(gga.hdop) or ""
    local body = string.format("GPGGA,%s,%s,%s,%s,%s,%d,%02d,%s,%.1f,M,,M,,",
        fmt_time(rmc), deg_to_nmea(lat, true), ns,
        deg_to_nmea(lon, false), ew,
        gga.fix_quality or 1, gga.satellites_tracked or 0, hdop, gga.altitude or 0)
    return "$" .. body .. "*" .. nmea_checksum(body)
end

-- ======================= 环形队列(下标取模回绕) =======================
-- 关键: 下标必须对 CFG.max_cache 取模, 不能无限自增.
-- 若无限自增, cache[43200]=... 会让 Lua 表的数组部分预留 43200 个槽,
-- 内存随运行时长线性膨胀(30 天约 700KB), 远超 Air780EGG 的 Lua 堆 -> OOM 崩溃.
local cache_dropped = 0     -- 因缓存满而丢弃的记录总数(用于告警观测)

local function cache_push(rec)
    if cache_cnt >= CFG.max_cache then
        -- 队列已满: 丢弃最旧一条(head 前移)
        -- 场景: 长时间无 4G 信号(如长途穿越无覆盖区), 缓存达上限后只能丢最旧数据
        cache[cache_head] = nil
        cache_head = (cache_head % CFG.max_cache) + 1
        cache_cnt = cache_cnt - 1
        cache_dropped = cache_dropped + 1
        if cache_dropped % 100 == 1 then
            log.warn("cache", "full, drop oldest", "dropped=" .. cache_dropped)
        end
    end
    cache_tail = (cache_tail % CFG.max_cache) + 1   -- 恒在 1..max_cache 内
    cache[cache_tail] = rec
    cache_cnt = cache_cnt + 1
end

local function cache_pop()
    if cache_cnt <= 0 then return nil end
    local rec = cache[cache_head]
    cache[cache_head] = nil
    cache_head = (cache_head % CFG.max_cache) + 1
    cache_cnt = cache_cnt - 1
    if cache_cnt == 0 then
        -- 清空后归位, 避免下标长期漂移(虽然取模后不会溢出, 归位更直观)
        cache_head, cache_tail = 1, 0
    end
    return rec
end

local function cache_peek(n)
    local out = {}
    if cache_cnt <= 0 then return out end
    -- 从头开始按环形顺序取 n 条, 最多绕一圈
    local idx = cache_head
    local limit = CFG.max_cache
    for _ = 1, cache_cnt do
        local rec = cache[idx]
        if rec then
            out[#out + 1] = rec
            if #out >= n then break end
        end
        idx = (idx % limit) + 1
    end
    return out
end


-- ======================= 板载 LED 指示 =======================
-- 原理图标注有两颗蓝色 LED(网络灯 GPIO27 / 状态灯 GPIO26), 高电平点亮。
-- 实测结果: GPIO27 可控(常亮测试通过); GPIO26 无任何反应, 与原理图不符。
-- 因此只用 GPIO27 一颗灯, 用闪烁节奏表达 GNSS 三态:
--   灭          = GNSS 已关(停车休眠)
--   快闪 2Hz    = GNSS 开机, 尚未定位(搜星中)
--   慢闪 0.5Hz  = GNSS 已定位(正常工作)
-- 只允许 led_task 这唯一协程写引脚, 避免多个协程争抢导致节奏被打断

local LED = {}   -- 缓存引脚对象, 空表示未启用

local function led_init()
    if not CFG.led_enable then return end
    local ok = pcall(function()
        LED.pin = gpio.setup(CFG.led_pin, 0)    -- 输出, 初始灭
    end)
    if not ok then
        LED = {}
        log.warn("led", "init failed")
        return
    end
    log.info("led", "on", "pin=" .. CFG.led_pin)
end

-- 上传结果闪光提示(预留)
-- 唯一的一颗灯现在专职显示 GNSS 三态, 不再叠加网络/上传提示,
-- 否则两种语义会混淆(比如上传闪 3 次 vs 搜星快闪分不清)。
-- 保留空函数是为了不改动各处调用点。
local function led_blink(n)
end

local function led_set(pin_obj, on)
    if not pin_obj then return end
    pcall(function() pin_obj(on and 1 or 0) end)
end

-- LED 驱动协程: 每 100ms 刷一次, 用 tick 计数做各种节奏
local function led_task()
    if not LED.pin then return end   -- LED 未启用或初始化失败: 不占用电量
    local tick = 0
    while true do
        tick = tick + 1          -- 100ms 一格

        -- ===== 板载蓝色 LED(GPIO27): GNSS 三态, 一眼可辨 =====
        -- 灭           = GNSS 已关(停车休眠), 最省电
        -- 快闪(2Hz)    = GNSS 开机但还没定位(搜星中)
        -- 慢闪(0.5Hz)  = GNSS 已定位(正常工作)
        local on
        if not gnss_on then
            on = false                            -- 关: 灭
        elseif not libgnss.isFix() then
            on = (tick % 5 < 3)                   -- 快闪: 周期0.5s, 每秒闪2次
        else
            on = (tick % 20 < 3)                  -- 慢闪: 周期2s, 每2秒闪1次
        end
        led_set(LED.pin, on)

        sys.wait(100)
    end
end


-- ======================= GNSS 电源控制(省电) =======================
local function gnss_power_on()
    if gnss_on then return end     -- 已供电, 不重复初始化(避免打断搜星)
    pcall(function() libgnss.clear() end)
    pcall(function() pm.power(pm.GPS, true) end)          -- 给 GNSS 供电
    pcall(function() uart.setup(2, 115200) end)           -- UC6228 接内部 UART2
    sys.wait(100)                                         -- 等 GNSS 上电稳定
    pcall(function() libgnss.bind(2) end)                 -- NMEA 喂给 libgnss
    pcall(function() uart.write(2, "$CFGMSG,0,0,1\r\n") end) -- 开 GGA
    sys.wait(20)
    pcall(function() uart.write(2, "$CFGMSG,0,4,1\r\n") end) -- 开 RMC
    sys.wait(20)
    gnss_on = true
    -- 唤醒后重新开始停车计时(避免沿用休眠前的旧计时)
    park_anchor_lat, park_anchor_lon = nil, nil
    park_still_sec = 0
    park_move_strikes = 0
    nofix_sec = 0
    log.info("gnss", "power on")
end

local function gnss_power_off()
    if not gnss_on then return end  -- 已关闭, 不重复
    pcall(function() libgnss.clear() end)
    pcall(function() uart.close(2) end)
    pcall(function() pm.power(pm.GPS, false) end)         -- 关 GNSS 供电省电
    gnss_on = false
    -- 重置停车判定状态: 下次唤醒后重新开始计时
    park_anchor_lat, park_anchor_lon = nil, nil
    park_still_sec = 0
    park_move_strikes = 0
    nofix_sec = 0
    log.info("gnss", "power off")
end

-- ======================= G-Sensor 静态检测(DA221) =======================
local GS = {
    ok = false,     -- 是否成功启用
    exvib = nil,    -- 库引用
    last_mag = nil, -- 上一次加速度幅度
    moving = 0,     -- 连续运动采样次数
    thresh = 0.08,  -- 幅度变化阈值(g), 可调
}

local function gs_init()
    local ok, exvib = pcall(require, "exvib")
    if not ok then
        log.info("gsensor", "exvib not found, use distance filter only")
        return
    end
    pcall(function() exvib.open(2) end)  -- 运动检测模式(±4g)
    GS.exvib = exvib
    sys.wait(500)                        -- 等 DA221 初始化完成
    GS.ok = true
    log.info("gsensor", "on")
end

local function gs_tick()
    if not GS.ok or not GS.exvib then return end
    local ok, x, y, z = pcall(GS.exvib.read_xyz)
    if not ok or not x then return end
    local mag = math.sqrt(x * x + y * y + z * z)   -- 静止时 ≈ 1g
    if GS.last_mag then
        if math.abs(mag - GS.last_mag) >= GS.thresh then
            GS.moving = GS.moving + 1
        else
            GS.moving = 0
        end
        -- 连续运动 1 秒(1 次采样)即唤醒 GNSS(误唤醒代价小, 漏唤醒代价大)
        if GS.moving >= 1 and not gnss_on then
            gnss_power_on()
            need_net_on = true      -- 同时要求恢复网络(停车期间是断网状态)
        end
    end
    GS.last_mag = mag
end

-- ======================= 记录逻辑 =======================

local function do_record()
    -- GNSS 已休眠: 不判断任何东西, 等 G-Sensor 唤醒
    if not gnss_on then return end

    -- ===== 无定位信号分支(隧道 / 深层车库) =====
    if not libgnss.isFix() then
        nofix_sec = nofix_sec + CFG.freq
        if nofix_sec >= CFG.nofix_park_min * 60 then
            -- 连续 60 分钟无信号: 隧道不可能这么长, 判为停车
            local sec = nofix_sec
            gnss_power_off()
            log.info("gnss", "parked, sleep", "nofix=" .. sec .. "s")
            return
        end
        -- 每分钟只在整分钟打日志, 避免隧道里刷屏
        if nofix_sec % 60 == 0 then
            local r = libgnss.getRmc(2)
            local g = libgnss.getGga(2)
            log.info("record", "no_fix", "nofix=" .. nofix_sec .. "s",
                "rmc=" .. (r and "Y" or "N") .. (r and ("/" .. tostring(r.valid)) or ""),
                "gga=" .. (g and "Y" or "N") .. (g and ("/sats=" .. tostring(g.sats)) or ""))
        end
        return
    end

    -- 有信号了: 无信号计时清零(关键! 否则隧道+停车会误判)
    if nofix_sec > 0 then
        log.info("record", "fix_restored", "nofix_was=" .. nofix_sec .. "s")
        nofix_sec = 0
    end

    local rmc = libgnss.getRmc(2)
    local gga = libgnss.getGga(2)
    if not rmc or not rmc.lat or not rmc.lng then return end
    if rmc.valid == false then return end

    -- ===== 停车休眠判断(锚点窗口法) =====
    -- 用"与窗口锚点的距离"而非"与上条记录的距离": 车停着时 GNSS 漂移
    -- 会让相邻两点距离反复超过 min_move, 从而永远凑不满计时
    -- 关键: G-Sensor 唤醒后 gnss_power_on() 会清空锚点; 锚点为空时必须
    -- 在这里用当前定位重新建锚, 否则一次唤醒后停车判定会被永远跳过.
    if not park_anchor_lat then
        park_anchor_lat, park_anchor_lon = rmc.lat, rmc.lng
        park_still_sec = 0
        park_move_strikes = 0
    end

    local d_anchor = dist_m(park_anchor_lat, park_anchor_lon, rmc.lat, rmc.lng)
    -- 移动证据只看实际位移: 离锚点超过 park_dist 才可能重置.
    -- 单次越界不立即重置, 连续 park_confirm 次才确认(防单次 GNSS 跳点清零计时).
    local moving = d_anchor > CFG.park_dist
    if moving then
        park_move_strikes = park_move_strikes + 1
        if park_move_strikes >= CFG.park_confirm then
            -- 连续越界确认真的在移动 → 重置锚点和计时
            park_anchor_lat, park_anchor_lon = rmc.lat, rmc.lng
            park_still_sec = 0
            park_move_strikes = 0
            log.info("park", "anchor reset", "d=" .. math.floor(d_anchor) .. "m",
                "spd=" .. string.format("%.2f", rmc.speed or 0) .. "kn")
        end
        -- 尚未确认的第一次越界: 不累计静止时长, 也不立即休眠
    else
        -- 仍在停车半径内(或低速漂移未超上限) → 累计静止时长
        park_move_strikes = 0
        park_still_sec = park_still_sec + CFG.freq
        if park_still_sec >= CFG.park_min * 60 then
            local sec = park_still_sec
            gnss_power_off()   -- 连续 park_min 分钟没挪窝 → 停车休眠(主循环随后关 4G)
            log.info("gnss", "parked, sleep", "still=" .. sec .. "s")
            return
        end
    end

    if not boot_recorded then
        -- 开机后第一条定位: 无条件记录, 作为系统开始正常工作的标志
        boot_recorded = true
        log.info("record", "boot_marker")
    else
        -- 距离过滤: 与上一条过近则不记录
        if last_lat and dist_m(last_lat, last_lon, rmc.lat, rmc.lng) < CFG.min_move then
            return
        end
    end

    local t = "unknown"
    if rmc.year and rmc.month and rmc.day then
        t = string.format("%04d-%02d-%02d %02d:%02d:%02d",
            rmc.year, rmc.month, rmc.day,
            math.floor(rmc.hour or 0), math.floor(rmc.min or 0), math.floor(rmc.sec or 0))
    end

    local rec = {
        t     = t,                     -- UTC 时间
        unix  = os.time(),
        lat   = rmc.lat,
        lon   = rmc.lng,
        alt   = (gga and gga.altitude) or 0,
        speed = rmc.speed or 0,
        sats  = (gga and gga.satellites_tracked) or 0,
        rmc   = build_rmc(rmc),
        gga   = build_gga(gga or {}, rmc),
    }

    cache_push(rec)
    last_lat, last_lon = rmc.lat, rmc.lng
    log.info("record", rec.t,
        string.format("%.6f,%.6f alt=%.1f", rec.lat, rec.lon, rec.alt), "cache=" .. cache_cnt)
end


-- ======================= 上传逻辑 =======================
local function do_upload()
    if uploading or cache_cnt <= 0 then return end
    if socket.localIP() == nil then return end   -- 无网络则跳过

    uploading = true
    local batch = cache_peek(CFG.upload_batch)
    local n = #batch
    if n > 0 then
        local payload = json.encode({ id = IMEI, token = CFG.token, recs = batch })
        local code, headers, body = http.request("POST", CFG.upload_url,
            { ["Content-Type"] = "application/json" }, payload, { timeout = 15000 }).wait()

        if code == 200 then
            local resp = json.decode(body or "{}")
            if type(resp) == "table" and resp.code == 0 then
                for _ = 1, n do cache_pop() end
                mark_comm_ok("upload")
                log.info("upload", "ok", n, "left=" .. cache_cnt)
                led_blink(1)          -- 上传成功: 网络灯快闪 1 次
            else
                log.warn("upload", "bad_resp", body and body:sub(1, 80) or "")
                led_blink(3)          -- 服务器应答异常: 快闪 3 次
            end
        else
            log.warn("upload", "fail", tostring(code), body and tostring(body):sub(1, 80) or "")
            led_blink(5)              -- 连不上服务器: 快闪 5 次
        end
    end
    uploading = false
end

-- ======================= 心跳/状态上报 =======================
-- 读取模块主供电脚 VBAT 电压(mV). 依据 Air780EGG 官方 ADC demo:
-- adc.open(adc.CH_VBAT) 后 adc.get(adc.CH_VBAT) 读 mV; 多次采样去极值后平均.
local function read_vbat_mv()
    if not adc then return nil end
    local samples = {}
    local ok = pcall(function()
        adc.open(adc.CH_VBAT)
        for _ = 1, 7 do
            local mv = adc.get(adc.CH_VBAT)
            if mv and mv > 0 then samples[#samples + 1] = mv end
        end
    end)
    pcall(function() adc.close(adc.CH_VBAT) end)
    if not ok or #samples == 0 then return nil end
    table.sort(samples)
    local lo, hi = 1, #samples
    if #samples >= 3 then lo, hi = 2, #samples - 1 end
    local sum = 0
    for i = lo, hi do sum = sum + samples[i] end
    return sum / (hi - lo + 1)
end

local function do_heartbeat()
    -- 每次心跳周期均检查内存水位(即使暂时断网也能发现泄漏并自愈)
    local mem_kb, free_kb = check_memory_health()
    if socket.localIP() == nil then
        log.warn("beat", "skip_no_ip", "cache=" .. cache_cnt)
        return false
    end
    local bat_mv = read_vbat_mv()
    local bat_v = nil
    if bat_mv then bat_v = math.floor(bat_mv / 10 + 0.5) / 100 end   -- 伏, 保留两位小数
    local err_txt, has_sys, has_usr = read_errdump()
    local st = {
        id = IMEI,
        token = CFG.token,
        unix = os.time(),
        fix = libgnss.isFix() and 1 or 0,
        cache = cache_cnt,
        gnss_on = (gnss_on and 1) or 0,
        mem = mem_kb,          -- Lua 堆已用 KB, -1 表示读取失败
        free_mem = free_kb,    -- Lua 堆剩余 KB
        drop = cache_dropped,  -- 因缓存满被丢弃的记录数(0 = 从未丢过)
        bat = bat_v,           -- 实测 VBAT 电压(V); 读取失败时 JSON 中省略该字段
        ver = VERSION,         -- 当前脚本版本, 便于远程核对烧录版本
        rst = boot_rst,        -- 本次开机/自愈重启原因
        boots = boot_count,    -- 累计启动次数
        heal = heal_count,     -- 累计自愈重启次数
        err = err_txt,         -- 仅在存在未上报 errDump 日志时附带
    }
    log.info("beat", "vbat", bat_v and string.format("%.2f", bat_v) or "na",
        "ver", VERSION, "mem", mem_kb, "err", err_txt and #err_txt or 0)
    local ok, code, headers, body = pcall(function()
        return http.request("POST", CFG.status_url,
            { ["Content-Type"] = "application/json" }, json.encode(st), { timeout = 8000 }).wait()
    end)
    if ok and code == 200 then
        local resp_ok, resp = pcall(json.decode, body or "{}")
        if resp_ok and type(resp) == "table" and resp.code == 0 then
            if err_txt then
                clear_errdump(has_sys, has_usr)
                log.info("diag", "errdump_uploaded_and_cleared", #err_txt)
            end
            mark_comm_ok("heartbeat")
            return true
        end
        log.warn("beat", "bad_resp", tostring(body and tostring(body):sub(1, 80) or ""))
        return false
    end
    log.warn("beat", "fail", tostring(ok and code or "pcall_err"))
    return false
end

-- ======================= 事件订阅 =======================
sys.subscribe("IP_READY_IND", function()
    log.info("net", "ready", socket.localIP())
    led_net_ok = true
    pcall(function() socket.sntp(CFG.ntp_server) end)
end)

sys.subscribe("GNSS_STATE", function(event)
    log.info("gnss", "state", event)  -- FIXED 定位成功 / LOSE 定位丢失
end)

-- ======================= 启动任务 =======================
sys.taskInit(function()
    IMEI = get_imei()
    diag_boot_init()
    wdt_start()
    log.info("boot", "version", VERSION, "project", PROJECT)
    log.info("boot", "imei", IMEI)
    if not ok_cfg or CFG.token == "CHANGE_ME_TOKEN" or CFG.token == "" then
        log.warn("boot", "config_placeholder", "copy config.example.lua to config.lua before flashing")
    end

    -- 初始化内置 GNSS(UC6228)
    gnss_power_on()
    pcall(function() libgnss.rtcAuto(true) end)            -- 定位成功自动校准 RTC
    log.info("boot", "gnss_started")

    gs_init()   -- G-Sensor 始终开启(用于唤醒 GNSS)

    led_init()                  -- 板载蓝色 LED 状态指示
    sys.taskInit(led_task)      -- LED 驱动必须在 led_init 之后启动(依赖引脚对象)

    sys.timerLoopStart(do_record, CFG.freq * 1000)
    log.info("boot", "started", "freq=" .. CFG.freq, "min_move=" .. CFG.min_move,
        "park=" .. CFG.park_dist .. "/" .. CFG.park_min .. "min",
        "park_confirm=" .. CFG.park_confirm,
        "nofix_park=" .. CFG.nofix_park_min .. "min", "max_cache=" .. CFG.max_cache)
end)

-- G-Sensor 采样任务(协程: gnss_power_on 里有 sys.wait, 不能放 timerLoopStart 里)
sys.taskInit(function()
    while true do
        gs_tick()
        sys.wait(1000)
    end
end)

-- 上传任务：单独一个协程(因为 http.request().wait() 需要协程才能 yield)
sys.taskInit(function()
    while true do
        do_upload()
        sys.wait(CFG.upload_interval * 1000)
    end
end)

-- ======================= 停车断网省电 =======================
-- 思路: 4G 保持注册是停车期间最大的功耗项(官方常规模式最小 4.6mA, 实网远高),
-- 单纯降低心跳频率几乎无效(心跳只占 0.2%)。因此判定停车后直接进飞行模式,
-- 每 park_net_min(默认4小时)临时联网一次, 上报心跳+上传缓存, 完成后重新断网。

-- 进入飞行模式(断网), 返回是否成功
local function net_off(reason)
    if socket.localIP() == nil and not led_net_ok then
        -- 已经没网了, 只确保飞行模式已开
        pcall(function() mobile.flymode(0, true) end)
        return
    end
    log.info("net", "off", reason or "")
    pcall(function() mobile.flymode(0, true) end)
    led_net_ok = false
end

-- 退出飞行模式并等待网络就绪(最多等 CFG.net_wait_sec 秒)
local function net_on_wait()
    log.info("net", "on try")
    pcall(function() mobile.flymode(0, false) end)
    local deadline = CFG.net_wait_sec
    local waited = 0
    while waited < deadline do
        if socket.localIP() ~= nil then
            log.info("net", "on ok", socket.localIP())
            led_net_ok = true
            return true
        end
        sys.wait(1000)
        waited = waited + 1
    end
    log.warn("net", "on timeout", waited .. "s")
    return false
end

-- 4G 基带软复位(进出飞行模式, 不重启 MCU, 完全保留内存轨迹缓存)
local function net_soft_reset(reason)
    log.warn("net", "soft_reset", reason or "")
    net_off("soft_reset")
    sys.wait((CFG.net_soft_wait_sec or 5) * 1000)
    return net_on_wait()
end

-- 行驶期通信健康状态机: 先软复位 4G, 长时间失联按缓存多少分级决定何时硬重启
local function handle_run_comm_result(ok, elapsed_sec)
    if ok then return end
    comm_fail_cnt = comm_fail_cnt + 1
    comm_fail_sec = comm_fail_sec + (elapsed_sec or CFG.hb_interval_run)

    local protect = cache_cnt > CFG.cache_protect_cnt
    local reboot_sec = (protect and CFG.net_reboot_cache_min or CFG.net_reboot_min) * 60

    log.warn("heal", "run_comm_fail",
        "cnt=" .. comm_fail_cnt, "sec=" .. comm_fail_sec .. "/" .. reboot_sec,
        "cache=" .. cache_cnt, "protect=" .. (protect and "Y" or "N"))

    if comm_fail_sec >= reboot_sec then
        trigger_self_heal_reboot(protect and "net_cache" or "net_run",
            string.format("fails=%d sec=%d", comm_fail_cnt, comm_fail_sec))
        return
    end

    if CFG.net_soft_fail > 0 and (comm_fail_cnt % CFG.net_soft_fail == 0) then
        if net_soft_reset("hb_fail=" .. comm_fail_cnt) then
            -- 软复位重连成功, 立即补发一次心跳确认业务通路恢复
            do_heartbeat()
        end
    end
end

-- 停车期失联兜底状态机: 连续多窗口失败触发硬重启, 叠加 24h 冷却与 streak 退避防地库耗电风暴
local function handle_park_comm_result(ok)
    if ok then
        park_net_fail_cnt = 0
        return
    end
    park_net_fail_cnt = park_net_fail_cnt + 1
    local backoff = last_boot_was_park_heal or (heal_streak >= 1)
    local need_fails = backoff and CFG.park_fail_backoff or CFG.park_fail_reboot

    local now = os.time()
    local in_cooldown = (now and now > 1700000000)
        and (last_park_reboot_unix > 1700000000)
        and ((now - last_park_reboot_unix) < CFG.park_reboot_cd_sec)

    log.warn("heal", "park_comm_fail",
        "cnt=" .. park_net_fail_cnt .. "/" .. need_fails,
        "backoff=" .. (backoff and "Y" or "N"),
        "cooldown=" .. (in_cooldown and "Y" or "N"))

    if park_net_fail_cnt >= need_fails and not in_cooldown then
        trigger_self_heal_reboot("net_park",
            string.format("windows=%d backoff=%s", park_net_fail_cnt, backoff and "Y" or "N"))
    end
end

-- 停车联网窗口: 临时联网 -> 上报心跳 -> 上传缓存 -> 重新断网
local function park_net_window()
    in_park_net = true
    last_window_comm_ok = false
    if not net_on_wait() then
        -- 联网失败(地下室无信号或基带异常), 检查内存后回飞行模式并交由停车兜底状态机计数
        check_memory_health()
        in_park_net = false
        net_off("park window failed")
        handle_park_comm_result(false)
        return
    end
    -- 网络就绪: 同步时间 + 上报状态 + 上传积压的轨迹
    pcall(function() socket.sntp(CFG.ntp_server) end)
    if do_heartbeat() then last_window_comm_ok = true end
    -- 缓存可能积压很多(4小时 × 每分钟1条 = 240 条), 而 do_upload 每次只传 batch 条
    -- 所以循环上传, 直到清空或连续 3 次没进展(信号差/服务器忙)就放弃, 别耗光窗口时间
    local rounds, stall = 0, 0
    while cache_cnt > 0 and rounds < 20 and stall < 3 do
        local before = cache_cnt
        do_upload()
        rounds = rounds + 1
        if cache_cnt >= before then
            stall = stall + 1          -- 本轮没传出去, 累计失败次数
            sys.wait(1000)
        else
            stall = 0
        end
    end
    log.info("net", "park upload", "left=" .. cache_cnt, "rounds=" .. rounds)
    if do_heartbeat() then last_window_comm_ok = true end  -- 上传后再报一次, 让页面看到最新缓存数
    local window_ok = last_window_comm_ok
    in_park_net = false
    net_off("park window done")
    handle_park_comm_result(window_ok)
end

-- 心跳/联网主循环(替代原来的固定间隔心跳)
-- 行驶中(GNSS开): 每 hb_interval_run 秒心跳一次, 网络常驻
-- 停车后(GNSS关): 进飞行模式, 每 park_net_min 分钟唤醒联网一次
sys.taskInit(function()
    sys.wait(15000)
    local was_parked = false
    while true do
        local parked = not gnss_on          -- GNSS 关闭 = 已判定停车

        if parked then
            if not was_parked then
                -- 刚转入停车: 先正常上报一次, 让页面立刻知道"已停车/GNSS关"
                do_heartbeat()
                log.info("beat", "parked", "net_off",
                    "next_net=" .. (CFG.park_net_min / 60) .. "h")
                net_off("just parked")
            end
            was_parked = true
            -- 断网等待, 每 60 秒检查一次是否被 G-Sensor 唤醒
            local left = CFG.park_net_min * 60
            local woke = false
            while left > 0 do
                -- 60 秒一检查, 让 G-Sensor 唤醒后最多 1 分钟就恢复行驶模式
                local step = (left > 60) and 60 or left
                sys.wait(step * 1000)
                left = left - step
                if gnss_on then          -- 被唤醒, 立刻恢复行驶模式
                    woke = true
                    log.info("beat", "wake", "left=" .. left .. "s")
                    break
                end
            end
            if not woke then
                -- 4小时到: 临时联网上报一次, 再断网
                park_net_window()
            end
        else
            -- 行驶中: 网络常驻, 常规心跳
            if was_parked then
                log.info("beat", "resumed", "next=" .. (CFG.hb_interval_run / 60) .. "min")
                was_parked = false
                comm_fail_cnt = 0
                comm_fail_sec = 0
            end
            -- 停车期间断网了, 恢复行驶时必须把网络拉回来
            -- (GS.moving 唤醒路径只开 GNSS, 这里统一负责联网, 避免漏网)
            if need_net_on or socket.localIP() == nil then
                need_net_on = false
                if socket.localIP() == nil then net_on_wait() end
            end
            local hb_ok = do_heartbeat()
            handle_run_comm_result(hb_ok, CFG.hb_interval_run)
            -- 分片等待, 随时响应停车状态变化
            local left = CFG.hb_interval_run
            while left > 0 do
                local step = (left > 60) and 60 or left
                sys.wait(step * 1000)
                left = left - step
                if not gnss_on then break end
            end
        end
    end
end)

sys.run()
