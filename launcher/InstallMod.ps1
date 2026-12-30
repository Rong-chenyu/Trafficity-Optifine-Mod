# Trafficity Optifine Mod - install / rebuild without launching the game.
# Auto-detects Steam + game folder; -GameDir overrides.

param(
    [string]$GameDir = "",
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$Workspace = Split-Path $PSScriptRoot -Parent
. (Join-Path $PSScriptRoot "TrafficityLocator.ps1")

if (Get-Process -Name "Trafficity" -ErrorAction SilentlyContinue) {
    throw "Trafficity is running. Close the game before installing or rebuilding."
}
$steamPath = Get-SteamInstallPath
$gd = Find-TrafficityGameDir -GameDir $GameDir -SteamPath $steamPath -Workspace $Workspace
if (-not $gd) { throw "Trafficity game folder not found (Steam AppID 5185750). Pass -GameDir." }
Write-Host ("Target game dir: " + $gd) -ForegroundColor Green
Install-TrafficityMod -GameDir $gd -Workspace $Workspace -Force:$Force
Write-Host "Install OK. Double-click Start-TrafficityMod.cmd to play the modded game." -ForegroundColor Cyan
