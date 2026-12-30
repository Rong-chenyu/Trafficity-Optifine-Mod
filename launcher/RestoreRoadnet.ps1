# Safe road-network rescue restore - NEVER overwrites an existing live save by default.
# Creates a NEW slot (e.g. Rescue_<原槽名>_HHmmss) so old and new saves both exist.
# Only with explicit -Overwrite <slotName> will it overwrite (after backing it up).

param(
    [string]$GameDir = "",
    [string]$BackupsDir = "",
    [string]$SavesDir = "",
    [string]$SnapshotPath = "",
    [string]$Overwrite = ""
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "TrafficityLocator.ps1")

if (-not $BackupsDir) {
    if (-not $GameDir) { $GameDir = Find-TrafficityGameDir -SteamPath (Get-SteamInstallPath) -Workspace (Split-Path $PSScriptRoot -Parent) }
    if (-not $GameDir) { Write-Host "Game folder not found." -ForegroundColor Red; exit 1 }
    $BackupsDir = Join-Path $GameDir "resources\mod\backups"
}
if (-not $SavesDir) { $SavesDir = Join-Path $env:APPDATA "Trafficity\saves" }
if (Get-Process -Name "Trafficity" -ErrorAction SilentlyContinue) {
    Write-Host "游戏正在运行。为避免写档冲突，请先关闭游戏再恢复路网。" -ForegroundColor Yellow
    exit 1
}

$snaps = @(Get-ChildItem $BackupsDir -Filter "roadnet_*.sav" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending)
if ($snaps.Count -eq 0) { Write-Host "没有找到任何路网快照" -ForegroundColor Red; exit 1 }

$snap = $SnapshotPath
if (-not $snap) {
    Write-Host "可用的路网快照（保留道路建筑、车流留空进游戏后重生）前 10 个：" -ForegroundColor Cyan
    $top = $snaps | Select-Object -First 10
    for ($i = 0; $i -lt $top.Count; $i++) {
        $s = $top[$i]
        $base = $s.Name
        $origin = if ($base -match '^roadnet_(.+?)_\d{4}-') { $Matches[1] } else { $base }
        Write-Host ("  [{0}] 原槽位: {1}   快照生成: {2}" -f ($i + 1), $origin, $s.LastWriteTime.ToString("MM-dd HH:mm:ss"))
    }
    $choice = Read-Host "请输入编号选择（直接回车默认选第 1 个最新的）"
    if (-not $choice.Trim()) { $idx = 0 } elseif ($choice -match '^\d+$') { $idx = [int]$choice - 1 } else { $idx = 0 }
    if ($idx -lt 0 -or $idx -ge $top.Count) { Write-Host "无效编号" -ForegroundColor Red; exit 1 }
    $snap = $top[$idx].FullName
}

$baseName = Split-Path $snap -Leaf
$originSlot = "Rescue"
if ($baseName -match '^roadnet_(.+?)_\d{4}-') { $originSlot = $Matches[1] }
$stamp = (Get-Date).ToString("HHmmss")

if ($Overwrite) {
    $targetName = $Overwrite
    $targetFile = Join-Path $SavesDir ($targetName + ".sav")
    if (Test-Path $targetFile) {
        $bakCopy = Join-Path $BackupsDir ("overwrite_backup_" + $targetName + "_" + $stamp + ".sav")
        Copy-Item $targetFile $bakCopy -Force
        Write-Host "已先把被覆盖的槽位备份到: $bakCopy" -ForegroundColor Yellow
    }
} else {
    $targetName = "Rescue_" + $originSlot.Replace(".sav", "") + "_" + $stamp
    $targetFile = Join-Path $SavesDir ($targetName + ".sav")
}

if (-not (Test-Path $SavesDir)) { New-Item -ItemType Directory -Force $SavesDir | Out-Null }
$tmpOut = $targetFile + ".tmp"
Copy-Item $snap $tmpOut -Force
Move-Item $tmpOut $targetFile -Force

$origMeta = Join-Path $SavesDir ($originSlot + ".meta")
$origPng = Join-Path $SavesDir ($originSlot + ".png")
if (Test-Path $origMeta) { Copy-Item $origMeta (Join-Path $SavesDir ($targetName + ".meta")) -Force }
if (Test-Path $origPng) { Copy-Item $origPng (Join-Path $SavesDir ($targetName + ".png")) -Force }

Write-Host "" -ForegroundColor Green
Write-Host "恢复完成！已保存为独立新槽位（你原来的所有存档都没动）：" -ForegroundColor Green
Write-Host ("  槽位名称: " + $targetName) -ForegroundColor Cyan
Write-Host ("  文件位置: " + $targetFile)
Write-Host "打开游戏的【读取存档】菜单即可看到它（注意：这是快照时的路网与建筑，车流为空，进游戏后会重新有车出门）。"