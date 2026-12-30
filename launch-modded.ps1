# Trafficity Optifine Mod - launch modded game (auto-detect Steam + game folder).

param(
    [string]$GameDir = "",
    [switch]$ForceInstall,
    [switch]$NoLaunch,
    [switch]$NoPause
)

$ErrorActionPreference = "Stop"
$Workspace = $PSScriptRoot
. (Join-Path $Workspace "launcher\TrafficityLocator.ps1")

Write-Host "== Trafficity Optifine Mod - 优化版启动 ==" -ForegroundColor Cyan

# 1. Auto-detect Steam & game folder (works on any drive/library).
$steamPath = Get-SteamInstallPath
$gameDirResolved = Find-TrafficityGameDir -GameDir $GameDir -SteamPath $steamPath -Workspace $Workspace
if (-not $gameDirResolved) {
    Write-Host "未能在 Steam 库中找到 Trafficity（AppID 5185750）。" -ForegroundColor Red
    Write-Host "若游戏装在非默认目录，可手动指定：" -ForegroundColor Yellow
    Write-Host '  powershell -ExecutionPolicy Bypass -File launch-modded.ps1 -GameDir "你的路径\Trafficity"'
    if (-not $NoPause) { Read-Host "按回车关闭" }
    exit 1
}
$steamExe = Get-SteamExePath $steamPath
Set-Content (Join-Path $Workspace ".trafficity-path.txt") -Value $gameDirResolved -Encoding ASCII -NoNewline
Write-Host "Steam 目录 : $steamPath" -ForegroundColor DarkGray
Write-Host "游戏目录   : $gameDirResolved" -ForegroundColor Green
Write-Host "Steam 程序 : $steamExe" -ForegroundColor DarkGray

# 2. Never touch files while the game is running.
if (Get-Process -Name "Trafficity" -ErrorAction SilentlyContinue) {
    Write-Host "检测到游戏正在运行，请关闭游戏后再启动优化版（正在运行的这局不受影响）。" -ForegroundColor Yellow
    if (-not $NoPause) { Read-Host "按回车退出" }
    exit 1
}

# 3. Install / sync external mod files + build modded asar when needed.
$resDir = Join-Path $gameDirResolved "resources"
$orig = Join-Path $resDir "app.asar.original"
$modded = Join-Path $resDir "app.asar.modded"
$active = Join-Path $resDir "app.asar"

try {
    Install-TrafficityMod -GameDir $gameDirResolved -Workspace $Workspace -Force:$ForceInstall
} catch {
    Write-Host ("安装/构建失败：" + $_.Exception.Message) -ForegroundColor Red
    if (-not $NoPause) { Read-Host "按回车退出" }
    exit 1
}

if ($NoLaunch) {
    Write-Host "已完成配置（-NoLaunch 指定不启动游戏）。" -ForegroundColor Green
    exit 0
}

# 4. Switch active asar to modded and launch via Steam.
try {
    if (-not (Test-Path $orig)) { Copy-Item $active $orig -Force }
    Copy-Item $modded $active -Force
    Write-Host "已切换到优化版 asar，正在通过 Steam 启动游戏..." -ForegroundColor Cyan

    $seen = $false
    try {
        Start-Process -FilePath $steamExe -ArgumentList "-applaunch", "5185750"
        $deadline = (Get-Date).AddSeconds(120)
        while ((Get-Date) -lt $deadline) {
            if (Get-Process -Name "Trafficity" -ErrorAction SilentlyContinue) { $seen = $true; break }
            Start-Sleep -Seconds 2
        }
        if ($seen) {
            Write-Host "游戏已启动。本窗口可最小化，关闭游戏后会自动还原原版。" -ForegroundColor Green
            while (Get-Process -Name "Trafficity" -ErrorAction SilentlyContinue) {
                Start-Sleep -Seconds 3
            }
        } else {
            Write-Host "120 秒内未检测到游戏进程（请检查 Steam 是否已登录并在线）。" -ForegroundColor Yellow
        }
    } finally {
        # Always restore vanilla asar so direct Steam launch stays vanilla.
        try {
            Copy-Item $orig $active -Force
            Write-Host "已还原原版（直接从 Steam 启动游戏 = 无模组原版）。" -ForegroundColor Green
        } catch {
            Write-Host "还原原版失败，可运行 launcher\RestoreVanilla.ps1 或验证游戏文件完整性。" -ForegroundColor Yellow
        }
    }
} catch {
    Write-Host ("启动失败：" + $_.Exception.Message) -ForegroundColor Red
}

if (-not $NoPause) { Read-Host "按回车关闭窗口" }
