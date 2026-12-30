#!/usr/bin/env pwsh
# Trafficity Optifine Mod - 双击即玩优化版（自包含，不依赖 launcher 目录）
# 用法：右键 -> 使用 PowerShell 运行；或双击同目录的 启动优化版.cmd
#
# 流程：确保已安装 -> 切 modded asar -> Steam 启动 -> 游戏退出后自动还原原版

$ErrorActionPreference = "Stop"

$GameDir   = $env:TRAFFICITY_GAME_DIR
$SteamExe  = $env:TRAFFICITY_STEAM_EXE
if (-not $GameDir)  { Write-Host "请先设置环境变量 TRAFFICITY_GAME_DIR 为 Trafficity 游戏目录" -ForegroundColor Red; Read-Host "按回车退出"; exit 1 }
if (-not $SteamExe) { Write-Host "请先设置环境变量 TRAFFICITY_STEAM_EXE 为 steam.exe 路径" -ForegroundColor Red; Read-Host "按回车退出"; exit 1 }
$AppId     = 5185750
$Workspace = $PSScriptRoot

$exe    = Join-Path $GameDir "Trafficity.exe"
$resDir = Join-Path $GameDir "resources"
$orig   = Join-Path $resDir "app.asar.original"
$modded = Join-Path $resDir "app.asar.modded"
$active = Join-Path $resDir "app.asar"

Write-Host "== Trafficity Optifine Mod - 优化版启动 ==" -ForegroundColor Cyan

# 游戏开着就提示
if (Get-Process -Name "Trafficity" -ErrorAction SilentlyContinue) {
    Write-Host "游戏已在运行，请先关闭再启动优化版。" -ForegroundColor Red
    Read-Host "按回车退出"
    exit 1
}
if (-not (Test-Path $exe))   { Write-Host "找不到游戏: $exe" -ForegroundColor Red; Read-Host "按回车退出"; exit 1 }
if (-not (Test-Path $SteamExe)) { Write-Host "找不到 Steam: $SteamExe" -ForegroundColor Red; Read-Host "按回车退出"; exit 1 }

# 未安装则自动安装（构建 modded asar + 复制 mod 文件夹）
if (-not (Test-Path $orig) -or -not (Test-Path $modded)) {
    Write-Host "首次使用，正在安装模组..."
    & (Join-Path $Workspace "launcher\InstallMod.ps1") -GameDir $GameDir -Workspace $Workspace
    if ($LASTEXITCODE -ne 0) { Write-Host "安装失败" -ForegroundColor Red; Read-Host "按回车退出"; exit 1 }
}

# 若上次崩溃残留 modded，先还原
if (Test-Path $active) {
    $ha = (Get-FileHash $active -Algorithm SHA256).Hash
    $ho = (Get-FileHash $orig -Algorithm SHA256).Hash
    if ($ha -ne $ho) {
        Copy-Item $orig $active -Force
        Write-Host "检测到残留 modded，已先还原原版"
    }
}

# 切换 + 启动
Copy-Item $modded $active -Force
Write-Host "modded 已激活，通过 Steam 启动游戏..."
Start-Process -FilePath $SteamExe -ArgumentList "-applaunch", "$AppId"

$deadline = (Get-Date).AddSeconds(90)
$seen = $false
while ((Get-Date) -lt $deadline) {
    if (Get-Process -Name "Trafficity" -ErrorAction SilentlyContinue) { $seen = $true; break }
    Start-Sleep -Seconds 2
}
if (-not $seen) {
    Write-Host "90 秒内没看到游戏进程（检查 Steam 是否登录）。" -ForegroundColor Yellow
} else {
    Write-Host "游戏已启动。关闭游戏后会自动还原原版，本窗口可最小化。"
    while (Get-Process -Name "Trafficity" -ErrorAction SilentlyContinue) {
        Start-Sleep -Seconds 3
    }
}

try { Copy-Item $orig $active -Force; Write-Host ""; Write-Host "已还原原版。下次 Steam 直接启动 = 原版。" -ForegroundColor Green }
catch { Write-Host "还原失败，请手动运行 launcher\RestoreVanilla.ps1" -ForegroundColor Yellow }

Write-Host ""
Read-Host "按回车关闭窗口"
