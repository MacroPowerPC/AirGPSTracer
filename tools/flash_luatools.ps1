<#
.SYNOPSIS
    通过 Windows UI Automation + Win32 API 安全驱动 LuaTools「仅下载脚本」烧录 Air780EGG。
.DESCRIPTION
    执行四重前置安全检查（LuaTools 项目名、Air780EGG 串口、清除fs/清除kv 均未勾选、源码 MD5 一致），
    默认可通过 -DryRun 仅检查不点击；正式执行时发送 Win32 BM_CLICK 点击「仅下载脚本」并跟踪日志验收。
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File tools/flash_luatools.ps1 -DryRun
    powershell -ExecutionPolicy Bypass -File tools/flash_luatools.ps1 -Sync -WaitSeconds 90
#>
[CmdletBinding()]
param(
    [switch]$DryRun,
    [switch]$Sync,
    [string]$SourceMain = "D:\MyProjects\AirGPSTracer\code\main.lua",
    [string]$WorkMain   = "C:\Tools\LuaTools\project\air780egg-gps-logger\main.lua",
    [string]$ProjectName = "air780egg-gps-logger",
    [string]$LogDir     = "C:\Tools\LuaTools\log",
    [int]$WaitSeconds   = 90
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes

if (-not ("AirGpsWin32" -as [type])) {
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;

public static class AirGpsWin32 {
    public const uint BM_GETCHECK = 0x00F0;
    public const uint BM_CLICK    = 0x00F5;
    public const int  SW_RESTORE  = 9;

    [DllImport("user32.dll", CharSet = CharSet.Auto)]
    public static extern IntPtr SendMessage(IntPtr hWnd, uint Msg, IntPtr wParam, IntPtr lParam);

    [DllImport("user32.dll", CharSet = CharSet.Auto)]
    public static extern bool PostMessage(IntPtr hWnd, uint Msg, IntPtr wParam, IntPtr lParam);

    [DllImport("user32.dll")]
    public static extern bool IsIconic(IntPtr hWnd);

    [DllImport("user32.dll")]
    public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);

    [DllImport("user32.dll")]
    public static extern bool SetForegroundWindow(IntPtr hWnd);
}
"@
}

function Fail([string]$msg) {
    Write-Error "[ABORT] $msg"
    exit 1
}

function Get-LuaVersion([string]$path) {
    $line = Select-String -Path $path -Pattern '^\s*VERSION\s*=\s*"([^"]+)"' | Select-Object -First 1
    if (-not $line) { return "unknown" }
    return $line.Matches[0].Groups[1].Value
}

Write-Host "=== 1. 检查源码与版本号 ==="
if (-not (Test-Path $SourceMain)) { Fail "找不到主源码: $SourceMain" }
if (-not (Test-Path $WorkMain))   { Fail "找不到 LuaTools 工作副本: $WorkMain" }

$srcVer = Get-LuaVersion $SourceMain
$srcHash = (Get-FileHash -Algorithm MD5 $SourceMain).Hash
$workHash = (Get-FileHash -Algorithm MD5 $WorkMain).Hash

if ($Sync -and ($srcHash -ne $workHash)) {
    Copy-Item -Path $SourceMain -Destination $WorkMain -Force
    $workHash = (Get-FileHash -Algorithm MD5 $WorkMain).Hash
    Write-Host "[SYNC] 已同步 code/main.lua -> LuaTools 工作副本"
}

Write-Host "  源码版本: $srcVer"
Write-Host "  主源码 MD5:   $srcHash"
Write-Host "  工作副本 MD5: $workHash"
if ($srcHash -ne $workHash) {
    Fail "主源码与 LuaTools 工作副本 MD5 不一致，请加 -Sync 同步后再烧录。"
}

Write-Host "=== 2. 检查 Air780EGG USB 串口 ==="
$ports = @(Get-PnpDevice -Class Ports -Status OK -ErrorAction SilentlyContinue | Where-Object {
    $_.InstanceId -match "VID_19D1&PID_0001"
})
if ($ports.Count -eq 0) {
    Fail "未检测到 Air780EGG USB 串口 (VID_19D1&PID_0001)。"
}
foreach ($pt in $ports) {
    Write-Host "  在线串口: $($pt.FriendlyName) [$($pt.InstanceId)]"
}

