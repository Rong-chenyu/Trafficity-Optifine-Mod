# Launch vanilla Trafficity directly via Steam (no mod active).
param([string]$GameDir = "")
. (Join-Path $PSScriptRoot "TrafficityLocator.ps1")
if (-not $GameDir) { $GameDir = Find-TrafficityGameDir -SteamPath (Get-SteamInstallPath) }
if (-not $GameDir) { Write-Host "Game folder not found. Pass -GameDir." -ForegroundColor Red; exit 1 }
$resDir = Join-Path $GameDir "resources"
$orig = Join-Path $resDir "app.asar.original"
$active = Join-Path $resDir "app.asar"
if (Get-Process -Name "Trafficity" -ErrorAction SilentlyContinue) {
    Write-Host "Trafficity is already running." -ForegroundColor Yellow; exit 0
}
if ((Test-Path $orig) -and (Test-Path $active)) {
    $hA = Get-BigFileQuickHash $active; $hO = Get-BigFileQuickHash $orig
    if ($hA -ne $hO) {
        if ($hA -eq (Get-BigFileQuickHash (Join-Path $resDir "app.asar.modded"))) {
            Copy-Item $orig $active -Force
        } else {
            Write-Host "Current app.asar is not recognized; run Steam Verify Integrity first." -ForegroundColor Red
            exit 1
        }
    }
}
$steamExe = Get-SteamExePath (Get-SteamInstallPath)
Start-Process -FilePath $steamExe -ArgumentList "-applaunch", "5185750"
Write-Host "Launched vanilla Trafficity via Steam." -ForegroundColor Green
