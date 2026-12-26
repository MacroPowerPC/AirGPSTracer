-- 设备自愈逻辑全覆盖回归测试（不连接硬件）
-- 用法: lua tests/self_heal_test.lua  或用 LuatOS PC 模拟器运行
-- 可通过环境变量 MAIN_LUA 指向待测 main.lua，默认 code/main.lua

local main_path = os.getenv("MAIN_LUA") or "code/main.lua"

local timers, tasks, logs = {}, {}, {}

local sys = {}
function sys.wait(ms) end
function sys.taskInit(fn) tasks[#tasks + 1] = fn end
function sys.timerLoopStart(fn, ms) timers[#timers + 1] = { fn = fn, ms = ms } end
function sys.timerStart(fn, ms) return 0 end
function sys.subscribe() end
function sys.publish() end
function sys.run() end
package.loaded["sys"] = sys
package.loaded["sysplus"] = true

log = {}
local function fmt_args(...)
    local n = select("#", ...)
    local out = {}
    for i = 1, n do out[i] = tostring(select(i, ...)) end
    return table.concat(out, " ")
end
log.info = function(...) logs[#logs + 1] = fmt_args(...) end
log.warn = log.info
log.error = log.info
log.debug = log.info

-- Mock 底层硬件/LuatOS 库
local mock = {
    kv = {},
    wdt_inited = nil,
    wdt_feeds = 0,
    reboots = 0,
    flymode_calls = {},
    ip = "10.0.0.2",
    http_code = 200,
    http_body = '{"code":0}',
    posted = nil,
    mem_total = 4096 * 1024,
    mem_used = 150 * 1024,
    mem_after_gc_used = nil,
    gc_calls = 0,
    pm_reason = { 0, 1, 2 },
    errdump_cfg = nil,
    errdump_sys = nil,
    errdump_usr = nil,
    errdump_records = {},
    errdump_cleared = { sys = 0, usr = 0 },
    now_unix = 1798000000,
}

local real_os = os
os = setmetatable({
    time = function() return mock.now_unix end,
    getenv = function(k)
        local ok, v = pcall(function() return real_os.getenv and real_os.getenv(k) end)
        return ok and v or nil
    end,
    exit = function(code)
        if real_os and real_os.exit then pcall(real_os.exit, code) end
        if code and code ~= 0 then error("TEST_EXIT_" .. tostring(code)) end
    end,
}, { __index = real_os })

local real_collectgarbage = collectgarbage
collectgarbage = function(opt)
    if opt == "collect" then
        mock.gc_calls = mock.gc_calls + 1
        if mock.mem_after_gc_used ~= nil then
            mock.mem_used = mock.mem_after_gc_used
        end
    end
    return real_collectgarbage(opt)
end

wdt = {
    init = function(ms) mock.wdt_inited = ms; return true end,
    feed = function() mock.wdt_feeds = mock.wdt_feeds + 1 end,
}

fskv = {
    init = function() return true end,
    get = function(k) return mock.kv[k] end,
    set = function(k, v) mock.kv[k] = v; return true end,
    del = function(k) mock.kv[k] = nil; return true end,
}

pm = {
    GPS = 1,
    power = function() end,
    lastReson = function() return mock.pm_reason[1], mock.pm_reason[2], mock.pm_reason[3] end,
}

mobile = {
    imei = function() return "864317082433163" end,
    flymode = function(idx, en)
        mock.flymode_calls[#mock.flymode_calls + 1] = en
    end,
}

socket = {
    localIP = function() return mock.ip end,
    sntp = function() end,
}

rtos = {
    meminfo = function() return mock.mem_total, mock.mem_used, mock.mem_used end,
    reboot = function() mock.reboots = mock.reboots + 1 end,
}

adc = {
    CH_VBAT = 5,
    open = function() end,
    close = function() end,
    get = function() return 4020 end,
}

libgnss = {
    isFix = function() return true end,
    getRmc = function() return nil end,
    getGga = function() return nil end,
    clear = function() end,
    rtcAuto = function() end,
    bind = function() end,
}

zbuff = {
    create = function(sz)
        local b = { data = "", raw_empty = string.rep("\0", sz or 4096) }
        function b:used() return #self.data end
        function b:toStr(off, len)
            if off and len then return self.data:sub(off + 1, off + len) end
            -- 模拟实机 V2056: 无参 toStr() 在 used==0 时返回整块 NUL 缓冲区
            return (#self.data > 0) and self.data or self.raw_empty
        end
        return b
    end,
}

errDump = {
    TYPE_SYS = 0,
    TYPE_USR = 1,
    config = function(en, period) mock.errdump_cfg = { en = en, period = period } end,
    record = function(s) mock.errdump_records[#mock.errdump_records + 1] = s end,
    dump = function(buf, typ, is_del)
        if is_del then
            if typ == 0 then mock.errdump_sys = nil; mock.errdump_cleared.sys = mock.errdump_cleared.sys + 1 end
            if typ == 1 then mock.errdump_usr = nil; mock.errdump_cleared.usr = mock.errdump_cleared.usr + 1 end
            return true
        end
        local src = (typ == 0) and mock.errdump_sys or mock.errdump_usr
        if src and #src > 0 then
            if buf then buf.data = src end
            return true
        end
        -- 模拟 Air780EGG V2056 实机行为: 无异常日志时返回 false 且 buf:used()==0
        return false
    end,
}

json = {
    encode = function(t) mock.posted = t; return "{}" end,
    decode = function(s)
        if s == '{"code":0}' then return { code = 0 } end
        return { code = 500 }
    end,
}

http = {
    request = function()
        return { wait = function() return mock.http_code, {}, mock.http_body end }
    end,
}

dofile(main_path)

-- 递归在所有 task 的 upvalue 中查找内部函数或状态变量
local function find_upvalue_recursive(fn, target, visited)
    visited = visited or {}
    if type(fn) ~= "function" or visited[fn] then return nil end
    visited[fn] = true
    for i = 1, 255 do
        local n, v = debug.getupvalue(fn, i)
        if not n then break end
        if n == target then return fn, i, v end
        if type(v) == "function" then
            local f2, i2, v2 = find_upvalue_recursive(v, target, visited)
            if f2 then return f2, i2, v2 end
        end
    end
    return nil
end

local function find_fn(name)
    for _, t in ipairs(tasks) do
        local _, _, v = find_upvalue_recursive(t, name)
        if type(v) == "function" then return v end
    end
    error("function not found: " .. name)
end

local function get_var(name)
    for _, t in ipairs(tasks) do
        local _, _, v = find_upvalue_recursive(t, name)
        if v ~= nil then return v end
    end
    return nil
end

local function set_var(name, val)
    for _, t in ipairs(tasks) do
        local fn, idx = find_upvalue_recursive(t, name)
        if fn then
            debug.setupvalue(fn, idx, val)
            return
        end
    end
    error("var not found: " .. name)
end

local diag_boot_init = find_fn("diag_boot_init")
local wdt_start = find_fn("wdt_start")
local do_heartbeat = find_fn("do_heartbeat")
local handle_run_comm_result = find_fn("handle_run_comm_result")
local handle_park_comm_result = find_fn("handle_park_comm_result")
local check_memory_health = find_fn("check_memory_health")
local mark_comm_ok = find_fn("mark_comm_ok")

local failed = 0
local function check(cond, msg)
    if cond then
        print("PASS " .. msg)
    else
        failed = failed + 1
        print("FAIL " .. msg)
    end
end

local function reset_state()
    mock.reboots = 0
    mock.flymode_calls = {}
    mock.ip = "10.0.0.2"
    mock.http_code = 200
    mock.http_body = '{"code":0}'
    mock.posted = nil
    mock.mem_total = 4096 * 1024
    mock.mem_used = 150 * 1024
    mock.mem_after_gc_used = nil
    mock.gc_calls = 0
    mock.errdump_sys = nil
    mock.errdump_usr = nil
    mock.errdump_records = {}
    mock.errdump_cleared = { sys = 0, usr = 0 }
    mock.now_unix = 1798000000
    set_var("cache_cnt", 0)
    set_var("comm_fail_cnt", 0)
    set_var("comm_fail_sec", 0)
    set_var("park_net_fail_cnt", 0)
    set_var("low_mem_strikes", 0)
    set_var("heal_streak", 0)
    set_var("last_boot_was_park_heal", false)
    set_var("last_park_reboot_unix", 0)
    set_var("fskv_ready", true)
    logs = {}
end

-- ============ 场景 1: L1 看门狗(含 Air780EGG 实机 wdt.init 返回 false 时仍定时喂狗) ============
wdt.init = function(ms) mock.wdt_inited = ms; return false end
timers = {}
mock.wdt_feeds = 0
wdt_start()
check(mock.wdt_inited == 9000, "L1 WDT: 尝试 wdt.init(9000)")
local wdt_timer
for _, tm in ipairs(timers) do
    if tm.ms == 3000 then wdt_timer = tm.fn end
end
check(wdt_timer ~= nil, "L1 WDT: 即使 wdt.init 返回 false(EC718底层自动启用), 仍注册 3000ms 喂狗定时器")
if wdt_timer then wdt_timer() end
check(mock.wdt_feeds == 1, "L1 WDT: 喂狗回调正常执行")

-- ============ 场景 2: L6 开机诊断与 fskv 消费 heal_reason ============
mock.kv = { boots = 3, heal_cnt = 1, heal_streak = 1, heal_reason = "net_run" }
diag_boot_init()
check(mock.errdump_cfg and mock.errdump_cfg.en == true and mock.errdump_cfg.period == 0,
    "L6 errDump: 已配置本地落盘并关闭合宙云自动上报(period=0)")
check(mock.kv.boots == 4 and get_var("boot_count") == 4, "L6 boot_count 持久化递增至 4")
check(get_var("boot_rst") == "heal:net_run|pm:0,1,2", "L6 boot_rst 正确拼接自愈原因与 pm.lastReson")
check(mock.kv.heal_reason == nil, "L6 heal_reason 消费后已清除，防下次断电误报")

-- 下一次普通开机(无 heal_reason)
diag_boot_init()
check(get_var("boot_rst") == "pm:0,1,2", "L6 普通开机不残留上次 heal_reason")

-- ============ 场景 3: L2 + L3 行驶期无缓存分级恢复(10min软复位 -> 25min硬重启) ============
reset_state()
mock.http_code = -4   -- 模拟连不上服务器
handle_run_comm_result(false, 300)   -- 5 min
check(#mock.flymode_calls == 0 and mock.reboots == 0, "行驶无缓存 5min: 不软复位也不重启")
handle_run_comm_result(false, 300)   -- 10 min -> 第 1 次软复位
check(#mock.flymode_calls == 2 and mock.flymode_calls[1] == true and mock.flymode_calls[2] == false,
    "行驶无缓存 10min: 执行飞行模式软复位(true->false)")
check(mock.reboots == 0, "行驶无缓存 10min: 仅软复位不硬重启")
handle_run_comm_result(false, 300)   -- 15 min
handle_run_comm_result(false, 300)   -- 20 min -> 第 2 次软复位
check(#mock.flymode_calls == 4 and mock.reboots == 0, "行驶无缓存 20min: 第 2 次软复位，尚未硬重启")
handle_run_comm_result(false, 300)   -- 25 min -> 触发硬重启
check(mock.reboots == 1, "行驶无缓存 25min: 触发硬重启")
check(mock.kv.heal_reason == "net_run", "行驶无缓存硬重启: fskv 记录 heal_reason=net_run")
check(#mock.errdump_records >= 1, "行驶无缓存硬重启: 已调用 errDump.record 留痕")

-- ============ 场景 4: L3 行驶期有缓存保护(>10条延后至 120min) ============
reset_state()
set_var("cache_cnt", 25)
mock.http_code = -4
for i = 1, 23 do
    handle_run_comm_result(false, 300)   -- 累计 115 分钟
end
check(mock.reboots == 0, "行驶有缓存(25条) 115min: 只软复位，绝不硬重启清空缓存")
check(#mock.flymode_calls >= 20, "行驶有缓存: 期间持续周期性软复位尝试恢复")
handle_run_comm_result(false, 300)       -- 第 24 次 = 120 分钟
check(mock.reboots == 1 and mock.kv.heal_reason == "net_cache",
    "行驶有缓存 120min: 达长延后上限才硬重启(net_cache)")

-- ============ 场景 5: 任意通信成功立即清零失联与连续自愈计数 ============
reset_state()
set_var("comm_fail_cnt", 3)
set_var("comm_fail_sec", 900)
set_var("park_net_fail_cnt", 2)
set_var("heal_streak", 2)
mock.kv.heal_streak = 2
mark_comm_ok("upload")
check(get_var("comm_fail_cnt") == 0 and get_var("comm_fail_sec") == 0, "通信恢复: 清零行驶失联计数与时长")
check(get_var("park_net_fail_cnt") == 0, "通信恢复: 清零停车失联窗口计数")
check(get_var("heal_streak") == 0 and mock.kv.heal_streak == 0, "通信恢复: 清零 heal_streak 并同步 fskv")

-- ============ 场景 6: L4 停车期兜底 + 24h冷却 + 无RTC退避防地库风暴 ============
reset_state()
handle_park_comm_result(false)
handle_park_comm_result(false)
check(mock.reboots == 0, "停车期前 2 个窗口(8h)失败: 不重启")
handle_park_comm_result(false)   -- 第 3 个窗口(12h)
check(mock.reboots == 1 and mock.kv.heal_reason == "net_park", "停车期第 3 个窗口(12h)失败: 触发 net_park 重启")

-- 24 小时冷却期内(仅过 4 小时)再连续失败 3 次，不能再次重启
mock.reboots = 0
set_var("park_net_fail_cnt", 0)
set_var("heal_streak", 0)
set_var("last_boot_was_park_heal", false)
mock.now_unix = mock.now_unix + 4 * 3600
for _ = 1, 6 do handle_park_comm_result(false) end
check(mock.reboots == 0, "停车期 24h 冷却期内: 即使连续 6 窗口失败也不重启")

-- 无 RTC (os.time 很小) 但上次即为停车自愈重启且未连网 -> 自动退避至 6 窗口(24h)
reset_state()
mock.now_unix = 1000
set_var("last_boot_was_park_heal", true)
set_var("heal_streak", 1)
for _ = 1, 5 do handle_park_comm_result(false) end
check(mock.reboots == 0, "无 RTC 且连续停车自愈: 前 5 窗口(20h)严格退避不重启")
handle_park_comm_result(false)   -- 第 6 窗口(24h)
check(mock.reboots == 1, "无 RTC 退避至第 6 窗口(24h): 允许重启兜底")

-- ============ 场景 7: L5 内存水位自愈(先GC恢复 vs 连续2次低内存重启) ============
reset_state()
mock.mem_total = 4096 * 1024
mock.mem_used = 3700 * 1024      -- free = 396 KB < 512 KB
mock.mem_after_gc_used = 1024 * 1024  -- GC 后恢复到 free = 3072 KB
check_memory_health()
check(mock.gc_calls == 1 and mock.reboots == 0 and get_var("low_mem_strikes") == 0,
    "L5 内存: 低于 512KB 时先 GC，GC 救回则清零 strikes 不重启")

-- GC 无法救回: 第 1 次不重启，第 2 次确认重启
mock.mem_used = 3700 * 1024
mock.mem_after_gc_used = 3700 * 1024
check_memory_health()
check(mock.reboots == 0 and get_var("low_mem_strikes") == 1, "L5 内存: GC 后仍低第 1 次仅告警不重启")
check_memory_health()
check(mock.reboots == 1 and mock.kv.heal_reason == "low_mem", "L5 内存: 连续 2 次 GC 后仍低触发 low_mem 重启")

-- ============ 场景 8: L6 errDump 空缓冲不误报 + 有数据时仅在 200+code=0 清空 ============
reset_state()
-- 8a: V2056 实机无异常(dump 返回 false 且 used==0), 绝不能把全 NUL 缓冲当异常上报
mock.errdump_sys = nil
mock.errdump_usr = nil
local ok0 = do_heartbeat()
check(ok0 == true and mock.posted and mock.posted.err == nil,
    "L6 errDump 空缓冲: dump=false 且 used=0 时不上报 NUL 假异常")
check(mock.errdump_cleared.sys == 0 and mock.errdump_cleared.usr == 0,
    "L6 errDump 空缓冲: 无数据时不调用清空")

-- 8b: 存在真实异常日志时，失败不删，200+code=0 才删
mock.errdump_sys = "panic: test stacktrace"
mock.http_code = 500
local ok1 = do_heartbeat()
check(ok1 == false, "L6 errDump: HTTP 500 时 do_heartbeat 返回 false")
check(mock.posted and mock.posted.err and mock.posted.err:find("panic: test stacktrace", 1, true) ~= nil,
    "L6 errDump: 心跳携带 errDump 内容")
check(mock.errdump_cleared.sys == 0 and mock.errdump_sys ~= nil,
    "L6 errDump: 上传失败时绝不清空本地日志")

mock.http_code = 200
mock.http_body = '{"code":0}'
local ok2 = do_heartbeat()
check(ok2 == true, "L6 errDump: HTTP 200+code=0 时 do_heartbeat 返回 true")
check(mock.errdump_cleared.sys == 1 and mock.errdump_sys == nil,
    "L6 errDump: 确认服务器接收成功后自动清空本地日志")

mock.posted = nil
do_heartbeat()
check(mock.posted and mock.posted.err == nil, "L6 errDump: 清空后下次心跳不再携带 err 字段")

os = real_os
collectgarbage = real_collectgarbage

if failed > 0 then
    print(string.format("SELF_HEAL_TEST_FAILED: %d checks", failed))
    os.exit(1)
else
    print("SELF_HEAL_TEST_ALL_PASS")
end
