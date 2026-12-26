-- 停车省电逻辑回归测试（不连接硬件）
-- 用法: 用任意 Lua 5.4+ 解释器运行: lua tests/parking_logic_test.lua
-- 也可以通过环境变量 MAIN_LUA 指向待测 main.lua，默认 ../code/main.lua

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

local gnss_state = {
    fix = true,
    rmc = nil,
    gga = { altitude = 10, satellites_tracked = 10 },
}
libgnss = {
    isFix = function() return gnss_state.fix end,
    getRmc = function() return gnss_state.rmc end,
    getGga = function() return gnss_state.gga end,
    clear = function() end,
    rtcAuto = function() end,
    bind = function() end,
}

dofile(main_path)

local do_record
for _, t in ipairs(tasks) do
    for i = 1, 255 do
        local n, v = debug.getupvalue(t, i)
        if not n then break end
        if n == "do_record" then do_record = v end
    end
end
assert(do_record, "do_record not found in task upvalues")

local function get_up(fn, name)
    for i = 1, 255 do
        local n, v = debug.getupvalue(fn, i)
        if not n then break end
        if n == name then return i, v end
    end
    error("upvalue not found: " .. name)
end

local function get_state(name)
    local _, v = get_up(do_record, name)
    return v
end

local function set_state(name, value)
    local i = get_up(do_record, name)
    debug.setupvalue(do_record, i, value)
end

local LOG_LAT = 31.16
local LOG_LON = 121.51
local function point(dx, dy)
    local dy_deg = dy / 111320
    local dx_deg = dx / (111320 * math.cos(math.rad(LOG_LAT)))
    return { lat = LOG_LAT + dy_deg, lng = LOG_LON + dx_deg }
end

local function set_rmc(p, speed)
    gnss_state.rmc = {
        lat = p.lat, lng = p.lng, speed = speed or 0, valid = true,
        year = 2026, month = 12, day = 22, hour = 1, min = 0, sec = 0,
    }
end

local function reset_park_state()
    gnss_state.fix = true
    set_state("gnss_on", true)
    set_state("park_anchor_lat", nil)
    set_state("park_anchor_lon", nil)
    set_state("park_still_sec", 0)
    set_state("park_move_strikes", 0)
    set_state("nofix_sec", 0)
    set_state("boot_recorded", true)   -- 跳过 boot_marker，不影响停车逻辑
    logs = {}
end

local function count_logs(pattern)
    local n = 0
    for _, line in ipairs(logs) do
        if line:find(pattern, 1, true) then n = n + 1 end
    end
    return n
end

local failed = 0
local function check(cond, msg)
    if cond then
        print("PASS " .. msg)
    else
        failed = failed + 1
        print("FAIL " .. msg)
    end
end

-- ============ 场景 1: 静止漂移 < 100m + rmc.speed 大量 >=1kn 毛刺，应在 15 个采样后休眠 ============
reset_park_state()
local drift = { {0,0},{28,18},{-22,26},{35,-12},{-30,-22},{18,33} }
local speeds = { 1.8, 0.2, 1.4, 0.0, 2.1 }
for i = 1, 15 do
    local p = point(drift[(i - 1) % #drift + 1][1], drift[(i - 1) % #drift + 1][2])
    set_rmc(p, speeds[(i - 1) % #speeds + 1])
    do_record()
end
check(get_state("gnss_on") == false, "静止+速度毛刺: 15 次采样后 gnss_on=false")
check(count_logs("parked, sleep") == 1, "静止+速度毛刺: 只触发一次 parked sleep")
check(count_logs("still=900s") == 1, "休眠日志: 正确打印 still=900s 而非 0s")
check(get_state("park_still_sec") == 0, "休眠后 park_still_sec 归零")

-- ============ 场景 2: 休眠后被 G-Sensor 唤醒（锚点已清空），再次静止仍应休眠 ============
-- 注意: 场景 1 已休眠，gnss_power_off 已清空锚点；这里模拟 gnss_power_on 把 gnss_on 打开
logs = {}
set_state("gnss_on", true)
for i = 1, 15 do
    local p = point(drift[(i - 1) % #drift + 1][1], drift[(i - 1) % #drift + 1][2])
    set_rmc(p, speeds[(i - 1) % #speeds + 1])
    do_record()
end
check(get_state("gnss_on") == false, "唤醒后再次静止: 15 次采样后再次休眠（锚点已重建）")
check(count_logs("parked, sleep") == 1, "唤醒后再次静止: 触发 parked sleep")

-- ============ 场景 3: 单次 150m 跳点不应清零静止计时；连续第 2 次越界才重置 ============
reset_park_state()
for i = 1, 10 do
    set_rmc(point(drift[(i - 1) % #drift + 1][1], drift[(i - 1) % #drift + 1][2]), 0.1)
    do_record()
end
check(get_state("park_still_sec") == 600, "单次跳点前: 10 次采样累计 600s")
set_rmc(point(150, 0), 0.1)   -- 一次大跳点(>100m)，随后回到原地
do_record()
check(get_state("gnss_on") == true, "单次跳点: 不误休眠")
check(get_state("park_still_sec") == 600, "单次跳点: 不累计静止时长、也不清零")
check(count_logs("anchor reset") == 0, "单次跳点: 不重置锚点")
set_rmc(point(0, 0), 0.1)
do_record()
check(get_state("park_still_sec") == 660, "回到原地后: 继续累计到 660s")
for i = 1, 4 do
    set_rmc(point(0, 0), 0.1)
    do_record()
end
check(get_state("gnss_on") == false, "单次跳点后: 后续正常在 15 分钟休眠")

-- ============ 场景 4: 连续行驶（即使速度字段一直是 0.1kn 的坏值）不能误休眠 ============
reset_park_state()
for i = 0, 40 do
    set_rmc(point(i * 150, 0), 0.1)   -- 每分钟离开锚点 150m，且 speed 是低值
    do_record()
end
check(get_state("gnss_on") == true, "连续行驶: 41 分钟未休眠")
check(count_logs("parked, sleep") == 0, "连续行驶: 无 parked sleep 日志")
check(count_logs("anchor reset") >= 10, "连续行驶: 锚点随移动重置")

-- ============ 场景 5: 心跳包含真实 bat（mV 采样去极值平均）和 ver ============
local heartbeat_fn
for _, t in ipairs(tasks) do
    for i = 1, 255 do
        local n, v = debug.getupvalue(t, i)
        if not n then break end
        if n == "do_heartbeat" then heartbeat_fn = v end
    end
end
assert(heartbeat_fn, "do_heartbeat not found in task upvalues")

local posted
json = { encode = function(t) posted = t; return "{}" end, decode = function() return { code = 0 } end }
socket = { localIP = function() return "127.0.0.1" end }
rtos = { meminfo = function() return 1000000, 150000, 200000 end }
http = { request = function() return { wait = function() return 200, {}, '{"code":0}' end } end }
adc = {
    CH_VBAT = 5,
    open = function() end, close = function() end,
    get = function() return 4110 end,
}
heartbeat_fn()
check(posted ~= nil, "心跳: 已捕获上报 payload")
check(posted and posted.bat == 4.11, "心跳: bat 来自 ADC 实测值 4110mV → 4.11V")
check(posted and posted.ver == VERSION, "心跳: ver 与 VERSION(" .. tostring(VERSION) .. ") 一致")
check(posted and posted.id ~= nil and posted.mem == 146, "心跳: 其他字段保持")

if failed > 0 then
    print(string.format("FAILED: %d checks", failed))
    os.exit(1)
else
    print("ALL PASS")
end
