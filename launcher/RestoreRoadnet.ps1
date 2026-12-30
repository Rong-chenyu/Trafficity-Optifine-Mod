# Restores a roadnet-only rescue snapshot (roads/buildings kept, cars cleared)
# back onto the live save. Use this MANUALLY after a crash/black-screen if the
# road network was lost. Auto-restore of saves is intentionally DISABLED (since
# v2.31) so snapshots never overwrite your live save without your consent.

param([string]$GameDir = "")

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "TrafficityLocator.ps1")

if (-not $GameDir) {
    $GameDir = Find-TrafficityGameDir -SteamPath (Get-SteamInstallPath) -Workspace (Split-Path $PSScriptRoot -Parent)
}
if (-not $GameDir) {
    Write-Host "Game folder not found automatically." -ForegroundColor Red
    exit 1
}

$backups = Join-Path $GameDir "resources\mod\backups"
$savesDir = Join-Path $env:APPDATA "Trafficity\saves"
$marker = Join-Path $backups "last_good.txt"

function Stamp { (Get-Date).ToString("yyyy-MM-dd_HH-mm-ss") }

$snap = $null
if (Test-Path $marker) {
    $lines = Get-Content $marker | ForEach-Object { $_.Trim() } | Where-Object { $_ }
    if ($lines.Count -ge 1 -and (Test-Path $lines[0])) { $snap = $lines[0] }
}
if (-not $snap) {
    $cand = Get-ChildItem $backups -Filter "roadnet_*.sav" -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($cand) { $snap = $cand.FullName }
}
if (-not $snap) {
    Write-Host "No roadnet rescue snapshot found in $backups" -ForegroundColor Red
    exit 1
}

$base = Split-Path $snap -Leaf
if ($base -notmatch '^roadnet_(.+?)_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}\.sav$') {
    Write-Host "Unrecognized snapshot name: $base" -ForegroundColor Red
    exit 1
}
$saveName = $Matches[1]
$live = Join-Path $savesDir $saveName

Write-Host "Snapshot : $snap"
Write-Host "Restoring: $saveName  (roads/buildings kept, cars cleared)"

if (Test-Path $live) {
    $stash = Join-Path $backups ("restore_backup_{0}_{1}.sav" -f $saveName, (Stamp))
    Copy-Item $live $stash -Force
    Write-Host "Backed up current save -> $stash" -ForegroundColor DarkGray
}

Copy-Item $snap $live -Force
if (Test-Path $marker) { Remove-Item $marker -Force -ErrorAction SilentlyContinue }

Write-Host "Done. Launch the game and load $saveName - the road network is back." -ForegroundColor Green