Write-Host "=== 3. 检查 LuaTools 进程、项目名与按钮状态 ==="
$procs = @(Get-Process -Name "Luatools_v3" -ErrorAction SilentlyContinue)
if ($procs.Count -eq 0) {
    Fail "未找到运行中的 Luatools_v3 进程，请先打开 LuaTools。"
}
$pids = @($procs | ForEach-Object { $_.Id })
$uiRoot = [System.Windows.Automation.AutomationElement]::RootElement
$topWindows = $uiRoot.FindAll(
    [System.Windows.Automation.TreeScope]::Children,
    [System.Windows.Automation.Condition]::TrueCondition
)
$root = $null
foreach ($w in $topWindows) {
    if ($pids -contains $w.Current.ProcessId -and $w.Current.Name -like "*$ProjectName*") {
        $root = $w
        break
    }
}
if (-not $root) {
    Fail "未找到当前项目为 $ProjectName 的 Luatools_v3 主窗口，拒绝操作。"
}
Write-Host "  窗口标题: $($root.Current.Name)"
$hwnd = [IntPtr]$root.Current.NativeWindowHandle
$all = $root.FindAll(
    [System.Windows.Automation.TreeScope]::Descendants,
    [System.Windows.Automation.Condition]::TrueCondition
)

# 使用 Unicode 码点避免 Windows PowerShell 5.1 编码歧义
$nameDownload = -join [char[]]@(0x4EC5, 0x4E0B, 0x8F7D, 0x811A, 0x672C) # 仅下载脚本
$nameClearFs  = -join [char[]]@(0x6E05, 0x9664, 0x0066, 0x0073)         # 清除fs
$nameClearKv  = -join [char[]]@(0x6E05, 0x9664, 0x006B, 0x0076)         # 清除kv

$btnDownload = $null
$chkClearFs  = $null
$chkClearKv  = $null

foreach ($el in $all) {
    $n = $el.Current.Name
    if ($n -eq $nameDownload -and $el.Current.ClassName -eq "Button") { $btnDownload = $el }
    elseif ($n -eq $nameClearFs -and $el.Current.ClassName -eq "Button") { $chkClearFs = $el }
    elseif ($n -eq $nameClearKv -and $el.Current.ClassName -eq "Button") { $chkClearKv = $el }
}

if (-not $btnDownload) { Fail "未在 LuaTools 界面中找到「仅下载脚本」按钮。" }
if (-not $chkClearFs)  { Fail "未在 LuaTools 界面中找到「清除fs」复选框。" }
if (-not $chkClearKv)  { Fail "未在 LuaTools 界面中找到「清除kv」复选框。" }

$hwndDownload = [IntPtr]$btnDownload.Current.NativeWindowHandle
$hwndClearFs  = [IntPtr]$chkClearFs.Current.NativeWindowHandle
$hwndClearKv  = [IntPtr]$chkClearKv.Current.NativeWindowHandle

$fsChecked = [AirGpsWin32]::SendMessage($hwndClearFs, [AirGpsWin32]::BM_GETCHECK, [IntPtr]::Zero, [IntPtr]::Zero).ToInt32()
$kvChecked = [AirGpsWin32]::SendMessage($hwndClearKv, [AirGpsWin32]::BM_GETCHECK, [IntPtr]::Zero, [IntPtr]::Zero).ToInt32()
$isIconic  = [AirGpsWin32]::IsIconic($hwnd)

Write-Host "  仅下载脚本: Hwnd=$hwndDownload Enabled=$($btnDownload.Current.IsEnabled) Minimized=$isIconic"
Write-Host "  清除fs 状态: $fsChecked (0=未勾选)"
Write-Host "  清除kv 状态: $kvChecked (0=未勾选)"

if (-not $btnDownload.Current.IsEnabled) {
    Fail "「仅下载脚本」按钮当前不可用(可能正在下载或未就绪)。"
}
if ($fsChecked -ne 0) { Fail "「清除fs」处于勾选状态($fsChecked)，按规范拒绝烧录。" }
if ($kvChecked -ne 0) { Fail "「清除kv」处于勾选状态($kvChecked)，按规范拒绝烧录。" }

if ($DryRun) {
    Write-Host "=== DRY-RUN PASS: 四重安全前置检查全部通过，未触发实际烧录 ==="
    exit 0
}

Write-Host "=== 4. 触发「仅下载脚本」并跟踪日志 ==="
$todayToolLog = Join-Path $LogDir ("tools_" + (Get-Date -Format "yyyyMMdd") + ".txt")
$toolOffset = if (Test-Path $todayToolLog) { (Get-Item $todayToolLog).Length } else { 0 }
$latestTraceBefore = Get-ChildItem $LogDir -Filter "trace_*.txt" -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
$traceOffset = if ($latestTraceBefore) { $latestTraceBefore.Length } else { 0 }
$traceNameBefore = if ($latestTraceBefore) { $latestTraceBefore.FullName } else { "" }

if ($isIconic) {
    [AirGpsWin32]::ShowWindow($hwnd, [AirGpsWin32]::SW_RESTORE) | Out-Null
    Start-Sleep -Milliseconds 300
}

$posted = [AirGpsWin32]::PostMessage($hwndDownload, [AirGpsWin32]::BM_CLICK, [IntPtr]::Zero, [IntPtr]::Zero)
if (-not $posted) { Fail "向「仅下载脚本」发送 BM_CLICK 失败。" }
Write-Host "  已发送 BM_CLICK 到「仅下载脚本」，等待烧录与重启日志(最长 ${WaitSeconds}s)..."

$burnOk = $false
$bootOk = $false
$deadline = (Get-Date).AddSeconds($WaitSeconds)

while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 2

    if (-not $burnOk -and (Test-Path $todayToolLog)) {
        $len = (Get-Item $todayToolLog).Length
        if ($len -gt $toolOffset) {
            $fs = [System.IO.File]::Open($todayToolLog, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
            try {
                $fs.Seek($toolOffset, [System.IO.SeekOrigin]::Begin) | Out-Null
                $sr = New-Object System.IO.StreamReader($fs)
                $delta = $sr.ReadToEnd()
                $toolOffset = $fs.Position
            } finally { $fs.Close() }
            foreach ($ln in ($delta -split "`r?`n")) {
                if ($ln -match "Burn OK|100%|download.*ok|fail|error" -or $ln -match [char]0x4E0B + [char]0x8F7D + [char]0x6210 + [char]0x529F) {
                    Write-Host "  [tools] $ln"
                }
                if ($ln -match "Burn OK" -or $ln -match ([char]0x4E0B + [char]0x8F7D + [char]0x6210 + [char]0x529F)) {
                    $burnOk = $true
                }
            }
        }
    }

    $curTrace = Get-ChildItem $LogDir -Filter "trace_*.txt" -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($curTrace) {
        if ($curTrace.FullName -ne $traceNameBefore) {
            $traceNameBefore = $curTrace.FullName
            $traceOffset = 0
        }
        if ($curTrace.Length -gt $traceOffset) {
            $fs = [System.IO.File]::Open($curTrace.FullName, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
            try {
                $fs.Seek($traceOffset, [System.IO.SeekOrigin]::Begin) | Out-Null
                $sr = New-Object System.IO.StreamReader($fs)
                $delta = $sr.ReadToEnd()
                $traceOffset = $fs.Position
            } finally { $fs.Close() }
            foreach ($ln in ($delta -split "`r?`n")) {
                if ($ln -match "I/user\.(boot|diag|wdt|beat|gnss|net)|W/user\.|E/main") {
                    Write-Host "  [trace] $ln"
                }
                if ($ln -match "boot version $([regex]::Escape($srcVer))") {
                    $bootOk = $true
                }
            }
        }
    }

    if ($burnOk -and $bootOk) {
        Write-Host "=== FLASH_AND_BOOT_OK: 已确认烧录成功且设备启动版本为 $srcVer ==="
        exit 0
    }
}

Write-Host "=== 等待超时 (burnOk=$burnOk, bootOk=$bootOk)，请检查 LuaTools 窗口与日志 ==="
if ($bootOk) { exit 0 }
exit 2
